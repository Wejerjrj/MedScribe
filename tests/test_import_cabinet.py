"""Étape 16.2c : import d'un export MedScribe (ZIP ou donnees.json) : patients, consultations (brouillons et validées, avec
compléments et versions), rendez-vous, tâches, fichiers PDF. Aperçu sans rien écrire, doublons ignorés, tout ou rien,
rien de ce que dit le fichier sur les identifiants ou le médecin n'est cru."""

import base64
import io
import json
import zipfile
from datetime import UTC, datetime

import pytest

from app.database import SessionLocal
from app.models import AuditLog, Consultation, Fichier, Patient, RendezVous, Tache
from tests.conftest import make_doctor
from tests.interface import source_js
from tests.test_archives import archiver_patient, consultation
from tests.test_fichiers import ajouter, un_pdf

APERCU = "/api/import/cabinet/apercu"
IMPORT = "/api/import/cabinet"


def envoyer(client, auth, brut, nom="export.zip", url=IMPORT):
    return client.post(url, files={"fichier": (nom, brut, "application/octet-stream")}, headers=auth)


def export_zip(client, auth) -> bytes:
    from tests.test_export_cabinet import telecharger
    r = telecharger(client, auth)
    assert r.status_code == 200
    return r.content


def donnees(brut: bytes) -> dict:
    return json.loads(zipfile.ZipFile(io.BytesIO(brut)).read("donnees.json"))


def zip_de(d: dict, nom="donnees.json") -> bytes:
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as z:
        z.writestr(nom, json.dumps(d))
    return tampon.getvalue()


@pytest.fixture
def cabinet_plein(client, auth, patient, fake_llm):
    """Un cabinet complet : consultation validée (+ complément), brouillon, rendez-vous, tâche, PDF reçu et consentement."""
    valide = consultation(client, auth, patient["id"])
    assert client.post(f"/api/consultations/{valide}/complements", json={"texte": "Radio normale"},
                       headers=auth).status_code == 201
    brouillon = consultation(client, auth, patient["id"], valider=False)
    assert client.post("/api/rdv", json={"debut": "2030-05-01T09:00:00+03:00", "duree_minutes": 30,
                                         "motif": "Contrôle", "patient_id": patient["id"]}, headers=auth).status_code == 201
    assert client.post("/api/taches", json={"texte": "Rappeler", "echeance": "2030-05-02", "patient_id": patient["id"]},
                       headers=auth).status_code == 201
    doc = ajouter(patient["id"], un_pdf("Bilan"), "bilan.pdf", "document")
    return {"valide": valide, "brouillon": brouillon, "doc": doc}


