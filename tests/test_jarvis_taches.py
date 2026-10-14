"""Étape 10.9 : « Rappelle-moi de rappeler M. Dupont vendredi », « qu'est-ce que j'ai à faire aujourd'hui ? »,
« c'est fait pour M. Dupont ». Outils creer_tache, lister_taches, cocher_tache ; le résumé d'un patient montre ses
tâches en attente. Jarvis n'affiche jamais les identifiants internes (ils ne servent qu'aux outils).
"""

from datetime import datetime

import pytest

from app.config import FUSEAU
from app.routers import agenda
from tests.conftest import make_doctor, texte_systeme
from tests.test_jarvis import chat, jarvis_appelle, journal, tour_texte
from tests.test_jarvis_patients import resultat_outil

TACHE = {"texte": "Rappeler pour ses résultats de prise de sang", "echeance": "2026-10-16", "patient_id": 0}


@pytest.fixture(autouse=True)
def maintenant(monkeypatch):
    """Mercredi 14/10/2026, 12 h à Paris."""
    instant = datetime(2026, 10, 14, 12, tzinfo=FUSEAU)
    monkeypatch.setattr(agenda, "maintenant", lambda fuseau: instant.astimezone(fuseau))


def outil(client, auth, claude, nom, **args) -> tuple[dict, dict]:
    jarvis_appelle(claude, nom, **args)
    r = chat(client, auth, "Fais-le")
    return resultat_outil(claude), r


def taches(client, auth) -> list[dict]:
    return client.get("/api/taches", headers=auth).json()


def nouvelle(client, auth, texte, echeance, patient_id=None) -> int:
    corps = {"texte": texte, "echeance": echeance, **({"patient_id": patient_id} if patient_id else {})}
    return client.post("/api/taches", json=corps, headers=auth).json()["id"]


def test_tools_are_offered_and_strict(client, auth, claude):
    claude.replies.append(tour_texte("Bonjour"))
    chat(client, auth, "Bonjour")
    outils = {o["name"]: o for o in claude.last["body"]["tools"]}
    for nom, champs in (("creer_tache", {"texte", "echeance", "patient_id"}), ("lister_taches", {"jusqu_au"}),
                        ("cocher_tache", {"tache_id", "faite"})):
        assert outils[nom]["strict"] is True and set(outils[nom]["input_schema"]["required"]) == champs


# ---------- creer_tache ----------

def test_create_a_task_for_a_patient(client, auth, claude, patient):
    res, r = outil(client, auth, claude, "creer_tache", **{**TACHE, "patient_id": patient["id"]})
    assert not res.get("is_error") and "vendredi 16 octobre" in res["content"]
    (t,) = taches(client, auth)
    assert t["patient_id"] == patient["id"] and t["texte"] == TACHE["texte"] and t["echeance"] == "2026-10-16"
    # Pas de clé patient_id dans l'action : le chat n'emmène pas le médecin sur le dossier pour un simple rappel.
    assert r["action"] == "creer_tache" and "patient_id" not in r["payload"]
    assert ("jarvis_creer_tache", "tache", t["id"]) in [(a["action"], a["entity"], a["entity_id"])
                                                       for a in journal(client, auth)]


def test_create_a_task_without_patient(client, auth, claude):
    res, _ = outil(client, auth, claude, "creer_tache", **{**TACHE, "texte": "Commander des abaisse-langues"})
    assert not res.get("is_error") and taches(client, auth)[0]["patient_id"] is None


@pytest.mark.parametrize("champs", [{"echeance": "vendredi"}, {"echeance": "2026-02-30"}, {"texte": "  "},
                                    {"texte": "x" * 301}])
def test_invalid_task_is_refused(client, auth, claude, champs):
    res, _ = outil(client, auth, claude, "creer_tache", **{**TACHE, **champs})
    assert res["is_error"] and taches(client, auth) == []


