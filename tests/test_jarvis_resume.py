"""Étape 10.7 : « Briefe-moi sur Mme Durand » — résumé avant consultation.

L'outil resume_patient donne à Jarvis, en une fois : identité, dossier permanent, 3 dernières consultations validées,
compléments, et ce qui est en suspens (brouillon non validé, examens demandés, prochain rendez-vous). Jarvis travaille
dans le fuseau horaire de l'appareil du médecin (date du jour, heures des rendez-vous).
"""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.database import SessionLocal
from app.models import Consultation
from tests.conftest import TEXTE, make_doctor, texte_systeme
from tests.test_jarvis import appel_outil, chat, jarvis_appelle, journal, tour_outils, tour_texte
from tests.test_jarvis_patients import resultat_outil


@pytest.fixture
def durand(client, auth, fake_llm) -> dict:
    """Alice Durand : dossier rempli, 4 consultations validées, 1 brouillon, 1 complément, 1 rendez-vous à venir."""
    p = client.post("/api/patients", headers=auth, json={
        "nom": "Durand", "prenom": "Alice", "date_naissance": "1958-04-12", "sexe": "F",
        "allergies": "Pénicilline (œdème de Quincke)", "antecedents": "Diabète de type 2",
        "traitements_fond": "Metformine 1000 mg matin et soir", "poids_kg": 71}).json()
    consentement = {**TEXTE, "consentement": "Alice Durand"}
    ids = []
    for motif in ("Grippe", "Entorse", "Bronchite", "Contrôle diabète"):
        cid = client.post(f"/api/patients/{p['id']}/consultations/text", json=consentement, headers=auth).json()["id"]
        c = client.get(f"/api/consultations/{cid}", headers=auth).json()
        ordo = {**c["ordonnance"], "examens_a_realiser": ["HbA1c"] if motif == "Contrôle diabète" else []}
        client.patch(f"/api/consultations/{cid}", headers=auth,
                     json={"compte_rendu": {**c["compte_rendu"], "motif_consultation": motif}, "ordonnance": ordo})
        client.post(f"/api/consultations/{cid}/validate", headers=auth)
        ids.append(cid)
    client.post(f"/api/consultations/{ids[-1]}/complements", json={"texte": "HbA1c reçue : 7,1 %."}, headers=auth)
    brouillon = client.post(f"/api/patients/{p['id']}/consultations/text", json=consentement, headers=auth).json()["id"]
    rdv = (date.today() + timedelta(days=7)).isoformat()
    client.post("/api/rdv", headers=auth, json={"debut": f"{rdv}T07:30:00Z", "patient_id": p["id"],
                                                "motif": "Résultats HbA1c"})
    with SessionLocal() as db:  # dates distinctes et ordonnées (la plus récente en dernier)
        for i, cid in enumerate(ids):
            c = db.get(Consultation, cid)
            c.validated_at = c.created_at = c.created_at.replace(year=2026, month=1 + 2 * i, day=10)
        db.commit()
    return {"patient": p, "consultations": ids, "brouillon": brouillon, "rdv": rdv}


def resume(client, auth, claude, patient_id, **corps) -> str:
    jarvis_appelle(claude, "resume_patient", patient_id=patient_id)
    client.post("/api/copilot/chat", json={"message": "Briefe-moi", **corps}, headers=auth)
    return resultat_outil(claude)["content"]


def test_tool_is_offered(client, auth, claude):
    claude.replies.append(tour_texte("Bonjour"))
    chat(client, auth, "Bonjour")
    outil = next(o for o in claude.last["body"]["tools"] if o["name"] == "resume_patient")
    assert outil["input_schema"]["required"] == ["patient_id"]  # lecture seule : non strict (test_jarvis)