def test_round_trip_restores_the_whole_cabinet_for_another_doctor(client, auth, patient, cabinet_plein):
    brut = export_zip(client, auth)
    autre = make_doctor(client, "autre@example.com")
    a = envoyer(client, autre, brut, url=APERCU).json()
    assert (a["patients"], a["doublons"], a["consultations"], a["rendez_vous"], a["taches"], a["fichiers"]) == (1, 0, 2, 1, 1, 3)
    with SessionLocal() as db:
        assert db.query(Patient).filter(Patient.doctor_id != 1).count() == 0  # l'aperçu n'écrit RIEN

    r = envoyer(client, autre, brut)
    assert r.status_code == 200, r.text
    assert r.json() == {"patients": 1, "consultations": 2, "rendez_vous": 1, "taches": 1, "fichiers": 3,
                        "doublons_ignores": 0, "invalides": 0}
    p = client.get("/api/patients", headers=autre).json()[0]
    assert p["id"] != patient["id"]  # nouveaux identifiants
    detail = client.get(f"/api/patients/{p['id']}", headers=autre).json()
    assert (detail["nom"], detail["prenom"], detail["numero_identite"]) == ("Dupont", "Jean", "039337423")
    importees = {c["status"]: c for c in detail["consultations"]}
    assert set(importees) == {"validated", "draft"}
    cid = importees["validated"]["id"]
    complet = client.get(f"/api/consultations/{cid}", headers=autre).json()
    original = client.get(f"/api/consultations/{cabinet_plein['valide']}", headers=auth).json()
    for champ in ("compte_rendu", "ordonnance", "transcription", "validated_at", "created_at", "complements", "model",
                  "prompt_version", "source"):
        assert complet[champ] == original[champ], champ
    assert complet["complements"][0]["texte"] == "Radio normale"
    # Rendez-vous, tâche, fichiers.
    with SessionLocal() as db:
        moi = db.query(Patient).filter(Patient.id == p["id"]).one()
        assert [r_.motif for r_ in db.query(RendezVous).filter(RendezVous.patient_id == moi.id)] == ["Contrôle"]
        assert [t.texte for t in db.query(Tache).filter(Tache.patient_id == moi.id)] == ["Rappeler"]
        fichiers = db.query(Fichier).filter(Fichier.patient_id == moi.id).all()
        assert len(fichiers) == 3 and all(f.doctor_id == moi.doctor_id for f in fichiers)
        consentement = next(f for f in fichiers if f.categorie == "consentement")
        assert consentement.consultation_id in {c["id"] for c in detail["consultations"]}  # rattaché à la NOUVELLE
        assert any(f.contenu.startswith(b"%PDF") for f in fichiers)
        assert db.query(AuditLog).filter(AuditLog.action == "import_cabinet").count() == 1


def test_bare_json_file_is_accepted_too(client, auth, patient, cabinet_plein):
    d = donnees(export_zip(client, auth))
    autre = make_doctor(client, "autre@example.com")
    r = envoyer(client, autre, json.dumps(d).encode(), nom="donnees.json")
    assert r.status_code == 200 and r.json()["patients"] == 1


def test_importing_the_same_file_twice_creates_nothing_the_second_time(client, auth, patient, cabinet_plein):
    brut = export_zip(client, auth)
    autre = make_doctor(client, "autre@example.com")
    envoyer(client, autre, brut)
    a = envoyer(client, autre, brut, url=APERCU).json()
    assert (a["patients"], a["doublons"]) == (0, 1)
    r = envoyer(client, autre, brut).json()
    assert r["patients"] == 0 and r["doublons_ignores"] == 1
    assert len(client.get("/api/patients", headers=autre).json()) == 1


def test_importing_into_the_same_cabinet_skips_existing_patients(client, auth, patient, cabinet_plein):
    assert envoyer(client, auth, export_zip(client, auth)).json()["doublons_ignores"] == 1
    assert len(client.get("/api/patients", headers=auth).json()) == 1


def test_an_archived_patient_stays_archived(client, auth, patient, fake_llm):
    consultation(client, auth, patient["id"])
    archiver_patient(client, auth, patient["id"])
    brut = export_zip(client, auth)
    autre = make_doctor(client, "autre@example.com")
    assert envoyer(client, autre, brut).json()["patients"] == 1
    assert client.get("/api/patients", headers=autre).json() == []
    assert len(client.get("/api/archives", headers=autre).json()["patients"]) == 1


def test_ids_and_doctor_written_in_the_file_are_not_trusted(client, auth, patient, cabinet_plein):
    """Un fichier forgé ne peut ni écraser les données d'un autre médecin ni se faire passer pour lui."""
    d = donnees(export_zip(client, auth))
    d["patients"][0]["patient"]["id"] = patient["id"]
    d["patients"][0]["patient"]["doctor_id"] = 1
    d["patients"][0]["patient"]["nom"] = "Forge"
    d["patients"][0]["consultations"][0]["id"] = cabinet_plein["valide"]
    d["patients"][0]["consultations"][0]["patient_id"] = patient["id"]
    autre = make_doctor(client, "autre@example.com")
    assert envoyer(client, autre, json.dumps(d).encode(), nom="d.json").status_code == 200
    with SessionLocal() as db:
        assert db.query(Patient).filter(Patient.nom == "Forge").one().doctor_id != 1
        assert db.get(Patient, patient["id"]).nom == "Dupont"  # le patient du premier médecin n'a pas bougé
        assert db.query(Consultation).filter(Consultation.patient_id == patient["id"]).count() == 2


