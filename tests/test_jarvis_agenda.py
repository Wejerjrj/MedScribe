"""Step 10.10: Jarvis and the calendar. "Give Dupont an appointment on Thursday at 10", "what do I have tomorrow?", "move Mrs
Durand to 3 pm", "cancel Mr Leroy's appointment".

Same rules as the calendar (9.1, shared code): no overlap, patient of the doctor not archived, times in the device's time
zone. A cancellation is never made by Jarvis: the interface asks the doctor for confirmation.
"""

from datetime import datetime

import pytest

from app.config import FUSEAU
from app.routers import agenda
from tests.conftest import make_doctor, texte_systeme
from tests.test_jarvis import chat, jarvis_appelle, journal, tour_texte
from tests.test_jarvis_patients import resultat_outil

# Mercredi 14/10/2026, 12 h en Israël : jeudi = 15/10.
RDV = {"patient_id": 0, "nom_libre": "", "date": "2026-10-15", "heure": "10:00", "duree_minutes": 20,
       "motif": "Renouvellement d'ordonnance"}
MODIF = {"date": "", "heure": "", "duree_minutes": 0, "motif": ""}


@pytest.fixture(autouse=True)
def maintenant(monkeypatch):
    instant = datetime(2026, 10, 14, 12, tzinfo=FUSEAU)
    monkeypatch.setattr(agenda, "maintenant", lambda fuseau: instant.astimezone(fuseau))


def outil(client, auth, claude, nom, fuseau=None, **args) -> tuple[dict, dict]:
    jarvis_appelle(claude, nom, **args)
    corps = {"message": "Fais-le", **({"fuseau": fuseau} if fuseau else {})}
    r = client.post("/api/copilot/chat", json=corps, headers=auth).json()
    return resultat_outil(claude), r


def agenda_du(client, auth, debut="2026-10-01", fin="2026-10-31") -> list[dict]:
    return client.get("/api/rdv", params={"debut": debut, "fin": fin}, headers=auth).json()


def rdv(client, auth, debut, patient_id=None, nom_libre=None, motif="Suivi") -> int:
    corps = {"debut": debut, "motif": motif, **({"patient_id": patient_id} if patient_id else {"nom_libre": nom_libre})}
    return client.post("/api/rdv", json=corps, headers=auth).json()["id"]


def test_tools_are_offered(client, auth, claude):
    claude.replies.append(tour_texte("Bonjour"))
    chat(client, auth, "Bonjour")
    outils = {o["name"]: o for o in claude.last["body"]["tools"]}
    for nom, champs in (("creer_rdv", set(RDV)), ("lister_rdv", {"du", "au", "patient_id"}),
                        ("modifier_rdv", {"rdv_id", *MODIF}), ("annuler_rdv", {"rdv_id"})):
        assert set(outils[nom]["input_schema"]["required"]) == champs


def test_rules_explain_the_agenda(client, auth, claude):
    claude.replies.append(tour_texte("OK"))
    chat(client, auth, "Bonjour")
    assert "lister_rdv" in texte_systeme(claude.last)


# ---------- creer_rdv ----------

def test_create_an_appointment_for_a_patient(client, auth, claude, patient):
    res, r = outil(client, auth, claude, "creer_rdv", **{**RDV, "patient_id": patient["id"]})
    assert not res.get("is_error") and "jeudi 15 octobre 2026 à 10:00" in res["content"]
    (cree,) = agenda_du(client, auth)
    assert cree["patient_id"] == patient["id"] and cree["debut"] == "2026-10-15T10:00:00+03:00"
    assert cree["duree_minutes"] == 20 and cree["motif"] == "Renouvellement d'ordonnance"
    # No patient_id in the action: the chat does not leave the home screen or the calendar for an appointment.
    assert r["action"] == "creer_rdv" and "patient_id" not in r["payload"]
    assert ("jarvis_creer_rdv", "rendez_vous", cree["id"]) in [(a["action"], a["entity"], a["entity_id"])
                                                              for a in journal(client, auth)]


