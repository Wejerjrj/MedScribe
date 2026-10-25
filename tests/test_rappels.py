"""Étape 11.12 : rappel automatique par SMS 24 h avant le rendez-vous (demande D5 du propriétaire).

Toutes les heures (Celery beat), `rappels.envoyer_rappels` envoie un rappel pour chaque rendez-vous qui commence dans
les prochaines 24 heures (pas dans les 2 prochaines : trop tard pour être utile), une seule fois par horaire : un
rendez-vous déplacé reçoit un nouveau rappel, un rendez-vous annulé aucun. Message chaleureux et professionnel, dans la
langue du patient, signé du médecin, à l'heure du CABINET, sans aucune information médicale (jamais le motif). Seuls les
patients qui ont accepté les SMS le reçoivent (contrôles de `sms.envoyer_sms`)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app import rappels
from app.database import SessionLocal
from app.models import Doctor, Message, RendezVous
from tests.conftest import make_doctor

MAINTENANT = datetime(2026, 10, 15, 8, 0, tzinfo=UTC)  # jeudi 15 octobre 2026, 11 h à Tel-Aviv


def creer_patient(client, auth, **champs) -> dict:
    corps = {"nom": "Dupont", "prenom": "Jean", "telephone": "054-412-3456", "telephone_pays": "IL", "sms_accepte": True,
             **champs}
    r = client.post("/api/patients", json=corps, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


def creer_rdv(client, auth, debut: datetime, patient_id=None, motif="Résultats de la prise de sang", **autres) -> int:
    corps = {"debut": debut.isoformat(), "duree_minutes": 20, "motif": motif, "patient_id": patient_id, **autres}
    r = client.post("/api/rdv", json=corps, headers=auth)
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


def lancer(maintenant=MAINTENANT) -> dict:
    with SessionLocal() as db:
        return rappels.envoyer_rappels(db, maintenant)


def messages() -> list[Message]:
    with SessionLocal() as db:
        return db.query(Message).order_by(Message.id).all()


@pytest.fixture(autouse=True)
def heure_figee(monkeypatch):
    """Les rendez-vous de 2026 doivent être « à venir » pour l'agenda (qui refuse un rendez-vous passé)."""
    from app.routers import agenda

    monkeypatch.setattr(agenda, "maintenant", lambda fuseau: MAINTENANT.astimezone(fuseau))


# ---------- Quels rendez-vous ----------

@pytest.mark.parametrize("dans, rappele", [
    (timedelta(hours=23, minutes=30), True),  # demain matin : le rappel part
    (timedelta(hours=5), True),  # rendez-vous pris pour plus tard dans la journée : rappelé aussi
    (timedelta(hours=1, minutes=30), False),  # trop proche : un rappel ne servirait plus à rien
    (timedelta(hours=24, minutes=30), False),  # pas encore : ce sera au passage de l'heure suivante
])
def test_window_of_the_reminder(client, auth, dans, rappele):
    p = creer_patient(client, auth)
    creer_rdv(client, auth, MAINTENANT + dans, p["id"])
    assert lancer()["envoyes"] == int(rappele)
    assert len(messages()) == int(rappele)


def test_hourly_runs_send_each_reminder_once(client, auth):
    p = creer_patient(client, auth)
    creer_rdv(client, auth, MAINTENANT + timedelta(hours=23), p["id"])
    assert lancer()["envoyes"] == 1
    assert lancer(MAINTENANT + timedelta(hours=1))["envoyes"] == 0
    assert lancer(MAINTENANT + timedelta(hours=2))["envoyes"] == 0
    [m] = messages()
    assert m.type == "rappel_rdv" and m.statut == "simule"


def test_moved_appointment_gets_a_new_reminder_with_the_new_time(client, auth):
    p = creer_patient(client, auth)
    rid = creer_rdv(client, auth, datetime(2026, 10, 16, 7, 30, tzinfo=UTC), p["id"])  # demain 10 h 30 à Tel-Aviv
    lancer()
    r = client.put(f"/api/rdv/{rid}", headers=auth, json={"debut": "2026-10-16T12:00:00+00:00", "duree_minutes": 20,
                                                           "motif": None, "patient_id": p["id"]})
    assert r.status_code == 200, r.text
    assert lancer(MAINTENANT + timedelta(hours=1))["envoyes"] == 0  # 15 h vendredi : pas encore dans les 24 h
    assert lancer(MAINTENANT + timedelta(hours=4, minutes=5))["envoyes"] == 1
    premier, second = messages()
    assert "10:30" in premier.texte and "15:00" in second.texte


def test_cancelled_appointment_gets_no_reminder(client, auth):
    p = creer_patient(client, auth)
    rid = creer_rdv(client, auth, MAINTENANT + timedelta(hours=23), p["id"])
    assert client.delete(f"/api/rdv/{rid}", headers=auth).status_code in (200, 204)
    assert lancer()["envoyes"] == 0 and messages() == []