def test_summary_has_identity_and_permanent_record(client, auth, claude, durand):
    texte = resume(client, auth, claude, durand["patient"]["id"])
    for attendu in ("Alice Durand", "12/04/1958", "Femme", "Pénicilline (œdème de Quincke)", "Diabète de type 2",
                    "Metformine 1000 mg", "71 kg"):
        assert attendu in texte, attendu


def test_summary_has_the_three_latest_validated_consultations(client, auth, claude, durand):
    texte = resume(client, auth, claude, durand["patient"]["id"])
    assert "Contrôle diabète" in texte and "Bronchite" in texte and "Entorse" in texte
    assert "Grippe" not in texte  # la 4e plus ancienne n'est pas reprise
    assert texte.index("Contrôle diabète") < texte.index("Entorse")  # la plus récente d'abord


def test_summary_lists_what_is_pending(client, auth, claude, durand):
    texte = resume(client, auth, claude, durand["patient"]["id"])
    assert "HbA1c reçue : 7,1 %." in texte  # complément
    assert f"n°{durand['brouillon']}" in texte and "non validé" in texte  # brouillon
    assert "Examens demandés" in texte and "HbA1c" in texte
    assert "Prochain rendez-vous" in texte and "Résultats HbA1c" in texte


def test_appointment_time_follows_the_doctors_time_zone(client, auth, claude, durand):
    paris = resume(client, auth, claude, durand["patient"]["id"], fuseau="Europe/Paris")
    jerusalem = resume(client, auth, claude, durand["patient"]["id"])  # sans fuseau : heure d'Israël (13.5b)
    # 7 h 30 UTC dans 7 jours : heure attendue calculée avec le vrai fuseau (heure d'été ou d'hiver selon la date ;
    # « 09:30 » en dur échouait à partir du 25/10/2026, jour du passage à l'heure d'hiver).
    debut = datetime.combine(date.today() + timedelta(days=7), time(7, 30), tzinfo=UTC)
    attendu = {f: f"{debut.astimezone(ZoneInfo(f)):%H:%M}" for f in ("Europe/Paris", "Asia/Jerusalem")}
    assert attendu["Europe/Paris"] in paris and attendu["Asia/Jerusalem"] in jerusalem


def test_patient_without_history(client, auth, claude):
    p = client.post("/api/patients", json={"nom": "Petit", "prenom": "Zoé"}, headers=auth).json()
    texte = resume(client, auth, claude, p["id"])
    assert "Aucune consultation validée" in texte and "Aucun rendez-vous à venir" in texte
    assert "non renseign" in texte


def test_summary_is_traced(client, auth, claude, durand):
    resume(client, auth, claude, durand["patient"]["id"])
    assert ("jarvis_resume_patient", "patient", durand["patient"]["id"]) in [
        (a["action"], a["entity"], a["entity_id"]) for a in journal(client, auth)]


def test_other_doctor_is_refused(client, claude, durand):
    pirate = make_doctor(client, "pirate@example.com")
    claude.replies += [tour_outils(appel_outil("resume_patient", patient_id=durand["patient"]["id"])),
                       tour_texte("Impossible.")]
    chat(client, pirate, "Briefe-moi")
    assert resultat_outil(claude)["is_error"] and "Durand" not in resultat_outil(claude)["content"]


def test_date_of_the_day_uses_the_doctors_time_zone(client, auth, claude):
    claude.replies.append(tour_texte("OK"))
    client.post("/api/copilot/chat", json={"message": "Bonjour", "fuseau": "Pacific/Kiritimati"}, headers=auth)
    from datetime import datetime
    from zoneinfo import ZoneInfo

    assert f"Date du jour : {datetime.now(ZoneInfo('Pacific/Kiritimati')):%d/%m/%Y}" in texte_systeme(claude.last)


def test_unknown_time_zone_is_refused(client, auth, claude):
    r = client.post("/api/copilot/chat", json={"message": "Bonjour", "fuseau": "Mars/Olympus"}, headers=auth)
    assert r.status_code == 422 and claude.requests == []