def test_other_doctors_patient_is_refused(client, claude, patient):
    pirate = make_doctor(client, "pirate@example.com")
    res, _ = outil(client, pirate, claude, "creer_tache", **{**TACHE, "patient_id": patient["id"]})
    assert res["is_error"] and "Dupont" not in res["content"] and taches(client, pirate) == []


# ---------- lister_taches ----------

def test_list_tasks_due_today_includes_overdue_ones(client, auth, claude, patient):
    nouvelle(client, auth, "Signer les certificats", "2026-10-12")
    nouvelle(client, auth, "Rappeler pour ses résultats", "2026-10-14", patient["id"])
    nouvelle(client, auth, "Commander des gants", "2026-10-20")
    faite = nouvelle(client, auth, "Déjà faite", "2026-10-14")
    client.patch(f"/api/taches/{faite}", json={"faite": True}, headers=auth)
    res, r = outil(client, auth, claude, "lister_taches", jusqu_au="2026-10-14")
    texte = res["content"]
    assert "Signer les certificats" in texte and "en retard" in texte
    assert "Rappeler pour ses résultats" in texte and "Jean DUPONT" in texte
    assert "Commander des gants" not in texte and "Déjà faite" not in texte
    assert texte.index("Signer") < texte.index("Rappeler")
    assert r["status"] == "chat"  # simple lecture : aucune action


def test_list_all_pending_tasks(client, auth, claude):
    nouvelle(client, auth, "Commander des gants", "2026-11-20")
    res, _ = outil(client, auth, claude, "lister_taches", jusqu_au="")
    assert "Commander des gants" in res["content"]


def test_no_task(client, auth, claude):
    res, _ = outil(client, auth, claude, "lister_taches", jusqu_au="2026-10-14")
    assert "Aucune tâche" in res["content"]


def test_list_with_invalid_date_is_refused(client, auth, claude):
    res, _ = outil(client, auth, claude, "lister_taches", jusqu_au="demain")
    assert res["is_error"]


# ---------- cocher_tache ----------

def test_check_a_task(client, auth, claude, patient):
    tid = nouvelle(client, auth, "Rappeler pour ses résultats", "2026-10-14", patient["id"])
    res, r = outil(client, auth, claude, "cocher_tache", tache_id=tid, faite=True)
    assert not res.get("is_error") and taches(client, auth)[0]["faite"] is True
    assert r["action"] == "cocher_tache" and "patient_id" not in r["payload"]
    outil(client, auth, claude, "cocher_tache", tache_id=tid, faite=False)
    assert taches(client, auth)[0]["faite"] is False


def test_other_doctors_task_cannot_be_checked(client, auth, claude):
    tid = nouvelle(client, auth, "Rappeler Mme Leroy", "2026-10-14")
    pirate = make_doctor(client, "pirate@example.com")
    res, _ = outil(client, pirate, claude, "cocher_tache", tache_id=tid, faite=True)
    assert res["is_error"] and "Leroy" not in res["content"] and taches(client, auth)[0]["faite"] is False


# ---------- Résumé du patient, date du jour, identifiants ----------

def test_patient_summary_lists_pending_tasks(client, auth, claude, patient):
    nouvelle(client, auth, "Rappeler pour ses résultats", "2026-10-16", patient["id"])
    res, _ = outil(client, auth, claude, "resume_patient", patient_id=patient["id"])
    assert "Tâche à faire" in res["content"] and "Rappeler pour ses résultats" in res["content"]


def test_date_of_the_day_gives_the_weekday(client, auth, claude):
    claude.replies.append(tour_texte("OK"))
    chat(client, auth, "Bonjour")
    # Même horloge que les tâches ; le jour de la semaine aide à calculer « vendredi » sans erreur.
    assert "Date du jour : 14/10/2026 (mercredi)." in texte_systeme(claude.last)


def test_rules_forbid_showing_internal_ids(client, auth, claude):
    claude.replies.append(tour_texte("OK"))
    chat(client, auth, "Bonjour")
    assert "identifiants internes" in texte_systeme(claude.last)
