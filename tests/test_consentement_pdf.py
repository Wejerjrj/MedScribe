"""Étape 11.4 : PDF de consentement.

Au clic « Démarrer l'enregistrement », le serveur vérifie le nom écrit par le patient (même règle qu'en 7.9) et crée
un PDF (texte juridique provisoire, médecin, patient, date et heure, nom écrit) rangé dans les fichiers du dossier
(11.3). À la création de la consultation, il y est rattaché ; sans PDF préalable (fichier audio importé, texte collé),
il est créé à ce moment-là. Un enregistrement abandonné laisse son consentement daté (traçabilité)."""

from datetime import UTC, datetime, timedelta
from io import BytesIO

import pytest
from pypdf import PdfReader

from app import consentement, fichiers, llm, pdf
from app.config import get_settings
from app.database import SessionLocal
from app.models import Fichier, Patient
from app.routers import agenda
from tests.conftest import CONSENTEMENT, TEXTE, make_doctor
from tests.test_fichiers import un_pdf

INSTANT = datetime(2026, 10, 14, 13, 32, tzinfo=UTC)  # 16 h 32 à Jérusalem, 15 h 32 à Paris
IL = consentement.TEXTE  # le patient lit l'hébreu (seul texte depuis 13.5c)


@pytest.fixture(autouse=True)
def horloge(monkeypatch):
    monkeypatch.setattr(agenda, "maintenant", lambda fuseau: INSTANT.astimezone(fuseau))


@pytest.fixture(autouse=True)
def ecrits(monkeypatch) -> list[str]:
    """Paragraphes des PDF dans l'ordre logique (le texte extrait d'un PDF en hébreu est dans l'ordre visuel)."""
    vus = []
    original = pdf._p
    monkeypatch.setattr(pdf, "_p", lambda text, style: vus.append(pdf._sans_marques(text)) or original(text, style))
    return vus


def moment(heure: str, fuseau: str = "Asia/Jerusalem") -> str:
    return f"ההסכמה התקבלה בתאריך 14/10/2026 בשעה {heure} לפי שעון {fuseau}"


def recueillir(client, auth, patient_id, saisie=CONSENTEMENT, fuseau="Asia/Jerusalem"):
    return client.post(f"/api/patients/{patient_id}/consentements?fuseau={fuseau}", json={"consentement": saisie},
                       headers=auth)


def audio(client, auth, patient_id, consentement_id=None, saisie=CONSENTEMENT):
    data = {"consentement": saisie}
    if consentement_id is not None:
        data["consentement_id"] = str(consentement_id)
    return client.post(f"/api/patients/{patient_id}/consultations/audio", data=data,
                       files={"audio": ("a.webm", b"fake-audio", "audio/webm")}, headers=auth)


def texte_pdf(client, auth, fichier_id) -> str:
    r = client.get(f"/api/fichiers/{fichier_id}", headers=auth)
    assert r.status_code == 200
    return " ".join(" ".join(page.extract_text().split()) for page in PdfReader(BytesIO(r.content)).pages)


def consentements() -> list[Fichier]:
    with SessionLocal() as db:
        return db.query(Fichier).filter(Fichier.categorie == "consentement").order_by(Fichier.id).all()


# ---------- Recueil au démarrage de l'enregistrement ----------

def test_starting_the_recording_creates_the_consent_pdf(client, auth, patient, ecrits):
    r = recueillir(client, auth, patient["id"], saisie="  jean   DUPONT ")
    assert r.status_code == 201
    [f] = consentements()
    assert r.json()["id"] == f.id and f.consultation_id is None and f.patient_id == patient["id"]
    assert texte_pdf(client, auth, f.id)
    contenu = " ".join(ecrits)
    assert IL.pdf["titre"] in ecrits
    assert IL.phrase.format(medecin="Test Docteur") in ecrits  # la phrase lue à l'écran
    assert "DUPONT Jean" in contenu  # identité du dossier
    assert '"jean DUPONT"' in contenu  # le nom tel que le patient l'a écrit (espaces en trop retirés)
    assert moment("16:32") in contenu
    assert IL.version in contenu and "provisoire" in IL.version  # tant que l'avocat n'a pas validé le texte
    assert f.nom == "consentement_2026-10-14_1632.pdf"  # aucun nom de patient dans le nom du fichier


def test_time_is_the_doctors_device_time(client, auth, patient, ecrits):
    assert recueillir(client, auth, patient["id"], fuseau="Europe/Paris").status_code == 201
    assert moment("15:32", "Europe/Paris") in " ".join(ecrits)


def test_unknown_time_zone_is_refused(client, auth, patient):
    assert recueillir(client, auth, patient["id"], fuseau="Mars/Olympus").status_code == 422
    assert consentements() == []


@pytest.mark.parametrize("saisie", ["Jean", "Paul Martin", "", "Jean Dupond"])
def test_wrong_name_creates_nothing(client, auth, patient, saisie):
    assert recueillir(client, auth, patient["id"], saisie=saisie).status_code == 422
    assert consentements() == []