def test_messages_have_no_place_and_are_reported(client, auth, patient, cabinet_plein):
    d = donnees(export_zip(client, auth))
    d["patients"][0]["messages"] = [{"id": 1, "texte": "Rappel"}, {"id": 2, "texte": "Merci"}]
    autre = make_doctor(client, "autre@example.com")
    assert envoyer(client, autre, zip_de(d), url=APERCU).json()["messages_ignores"] == 2


@pytest.mark.parametrize("mutation,raison", [
    (lambda p: p["patient"].update(nom=""), "patient_invalide"),
    (lambda p: p["consultations"][0].update(compte_rendu={"motif_consultation": 5}), "consultation_invalide"),
    (lambda p: p["consultations"][0].update(status="processing"), "consultation_invalide"),
    (lambda p: p["fichiers"][0].update(contenu_base64=base64.b64encode(b"pas un pdf").decode()), "fichier_invalide"),
    (lambda p: p["fichiers"][0].update(contenu_base64="@@@"), "fichier_invalide"),
])
def test_a_broken_record_skips_the_whole_patient_and_says_why(client, auth, patient, cabinet_plein, mutation, raison):
    """Jamais un dossier à moitié : le patient est ignoré avec sa raison, les autres sont importés."""
    d = donnees(export_zip(client, auth))
    mutation(d["patients"][0])
    bon = json.loads(json.dumps(d["patients"][0]))
    bon["patient"].update(nom="Bon", prenom="Patient", numero_identite=None)
    bon["consultations"], bon["fichiers"], bon["rendez_vous"], bon["taches"] = [], [], [], []
    d["patients"].append(bon)
    autre = make_doctor(client, "autre@example.com")
    a = envoyer(client, autre, zip_de(d), url=APERCU).json()
    assert a["patients"] == 1 and [i["raison"] for i in a["invalides"]] == [raison]
    r = envoyer(client, autre, zip_de(d)).json()
    assert r["patients"] == 1 and r["invalides"] == 1
    assert [p["nom"] for p in client.get("/api/patients", headers=autre).json()] == ["Bon"]


@pytest.mark.parametrize("brut,statut,code", [
    (b"", 422, "serveur.import_vide"),
    (b"pas un zip ni du json", 422, "serveur.import_illisible"),
    (zip_de({"x": 1}, nom="autre.txt"), 422, "serveur.import_format"),
    (zip_de({"format": "autre-logiciel", "version": 1, "patients": []}), 422, "serveur.import_format"),
    (zip_de({"format": "medscribe-cabinet", "version": 99, "patients": []}), 422, "serveur.import_format"),
    (zip_de({"format": "medscribe-cabinet", "version": 1, "patients": "x"}), 422, "serveur.import_format"),
])
def test_unusable_files_are_refused_with_a_clear_message(client, auth, brut, statut, code):
    for url in (APERCU, IMPORT):
        r = envoyer(client, auth, brut, url=url)
        assert (r.status_code, r.json()["code"]) == (statut, code), (url, r.text)


def test_a_zip_bomb_or_a_huge_cabinet_is_refused(client, auth, monkeypatch):
    from app import import_cabinet
    monkeypatch.setattr(import_cabinet, "MAX_JSON", 1000)
    gros = zip_de({"format": "medscribe-cabinet", "version": 1, "patients": [], "bourrage": "x" * 5000})
    r = envoyer(client, auth, gros, url=APERCU)
    assert r.status_code == 413 and r.json()["code"] == "serveur.import_trop_gros"
    monkeypatch.setattr(import_cabinet, "MAX_PATIENTS", 1)
    deux = zip_de({"format": "medscribe-cabinet", "version": 1, "patients": [{}, {}]})
    monkeypatch.setattr(import_cabinet, "MAX_JSON", 10**8)
    r = envoyer(client, auth, deux, url=APERCU)
    assert r.status_code == 413 and r.json()["code"] == "serveur.import_trop_de_lignes"