def test_create_an_appointment_without_record(client, auth, claude):
    res, _ = outil(client, auth, claude, "creer_rdv", **{**RDV, "nom_libre": "M. Leroy (nouveau patient)"})
    assert not res.get("is_error") and agenda_du(client, auth)[0]["patient"] == "M. Leroy (nouveau patient)"


def test_time_is_the_doctors_local_time(client, auth, claude):
    outil(client, auth, claude, "creer_rdv", fuseau="Europe/Paris", **{**RDV, "nom_libre": "M. Leroy"})
    assert agenda_du(client, auth)[0]["debut"] == "2026-10-15T11:00:00+03:00"  # 10:00 in Paris = 11:00 in Israel


def test_default_duration(client, auth, claude):
    outil(client, auth, claude, "creer_rdv", **{**RDV, "nom_libre": "M. Leroy", "duree_minutes": 0})
    assert agenda_du(client, auth)[0]["duree_minutes"] == 20


@pytest.mark.parametrize("champs", [{}, {"patient_id": 1, "nom_libre": "M. Leroy"}, {"nom_libre": "M. Leroy",
                                    "date": "jeudi"}, {"nom_libre": "M. Leroy", "heure": "10h"},
                                    {"nom_libre": "M. Leroy", "heure": "25:00"}, {"nom_libre": "M. Leroy",
                                    "duree_minutes": 600}])
def test_invalid_appointment_is_refused(client, auth, claude, patient, champs):
    res, _ = outil(client, auth, claude, "creer_rdv", **{**RDV, **champs})
    assert res["is_error"] and agenda_du(client, auth) == []


def test_overlap_is_refused_with_the_agenda_message(client, auth, claude, patient):
    rdv(client, auth, "2026-10-15T09:50", patient["id"])
    res, _ = outil(client, auth, claude, "creer_rdv", **{**RDV, "nom_libre": "M. Leroy"})
    assert res["is_error"] and "chevauche" in res["content"] and "09:50" in res["content"]
    assert len(agenda_du(client, auth)) == 1


def test_other_doctors_patient_is_refused(client, claude, patient):
    pirate = make_doctor(client, "pirate@example.com")
    res, _ = outil(client, pirate, claude, "creer_rdv", **{**RDV, "patient_id": patient["id"]})
    assert res["is_error"] and "Dupont" not in res["content"] and agenda_du(client, pirate) == []


# ---------- lister_rdv ----------

def test_list_appointments_of_a_day(client, auth, claude, patient):
    rdv(client, auth, "2026-10-15T14:00", nom_libre="M. Leroy", motif="Première consultation")
    rdv(client, auth, "2026-10-15T09:00", patient["id"], motif="Tension")
    rdv(client, auth, "2026-10-16T09:00", nom_libre="Mme Petit")
    res, r = outil(client, auth, claude, "lister_rdv", du="2026-10-15", au="2026-10-15", patient_id=0)
    texte = res["content"]
    assert "Jean DUPONT" in texte and "M. Leroy" in texte and "Mme Petit" not in texte
    assert texte.index("09:00") < texte.index("14:00") and "Tension" in texte and "jeudi 15 octobre" in texte
    assert r["status"] == "chat"  # simple lecture


def test_list_appointments_of_a_patient(client, auth, claude, patient):
    rdv(client, auth, "2026-10-15T09:00", patient["id"])
    rdv(client, auth, "2026-10-20T09:00", nom_libre="M. Leroy")
    res, _ = outil(client, auth, claude, "lister_rdv", du="2026-10-14", au="2026-12-01", patient_id=patient["id"])
    assert "Jean DUPONT" in res["content"] and "Leroy" not in res["content"]


def test_list_follows_the_doctors_time_zone(client, auth, claude):
    rdv(client, auth, "2026-10-16T00:30", nom_libre="M. Leroy")  # 0:30 on the 16th in Israel = 23:30 on the 15th in Paris
    res, _ = outil(client, auth, claude, "lister_rdv", fuseau="Europe/Paris", du="2026-10-15", au="2026-10-15",
                   patient_id=0)
    assert "M. Leroy" in res["content"] and "23:30" in res["content"]


