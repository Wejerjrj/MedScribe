"""Étape 12.4 (remarque R7 du propriétaire) : « Enregistrer » reste le cœur du projet ; « Fichier audio » et « Texte »
disparaissent ; « Manuel » les remplace quand le patient refuse d'être enregistré ou en cas de problème technique.

Étape 17.4 (décision du propriétaire, 27/10 : « plus de question ni de PDF ») : plus de question « pourquoi sans
enregistrement », plus de PDF de la raison rangé au dossier, plus de mentions inutiles ; la même fiche qu'une
consultation enregistrée, avec toutes ses cases. La consultation est créée vide (rien n'est enregistré ni envoyé à
l'IA) ; le médecin écrit lui-même les notes et le compte-rendu, puis valide (pas sans motif). Rien ne prétend que l'IA
a rédigé le document."""

from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

from app.database import SessionLocal
from app.i18n import t
from app.models import AuditLog, Consultation, Fichier
from tests.conftest import TEXTE, make_doctor

SOURCE = (Path(__file__).parent.parent / "app" / "static" / "app.js").read_text(encoding="utf-8")


def manuelle(client, auth, patient_id, corps=None):
    return client.post(f"/api/patients/{patient_id}/consultations/manuelle", json=corps or {}, headers=auth)


def texte_pdf(client, auth, url) -> str:
    r = client.get(url, headers=auth)
    assert r.status_code == 200, r.text
    return " ".join(" ".join((p.extract_text() or "").split()) for p in PdfReader(BytesIO(r.content)).pages)


def test_manual_consultation_is_empty_with_every_field_and_no_pdf(client, auth, patient, claude):
    r = manuelle(client, auth, patient["id"])
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["status"] == "draft" and c["source"] == "manuel" and c["transcription"] == ""
    assert c["consentement_id"] is None  # plus de PDF « sans enregistrement » (17.4)
    cr = c["compte_rendu"]
    assert cr["motif_consultation"] == "" and cr["symptomes"] == [] and cr["examen_clinique"] == []
    assert cr["diagnostic_presume"] == "" and set(cr["mesures"]) >= {"poids_kg", "taille_cm"}
    assert c["ordonnance"]["medicaments"] == [] and c["ordonnance"]["examens_a_realiser"] == []
    assert claude.requests == []  # rien n'est envoyé à l'IA
    with SessionLocal() as db:
        assert db.query(Fichier).filter_by(patient_id=patient["id"]).count() == 0


def test_an_old_screen_sending_a_reason_still_works_without_pdf(client, auth, patient):
    """Un onglet resté ouvert sur l'ancien écran envoie encore « raison » : accepté, ignoré, aucun PDF."""
    r = manuelle(client, auth, patient["id"], {"raison": "refus"})
    assert r.status_code == 201 and r.json()["consentement_id"] is None


def test_manual_consultation_is_traced(client, auth, patient):
    cid = manuelle(client, auth, patient["id"]).json()["id"]
    with SessionLocal() as db:
        actions = [(a.action, a.entity_id) for a in db.query(AuditLog).filter(AuditLog.entity == "consultation")]
    assert ("create_manuelle", cid) in actions and ("sans_enregistrement", cid) not in actions


def test_other_doctor_or_archived_patient_gets_404(client, auth, patient, fake_llm):
    autre = make_doctor(client, "autre@example.com")
    assert manuelle(client, autre, patient["id"]).status_code == 404
    c = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth).json()
    client.post(f"/api/consultations/{c['id']}/validate", headers=auth)
    client.delete(f"/api/patients/{patient['id']}", headers=auth)
    assert manuelle(client, auth, patient["id"]).status_code == 404


def remplir(client, auth, cid, motif="Douleurs abdominales", notes="Le patient décrit des douleurs depuis hier."):
    c = client.get(f"/api/consultations/{cid}", headers=auth).json()
    corps = {"compte_rendu": {**c["compte_rendu"], "motif_consultation": motif, "symptomes": ["Douleur"],
                              "diagnostic_presume": "Gastro-entérite probable"},
             "ordonnance": c["ordonnance"], "transcription": notes}
    return client.patch(f"/api/consultations/{cid}", json=corps, headers=auth)