def test_import_needs_a_login(client):
    for url in (APERCU, IMPORT):
        assert client.post(url, files={"fichier": ("a.zip", b"x")}).status_code == 401


def test_dates_written_in_the_file_are_kept(client, auth, patient, cabinet_plein):
    d = donnees(export_zip(client, auth))
    autre = make_doctor(client, "autre@example.com")
    envoyer(client, autre, zip_de(d))
    with SessionLocal() as db:
        for c in db.query(Consultation).join(Patient).filter(Patient.doctor_id != 1):
            if c.status == "validated":
                assert c.validated_at is not None
                assert c.created_at.replace(tzinfo=UTC) <= datetime.now(UTC)


def test_settings_screen_imports_a_medscribe_export_after_a_preview():
    from tests.test_frontend import _fonction
    source = source_js()
    assert "panneauImportCabinet()" in _fonction(source, "function panneauDonnees(")
    corps = _fonction(source, "function panneauImportCabinet(")
    assert corps.index('"/import/cabinet/apercu"') < corps.index('"/import/cabinet"')
    assert "parcoursImport(" in corps and 'tr("donnees.cabinet_messages"' in corps  # aperçu puis confirmation (18.5d)


def test_a_consultation_without_recording_is_restored(client, auth, patient, fake_llm):
    """Régression vue à l'aperçu : une consultation « manuel » (sans enregistrement) faisait rejeter tout le dossier."""
    assert client.post(f"/api/patients/{patient['id']}/consultations/manuelle", json={"raison": "refus"},
                       headers=auth).status_code == 201
    brut = export_zip(client, auth)
    assert donnees(brut)["patients"][0]["consultations"][0]["source"] == "manuel"
    autre = make_doctor(client, "autre@example.com")
    assert envoyer(client, autre, brut).json()["consultations"] == 1


def test_patient_photo_travels_with_the_export(client, auth, patient, fake_llm):
    """Étape 17.3e : la photo du patient est dans l'export (donnees.json + photo.jpg du dossier) et revient à l'import,
    ré-encodée (une image piégée glissée dans le fichier ne passe pas telle quelle)."""
    from tests.test_photo import image

    client.put(f"/api/patients/{patient['id']}/photo", files={"photo": ("p.png", image(), "image/png")}, headers=auth)
    brut = export_zip(client, auth)
    noms = zipfile.ZipFile(io.BytesIO(brut)).namelist()
    assert any(n.startswith("patients/") and n.endswith("/photo.jpg") for n in noms)
    d = donnees(brut)
    assert base64.b64decode(d["patients"][0]["photo_base64"])[:3] == b"\xff\xd8\xff"
    autre = make_doctor(client, "autre@example.com")
    assert envoyer(client, autre, brut).json()["patients"] == 1
    pid = client.get("/api/patients", headers=autre).json()[0]["id"]
    assert client.get(f"/api/patients/{pid}", headers=autre).json()["a_photo"] is True
    assert client.get(f"/api/patients/{pid}/photo", headers=autre).status_code == 200


def test_a_broken_photo_skips_the_patient_and_says_why(client, auth, patient, fake_llm):
    d = donnees(export_zip(client, auth))
    d["patients"][0]["photo_base64"] = base64.b64encode(b"pas une image").decode()
    autre = make_doctor(client, "autre@example.com")
    a = envoyer(client, autre, zip_de(d), url=APERCU).json()
    assert [i["raison"] for i in a["invalides"]] == ["photo_invalide"]
