"""Étape 10.5 : Jarvis change la page affichée (« ouvre le dossier de Dupont », « montre sa dernière consultation »,
« ouvre l'agenda au 21 octobre »).

L'adresse de la page est construite par le SERVEUR à partir d'identifiants vérifiés (patient du médecin, non archivé,
consultation de ce patient) : Jarvis ne fournit jamais lui-même une adresse.
"""

import pytest

from tests.conftest import TEXTE, make_doctor
from tests.test_jarvis import appel_outil, chat, jarvis_appelle, tour_outils, tour_texte
from tests.test_jarvis_patients import resultat_outil

PARAMS = {"cible": "accueil", "patient_id": 0, "consultation_id": 0, "date": ""}


def ouvrir(client, auth, claude, **arguments) -> dict:
    jarvis_appelle(claude, "ouvrir_page", **{**PARAMS, **arguments})
    return chat(client, auth, "Ouvre-le")


def adresse(reponse) -> str | None:
    actions = [a for a in reponse.get("actions", []) if a["action"] == "ouvrir_page"]
    return actions[-1]["payload"]["hash"] if actions else None


def refus(client, auth, claude, **arguments) -> dict:
    claude.replies += [tour_outils(appel_outil("ouvrir_page", **{**PARAMS, **arguments})), tour_texte("Impossible.")]
    r = chat(client, auth, "Ouvre-le")
    assert adresse(r) is None
    return resultat_outil(claude)


def consultation(client, auth, patient_id) -> int:
    return client.post(f"/api/patients/{patient_id}/consultations/text", json=TEXTE, headers=auth).json()["id"]


def test_tool_is_offered(client, auth, claude):
    claude.replies.append(tour_texte("Bonjour"))
    chat(client, auth, "Bonjour")
    outil = next(o for o in claude.last["body"]["tools"] if o["name"] == "ouvrir_page")
    assert set(outil["input_schema"]["required"]) == set(PARAMS)  # non strict : revérifié par le serveur


def test_open_patient_record(client, auth, patient, claude):
    r = ouvrir(client, auth, claude, cible="dossier", patient_id=patient["id"])
    assert adresse(r) == f"#/p/{patient['id']}"
    assert "patient_id" not in r["actions"][-1]["payload"]  # pas de double navigation côté chat


def test_open_latest_consultation(client, auth, patient, fake_llm, claude):
    consultation(client, auth, patient["id"])
    derniere = consultation(client, auth, patient["id"])
    assert adresse(ouvrir(client, auth, claude, cible="consultation", patient_id=patient["id"])) == f"#/c/{derniere}"


def test_open_a_given_consultation(client, auth, patient, fake_llm, claude):
    premiere = consultation(client, auth, patient["id"])
    consultation(client, auth, patient["id"])
    r = ouvrir(client, auth, claude, cible="consultation", patient_id=patient["id"], consultation_id=premiere)
    assert adresse(r) == f"#/c/{premiere}"


def test_patient_without_consultation(client, auth, patient, claude):
    assert refus(client, auth, claude, cible="consultation", patient_id=patient["id"])["is_error"]


def test_consultation_of_another_patient_is_refused(client, auth, patient, fake_llm, claude):
    autre = client.post("/api/patients", json={"nom": "Martin", "prenom": "Paul"}, headers=auth).json()
    cid = consultation(client, auth, patient["id"])
    assert refus(client, auth, claude, cible="consultation", patient_id=autre["id"], consultation_id=cid)["is_error"]


@pytest.mark.parametrize("arguments,attendu", [
    ({"cible": "agenda", "date": "2026-10-21"}, "#/agenda/2026-10/2026-10-21"),
    ({"cible": "agenda"}, "#/agenda"),
    ({"cible": "accueil"}, "#/"),
    ({"cible": "compte"}, "#/securite"),
], ids=["agenda_date", "agenda", "accueil", "compte"])
def test_other_pages(client, auth, claude, arguments, attendu):
    assert adresse(ouvrir(client, auth, claude, **arguments)) == attendu


@pytest.mark.parametrize("date", ["21/10/2026", "2026-13-01", "demain"])
def test_invalid_agenda_date_is_refused(client, auth, claude, date):
    assert refus(client, auth, claude, cible="agenda", date=date)["is_error"]


def test_record_requires_a_patient(client, auth, claude):
    assert refus(client, auth, claude, cible="dossier", patient_id=0)["is_error"]


def test_other_doctors_patient_is_refused(client, patient, claude):
    pirate = make_doctor(client, "pirate@example.com")
    retour = refus(client, pirate, claude, cible="dossier", patient_id=patient["id"])
    assert retour["is_error"] and "Dupont" not in retour["content"]


def test_archived_patient_is_refused(client, auth, patient, fake_llm, claude):
    cid = consultation(client, auth, patient["id"])
    client.post(f"/api/consultations/{cid}/validate", headers=auth)
    client.delete(f"/api/patients/{patient['id']}", headers=auth)  # consultation validée : archivé
    assert refus(client, auth, claude, cible="dossier", patient_id=patient["id"])["is_error"]