def test_doctor_writes_notes_and_report_then_validates(client, auth, patient):
    cid = manuelle(client, auth, patient["id"]).json()["id"]
    r = remplir(client, auth, cid)
    assert r.status_code == 200 and r.json()["transcription"] == "Le patient décrit des douleurs depuis hier."
    assert client.post(f"/api/consultations/{cid}/validate", headers=auth).status_code == 200
    texte = texte_pdf(client, auth, f"/api/consultations/{cid}/pdf?kind=cr")
    assert "Douleurs abdominales" in texte and "rédigé par le praticien" in texte and "IA" not in texte


def test_empty_consultation_cannot_be_validated(client, auth, patient):
    cid = manuelle(client, auth, patient["id"]).json()["id"]
    r = client.post(f"/api/consultations/{cid}/validate", headers=auth)
    assert r.status_code == 422 and r.json()["code"] == "serveur.motif_requis"
    with SessionLocal() as db:
        assert db.get(Consultation, cid).status == "draft"


def test_recorded_consultation_transcription_stays_untouched(client, auth, patient, fake_llm):
    """Ce qui a été dit et transcrit n'est pas réécrit ici (la correction avec historique arrive à l'étape 12.5)."""
    c = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth).json()
    r = remplir(client, auth, c["id"], notes="Autre chose")
    assert r.status_code == 422 and r.json()["code"] == "serveur.transcription_non_modifiable"


def test_ai_made_pdf_still_says_so(client, auth, patient, fake_llm):
    c = client.post(f"/api/patients/{patient['id']}/consultations/text", json=TEXTE, headers=auth).json()
    client.post(f"/api/consultations/{c['id']}/validate", headers=auth)
    assert "assistance d'une IA" in texte_pdf(client, auth, f"/api/consultations/{c['id']}/pdf?kind=cr")


# ---------- Interface ----------

def corps(signature: str) -> str:
    debut = SOURCE.index(signature)
    return SOURCE[debut:SOURCE.index("\n}\n", debut)]


def test_only_record_and_manual_remain():
    fiche = corps("async function viewPatient(")
    assert "consultations/text" not in SOURCE and "audio/*" not in fiche and '"t-text"' not in fiche
    assert 'tr("patient.onglet_enregistrer")' in fiche and 'tr("patient.onglet_manuel")' in fiche
    assert "/consultations/manuelle" in fiche


def test_no_question_and_no_useless_mentions():
    """17.4 : ni « pourquoi sans enregistrement ? » sur la fiche, ni « Consultation sans enregistrement, rédigée par le
    médecin » / « Sans enregistrement » sur la consultation : ces textes n'existent plus."""
    fiche = corps("async function viewPatient(")
    assert "raison" not in fiche.split("/consultations/manuelle")[1].split("location.hash")[0]
    for cle in ("patient.manuel_raison", "patient.manuel_refus", "patient.manuel_technique", "patient.manuel_aide",
                "consult.manuelle", "consult.manuelle_controles"):
        assert f'tr("{cle}")' not in SOURCE, cle
    # « Sans enregistrement » ne nomme plus que les anciens PDF de la raison (avant 17.4), dans les archives.
    assert 'tr("consult.sans_enregistrement")' not in corps("async function viewConsultation(")


def test_manual_consultation_page_does_not_pretend_the_ai_checked_it():
    """Pas de colonne « Contrôles de l'IA » (l'IA n'a rien rédigé ni vérifié) ; les notes du médecin restent."""
    vue = corps("async function viewConsultation(")
    assert 'c.source === "manuel"' in vue and "!manuel && h(\"aside\"" in vue
    assert 'tr("consult.notes")' in vue


def test_texts_exist_in_every_language():
    assert t("patient.onglet_manuel", "he") and t("consult.notes", "ar")