def test_other_doctors_patient_is_404(client, auth, patient):
    autre = make_doctor(client, "autre@example.com")
    assert recueillir(client, autre, patient["id"]).status_code == 404
    assert consentements() == []


# ---------- Rattachement à la consultation ----------

def test_recording_consent_is_attached_to_the_consultation(client, auth, patient, fake_llm):
    fid = recueillir(client, auth, patient["id"]).json()["id"]
    r = audio(client, auth, patient["id"], fid)
    assert r.status_code == 202
    c = client.get(f"/api/consultations/{r.json()['id']}", headers=auth).json()
    assert c["consentement_id"] == fid
    [f] = consentements()  # pas de second PDF
    assert f.consultation_id == c["id"]


def test_imported_file_or_pasted_text_get_their_consent_pdf_at_creation(client, auth, patient, fake_llm, ecrits):
    a = audio(client, auth, patient["id"]).json()
    t = client.post(f"/api/patients/{patient['id']}/consultations/text?fuseau=Asia/Jerusalem", json=TEXTE,
                    headers=auth).json()
    f_audio, f_texte = consentements()
    assert (f_audio.consultation_id, f_texte.consultation_id) == (a["id"], t["id"])
    assert t["consentement_id"] == f_texte.id
    assert moment("16:32") in " ".join(ecrits)


def test_failed_ai_on_text_leaves_no_consent_pdf(client, auth, patient, monkeypatch):
    def panne(*_):
        raise llm.LLMError("Service surchargé", 503)
    monkeypatch.setattr(llm.compte_rendu, "extract_from_text", panne)
    r = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth)
    assert r.status_code == 503 and consentements() == []


@pytest.mark.parametrize("cas", ["autre_patient", "autre_medecin", "deja_utilise", "trop_ancien", "inexistant",
                                 "pas_un_consentement"])
def test_consent_that_cannot_be_used_is_refused(client, auth, patient, fake_llm, cas, monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "audio_tmp_dir", str(tmp_path))
    if cas == "autre_patient":
        p2 = client.post("/api/patients", json={"nom": "Martin", "prenom": "Paul"}, headers=auth).json()
        fid = recueillir(client, auth, p2["id"], saisie="Paul Martin").json()["id"]
    elif cas == "autre_medecin":
        autre = make_doctor(client, "autre@example.com")
        p2 = client.post("/api/patients", json={"nom": "Dupont", "prenom": "Jean"}, headers=autre).json()
        fid = recueillir(client, autre, p2["id"]).json()["id"]
    elif cas == "deja_utilise":
        fid = recueillir(client, auth, patient["id"]).json()["id"]
        assert audio(client, auth, patient["id"], fid).status_code == 202
    elif cas == "trop_ancien":
        fid = recueillir(client, auth, patient["id"]).json()["id"]
        with SessionLocal() as db:
            db.get(Fichier, fid).created_at = datetime.now(UTC) - timedelta(hours=13)
            db.commit()
    elif cas == "inexistant":
        fid = 999
    else:
        with SessionLocal() as db:
            p = db.get(Patient, patient["id"])
            fid = fichiers.enregistrer(db, p.doctor_id, p, un_pdf(), "radio.pdf", "document").id
            db.commit()
    avant = len(client.get(f"/api/patients/{patient['id']}", headers=auth).json()["consultations"])
    r = audio(client, auth, patient["id"], fid)
    assert r.status_code == 422 and "consentement" in r.json()["detail"].lower()
    assert len(client.get(f"/api/patients/{patient['id']}", headers=auth).json()["consultations"]) == avant
    assert list(tmp_path.iterdir()) == []  # l'audio n'a pas été écrit


def test_abandoned_recording_keeps_its_dated_consent(client, auth, patient, fake_llm):
    """Brouillon supprimé : le consentement reste au dossier, sans consultation (preuve du recueil)."""
    fid = recueillir(client, auth, patient["id"]).json()["id"]
    cid = audio(client, auth, patient["id"], fid).json()["id"]
    assert client.delete(f"/api/consultations/{cid}", headers=auth).json()["resultat"] == "supprime"
    [f] = consentements()
    assert f.id == fid and f.consultation_id is None
    assert client.get(f"/api/fichiers/{fid}", headers=auth).status_code == 200


def test_consultations_before_this_step_have_no_consent_pdf(client, auth, patient, fake_llm):
    cid = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth).json()["id"]
    with SessionLocal() as db:
        db.query(Fichier).delete()
        db.commit()
    assert client.get(f"/api/consultations/{cid}", headers=auth).json()["consentement_id"] is None


def test_listing_shows_which_consultation_a_consent_belongs_to(client, auth, patient, fake_llm):
    fid = recueillir(client, auth, patient["id"]).json()["id"]
    cid = audio(client, auth, patient["id"], fid).json()["id"]
    [f] = client.get(f"/api/patients/{patient['id']}/fichiers", headers=auth).json()
    assert (f["categorie"], f["consultation_id"]) == ("consentement", cid)

