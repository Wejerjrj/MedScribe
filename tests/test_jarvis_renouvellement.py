"""Étape 19.1b : « Renouvelle l'ordonnance de Dupont » à Jarvis.

Même règle que le bouton (19.1) : un brouillon sans enregistrement reprend les médicaments d'une consultation validée
(la dernière qui en a, si consultation_id vaut 0), à relire et valider par le médecin ; Jarvis l'ouvre à l'écran. Il ne
valide jamais lui-même, et ne touche qu'aux patients du médecin connecté."""

from app.database import SessionLocal
from app.i18n import t
from app.models import Consultation
from tests.conftest import TEXTE, make_doctor
from tests.test_jarvis import chat, jarvis_appelle, journal
from tests.test_jarvis_patients import resultat_outil


def validee(client, auth, patient_id) -> int:
    cid = client.post(f"/api/patients/{patient_id}/consultations/text", json=TEXTE, headers=auth).json()["id"]
    assert client.post(f"/api/consultations/{cid}/validate", headers=auth).status_code == 200
    return cid


def brouillons(patient_id) -> list[Consultation]:
    with SessionLocal() as db:
        return db.query(Consultation).filter_by(patient_id=patient_id, status="draft").all()


def test_jarvis_renews_the_last_prescription_as_a_draft_and_opens_it(client, auth, patient, fake_llm, claude):
    origine = validee(client, auth, patient["id"])
    jarvis_appelle(claude, "renouveler_ordonnance", patient_id=patient["id"], consultation_id=0)
    r = chat(client, auth, "Renouvelle l'ordonnance de Dupont")
    (nouveau,) = brouillons(patient["id"])
    assert nouveau.source == "manuel" and nouveau.ordonnance["medicaments"] == [
        {"nom": "Paracétamol 1 g", "posologie": "3 fois par jour"}]
    assert nouveau.compte_rendu["motif_consultation"] == t("serveur.renouvellement_motif", "fr")
    retour = resultat_outil(claude)["content"]
    assert "Paracétamol 1 g" in retour and "relire" in retour and f"n°{origine}" in retour
    assert r["action"] == "ouvrir_page" and r["payload"] == {"hash": f"#/c/{nouveau.id}"}
    assert ("renouveler_ordonnance", "consultation", nouveau.id) in [
        (a["action"], a["entity"], a["entity_id"]) for a in journal(client, auth)]


def test_nothing_to_renew_is_said_to_claude(client, auth, patient, claude):
    jarvis_appelle(claude, "renouveler_ordonnance", patient_id=patient["id"], consultation_id=0)
    chat(client, auth, "Renouvelle l'ordonnance de Dupont")
    assert resultat_outil(claude)["is_error"] is True and brouillons(patient["id"]) == []


def test_another_doctors_consultation_cannot_be_renewed(client, auth, patient, fake_llm, claude):
    origine = validee(client, auth, patient["id"])
    autre = make_doctor(client, "autre@example.com")
    p = client.post("/api/patients", json={"nom": "Levi", "prenom": "Noa"}, headers=autre).json()
    jarvis_appelle(claude, "renouveler_ordonnance", patient_id=p["id"], consultation_id=origine)
    chat(client, autre, "Renouvelle")
    assert resultat_outil(claude)["is_error"] is True and brouillons(patient["id"]) == [] and brouillons(p["id"]) == []


def test_the_tool_is_offered_without_free_text(client, auth, claude):
    from tests.test_jarvis import tour_texte
    claude.replies.append(tour_texte("Bonjour"))
    chat(client, auth, "Bonjour")
    outil = next(o for o in claude.last["body"]["tools"] if o["name"] == "renouveler_ordonnance")
    assert set(outil["input_schema"]["properties"]) == {"patient_id", "consultation_id"} and "strict" not in outil