def test_people_without_record_or_agreement_are_skipped(client, auth):
    sans_accord = creer_patient(client, auth, nom="Martin", sms_accepte=False)
    fixe = creer_patient(client, auth, nom="Durand", telephone="03-555-1234")
    creer_rdv(client, auth, MAINTENANT + timedelta(hours=20), sans_accord["id"])
    creer_rdv(client, auth, MAINTENANT + timedelta(hours=21), fixe["id"])
    creer_rdv(client, auth, MAINTENANT + timedelta(hours=22), nom_libre="M. Leroy (nouveau patient)")
    assert lancer() == {"envoyes": 0, "par_courriel": 0, "ignores": 2}  # la personne sans dossier n'est même pas candidate
    assert messages() == []


def test_agreement_given_later_still_gets_the_reminder(client, auth):
    p = creer_patient(client, auth, sms_accepte=False)
    creer_rdv(client, auth, MAINTENANT + timedelta(hours=20), p["id"])
    lancer()
    client.put(f"/api/patients/{p['id']}", json={**p, "sms_accepte": True}, headers=auth)
    assert lancer(MAINTENANT + timedelta(hours=1))["envoyes"] == 1


def test_archived_patient_gets_no_reminder(client, auth, fake_llm):
    from tests.conftest import TEXTE

    p = creer_patient(client, auth)
    creer_rdv(client, auth, MAINTENANT + timedelta(hours=20), p["id"])
    c = client.post(f"/api/patients/{p['id']}/consultations/text", json=TEXTE, headers=auth).json()
    client.post(f"/api/consultations/{c['id']}/validate", headers=auth)
    client.delete(f"/api/patients/{p['id']}", headers=auth)  # archivé
    assert lancer()["envoyes"] == 0


def test_doctor_can_turn_reminders_off(client, auth):
    p = creer_patient(client, auth)
    creer_rdv(client, auth, MAINTENANT + timedelta(hours=20), p["id"])
    assert client.put("/api/auth/reglages", json={"rappels_actifs": False}, headers=auth).json()["rappels_actifs"] is False
    assert lancer()["envoyes"] == 0
    client.put("/api/auth/reglages", json={"rappels_actifs": True}, headers=auth)
    assert lancer(MAINTENANT + timedelta(hours=1))["envoyes"] == 1


def test_sending_limit_reached_is_retried_next_hour(client, auth, monkeypatch):
    from app.config import get_settings

    p = creer_patient(client, auth)
    creer_rdv(client, auth, MAINTENANT + timedelta(hours=20), p["id"])
    monkeypatch.setattr(get_settings(), "sms_max_par_jour", 0 + 1)
    with SessionLocal() as db:  # la limite est déjà atteinte par un autre message
        from app import sms
        from app.models import Patient

        patient = db.get(Patient, p["id"])
        sms.envoyer_sms(db, db.get(Doctor, patient.doctor_id), patient, "Autre message", "resultats")
        db.commit()
    assert lancer() == {"envoyes": 0, "par_courriel": 0, "ignores": 1}
    monkeypatch.setattr(get_settings(), "sms_max_par_jour", 10)
    assert lancer(MAINTENANT + timedelta(hours=1))["envoyes"] == 1


def test_other_doctors_are_independent(client, auth):
    p = creer_patient(client, auth)
    creer_rdv(client, auth, MAINTENANT + timedelta(hours=20), p["id"])
    autre = make_doctor(client, "autre@example.com")
    q = creer_patient(client, autre, nom="Lucas")
    creer_rdv(client, autre, MAINTENANT + timedelta(hours=21), q["id"])
    client.put("/api/auth/reglages", json={"rappels_actifs": False}, headers=autre)
    assert lancer()["envoyes"] == 1
    with SessionLocal() as db:
        assert db.query(Message).one().patient_id == p["id"]


# ---------- Le texte ----------

def texte_du_rappel(client, auth, debut=datetime(2026, 10, 16, 7, 30, tzinfo=UTC), **patient) -> str:
    p = creer_patient(client, auth, **patient)
    creer_rdv(client, auth, debut, p["id"])
    lancer()
    [m] = messages()
    return m.texte


def test_french_text_is_warm_professional_and_complete(client, auth):
    texte = texte_du_rappel(client, auth)
    assert texte.startswith("Bonjour Jean,")
    assert "demain, vendredi 16 octobre à 10:30" in texte  # heure du cabinet (Israël), pas l'heure UTC
    assert "Dr Test Docteur" in texte and "12 rue Rothschild, 6688101 Tel-Aviv" in texte and "+972 3-609-1234" in texte
    assert "prise de sang" not in texte.lower()  # jamais le motif : aucune donnée médicale par SMS
    from app import sms

    assert sms.segments(texte) <= 2  # coût maîtrisé : 2 SMS au plus en français