def test_no_appointment(client, auth, claude):
    res, _ = outil(client, auth, claude, "lister_rdv", du="2026-10-15", au="2026-10-15", patient_id=0)
    assert "Aucun rendez-vous" in res["content"]


@pytest.mark.parametrize("du, au", [("2026-10-16", "2026-10-15"), ("2026-10-01", "2027-01-01"), ("demain", "")])
def test_invalid_period_is_refused(client, auth, claude, du, au):
    res, _ = outil(client, auth, claude, "lister_rdv", du=du, au=au, patient_id=0)
    assert res["is_error"]


# ---------- modifier_rdv ----------

def test_move_an_appointment_to_another_time(client, auth, claude, patient):
    rid = rdv(client, auth, "2026-10-15T10:00", patient["id"], motif="Tension")
    res, r = outil(client, auth, claude, "modifier_rdv", rdv_id=rid, **{**MODIF, "heure": "15:00"})
    assert not res.get("is_error") and "10:00" in res["content"] and "15:00" in res["content"]
    (deplace,) = agenda_du(client, auth)
    assert deplace["debut"] == "2026-10-15T15:00:00+03:00" and deplace["motif"] == "Tension"  # the rest is unchanged
    assert deplace["patient_id"] == patient["id"] and r["action"] == "modifier_rdv" and "patient_id" not in r["payload"]


def test_move_an_appointment_to_another_day(client, auth, claude):
    rid = rdv(client, auth, "2026-10-15T10:00", nom_libre="M. Leroy")
    outil(client, auth, claude, "modifier_rdv", rdv_id=rid, **{**MODIF, "date": "2026-10-19", "duree_minutes": 40})
    (deplace,) = agenda_du(client, auth)
    assert deplace["debut"] == "2026-10-19T10:00:00+03:00" and deplace["duree_minutes"] == 40


def test_move_onto_another_appointment_is_refused(client, auth, claude, patient):
    rid = rdv(client, auth, "2026-10-15T10:00", nom_libre="M. Leroy")
    rdv(client, auth, "2026-10-15T15:00", patient["id"])
    res, _ = outil(client, auth, claude, "modifier_rdv", rdv_id=rid, **{**MODIF, "heure": "15:10"})
    assert res["is_error"] and "chevauche" in res["content"]
    assert sorted(x["debut"][11:16] for x in agenda_du(client, auth)) == ["10:00", "15:00"]


def test_other_doctors_appointment_cannot_be_moved(client, auth, claude):
    rid = rdv(client, auth, "2026-10-15T10:00", nom_libre="M. Leroy")
    pirate = make_doctor(client, "pirate@example.com")
    res, _ = outil(client, pirate, claude, "modifier_rdv", rdv_id=rid, **{**MODIF, "heure": "15:00"})
    assert res["is_error"] and "Leroy" not in res["content"]
    assert agenda_du(client, auth)[0]["debut"].startswith("2026-10-15T10:00")


# ---------- annuler_rdv ----------

def test_cancellation_asks_the_doctor_to_confirm(client, auth, claude, patient):
    rid = rdv(client, auth, "2026-10-15T10:00", patient["id"])
    jarvis_appelle(claude, "annuler_rdv", rdv_id=rid)
    r = chat(client, auth, "Annule le rendez-vous de M. Dupont")
    assert r["status"] == "confirmation" and r["action"] == "annuler_rdv" and r["payload"]["rdv_id"] == rid
    assert "Jean DUPONT" in r["reply"] and "jeudi 15 octobre" in r["reply"] and "10:00" in r["reply"]
    assert len(agenda_du(client, auth)) == 1  # nothing is cancelled without the doctor's click
    assert ("jarvis_propose_annulation", "rendez_vous", rid) in [(a["action"], a["entity"], a["entity_id"])
                                                                for a in journal(client, auth)]


def test_other_doctors_appointment_cannot_be_cancelled(client, auth, claude):
    rid = rdv(client, auth, "2026-10-15T10:00", nom_libre="M. Leroy")
    pirate = make_doctor(client, "pirate@example.com")
    res, r = outil(client, pirate, claude, "annuler_rdv", rdv_id=rid)
    assert res["is_error"] and "Leroy" not in res["content"] and r["status"] != "confirmation"