def test_same_day_appointment_says_today(client, auth):
    texte = texte_du_rappel(client, auth, debut=MAINTENANT + timedelta(hours=5))
    assert "aujourd'hui à 16:00" in texte


def test_text_is_in_the_patient_language(client, auth):
    texte = texte_du_rappel(client, auth, langue_messages="he")
    assert "שלום Jean" in texte and "10:30" in texte and "16" in texte
    assert "Bonjour" not in texte


@pytest.mark.parametrize("langue, entoure", [("he", True), ("ar", True), ("fr", False), ("ru", False)])
def test_phone_number_keeps_its_plus_sign_in_right_to_left_languages(client, auth, langue, entoure):
    """« 972+ 3-609-1234 » sur le téléphone d'un patient en hébreu : il rappellerait mal. Marques de gauche à droite."""
    lrm = chr(0x200E)
    texte = texte_du_rappel(client, auth, langue_messages=langue)
    assert (f"{lrm}+972 3-609-1234{lrm}" in texte) is entoure and "+972 3-609-1234" in texte


def test_without_patient_language_the_doctor_language_is_used(client, auth):
    client.put("/api/auth/reglages", json={"langue": "es"}, headers=auth)
    assert texte_du_rappel(client, auth).startswith("Hola Jean,")


def test_time_is_the_cabinet_time_zone(client, auth):
    client.put("/api/auth/reglages", json={"fuseau": "Europe/Paris"}, headers=auth)
    assert "09:30" in texte_du_rappel(client, auth)  # 7 h 30 UTC = 9 h 30 à Paris (10 h 30 à Jérusalem)


def test_missing_cabinet_details_are_left_out_not_written_as_none(client, auth):
    with SessionLocal() as db:
        d = db.query(Doctor).one()
        d.adresse_cabinet = d.telephone = None
        db.commit()
    texte = texte_du_rappel(client, auth)
    assert "None" not in texte and "+972" not in texte and "Dr Test Docteur" in texte


@pytest.mark.parametrize("langue", ["fr", "en", "he", "ar", "ru", "es"])
def test_every_language_stays_within_the_sms_limit(client, auth, langue):
    from app import sms

    texte = texte_du_rappel(client, auth, langue_messages=langue)
    assert "{" not in texte and sms.segments(texte) <= 4


# ---------- Réglages et planification ----------

def test_settings_have_reminders_and_time_zone(client, auth):
    me = client.get("/api/auth/me", headers=auth).json()
    assert me["rappels_actifs"] is True and me["fuseau"] == "Asia/Jerusalem"  # activés par défaut (choix du propriétaire)
    assert client.put("/api/auth/reglages", json={"fuseau": "Mars/Olympus"}, headers=auth).status_code == 422
    assert client.put("/api/auth/reglages", json={"fuseau": "Europe/Paris"}, headers=auth).json()["fuseau"] == \
        "Europe/Paris"
    assert ZoneInfo("Asia/Jerusalem")


def test_reminders_run_every_hour():
    from app.worker import celery_app

    planif = celery_app.conf.beat_schedule["rappels-24h"]
    assert planif["task"] == "envoyer_rappels" and "envoyer_rappels" in celery_app.tasks
    assert str(planif["schedule"]).startswith("<crontab: 5 * * * *")
    compose = (Path(__file__).parent.parent / "docker-compose.yml").read_text(encoding="utf-8")
    assert '"celery", "-A", "app.worker.celery_app", "beat"' in compose


def test_reminder_task_runs(client, auth):
    from app.worker import envoyer_rappels_celery

    p = creer_patient(client, auth)
    creer_rdv(client, auth, MAINTENANT + timedelta(hours=20), p["id"])
    assert envoyer_rappels_celery() == {"envoyes": 1, "par_courriel": 0, "ignores": 0}


def test_reminders_live_in_the_background_only(client, auth):
    """Étape 12.2 (remarque du propriétaire) : « tout se passe en arrière-plan, le site ne doit rien voir ». Plus de
    panneau dans les Réglages ; les rappels ne sont plus montrés au médecin, mais restent gardés (preuve, export légal)."""
    source = (Path(__file__).parent.parent / "app" / "static" / "app.js").read_text(encoding="utf-8")
    assert "panneauRappels" not in source and "r-rappels" not in source and "rappel_rdv" not in source
    p = creer_patient(client, auth)
    creer_rdv(client, auth, MAINTENANT + timedelta(hours=20), p["id"])
    assert lancer()["envoyes"] == 1
    assert client.get(f"/api/patients/{p['id']}/messages", headers=auth).json() == []
    export = client.get(f"/api/patients/{p['id']}/export", headers=auth).json()
    assert [m["type"] for m in export["messages"]] == ["rappel_rdv"]


def test_rdv_model_remembers_the_reminded_time():
    assert "rappel_pour" in RendezVous.__table__.columns
