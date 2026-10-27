"""Étape 16.7b : les créneaux libres de la page publique de prise de rendez-vous.

Heures d'ouverture découpées en créneaux de la durée choisie, à l'heure du CABINET (changement d'heure compris), moins
les rendez-vous déjà pris (même ceux d'un patient archivé : le créneau reste occupé), moins le passé et le délai
minimum, jusqu'à l'horizon choisi. L'API publique ne montre que des heures : jamais un nom, un motif ni un rendez-vous."""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from app import prise_rdv
from app.database import SessionLocal
from app.models import Doctor, PageRendezVous, Patient, RendezVous
from tests.conftest import make_doctor

IL = ZoneInfo("Asia/Jerusalem")
MAINTENANT = datetime(2026, 10, 15, 8, 0, tzinfo=UTC)  # jeudi 15 octobre 2026, 11 h en Israël (heure d'été, UTC+3)
JOURS = list(prise_rdv.JOURS)


@pytest.fixture(autouse=True)
def heure_figee(monkeypatch):
    from app.routers import agenda

    monkeypatch.setattr(agenda, "maintenant", lambda fuseau: MAINTENANT.astimezone(fuseau))


def regler(client, auth, active=True, duree=30, horizon=7, delai=2, **horaires) -> dict:
    corps = {"active": active, "duree_minutes": duree, "horizon_jours": horizon, "delai_heures": delai, "message": "",
             "horaires": {j: horaires.get(j, []) for j in JOURS}}
    r = client.put("/api/prise-rdv", json=corps, headers=auth)
    assert r.status_code == 200, r.text
    return r.json()


def libres(doctor_id: int = 1) -> list[datetime]:
    with SessionLocal() as db:
        doctor = db.get(Doctor, doctor_id)
        page = db.query(PageRendezVous).filter_by(doctor_id=doctor_id).one()
        return [c.astimezone(IL) for c in prise_rdv.creneaux_libres(db, page, doctor, MAINTENANT)]


def rdv(debut_local: datetime, duree=20, doctor_id=1, patient_id=None):
    with SessionLocal() as db:
        db.add(RendezVous(doctor_id=doctor_id, patient_id=patient_id, nom_libre=None if patient_id else "Secret Nom",
                          debut=debut_local.astimezone(UTC), duree_minutes=duree, motif="Motif secret"))
        db.commit()


def jour(d: int, h: int, m: int = 0) -> datetime:
    return datetime(2026, 10, d, h, m, tzinfo=IL)


def test_opening_hours_are_cut_into_slots(client, auth):
    regler(client, auth, jeudi=[["08:00", "10:00"]])
    assert libres() == [jour(22, 8), jour(22, 8, 30), jour(22, 9), jour(22, 9, 30)]  # le 15 à 8 h est déjà passé


def test_a_slot_that_does_not_fit_before_closing_is_not_offered(client, auth):
    regler(client, auth, duree=45, jeudi=[["08:00", "10:00"]])
    assert libres() == [jour(22, 8), jour(22, 8, 45)]  # 9 h 30 – 10 h 15 dépasserait


def test_booked_appointments_remove_overlapping_slots(client, auth):
    regler(client, auth, jeudi=[["08:00", "10:00"]])
    rdv(jour(22, 8, 40), duree=20)  # 8 h 40 – 9 h : chevauche le créneau de 8 h 30
    assert libres() == [jour(22, 8), jour(22, 9), jour(22, 9, 30)]


def test_an_archived_patient_appointment_still_takes_the_slot(client, auth):
    regler(client, auth, jeudi=[["08:00", "09:00"]])
    with SessionLocal() as db:
        p = Patient(doctor_id=1, nom="Ancien", prenom="Patient", archived_at=MAINTENANT)
        db.add(p)
        db.commit()
        pid = p.id
    rdv(jour(22, 8), duree=30, patient_id=pid)
    assert libres() == [jour(22, 8, 30)]


def test_minimum_notice_and_past_are_respected(client, auth):
    regler(client, auth, delai=2, jeudi=[["08:00", "18:00"]])
    aujourd_hui = [c for c in libres() if c.date() == jour(15, 0).date()]
    assert aujourd_hui[0] == jour(15, 13)  # 11 h + 2 h de délai


def test_horizon_is_respected(client, auth):
    regler(client, auth, horizon=3, **{j: [["08:00", "08:30"]] for j in JOURS})
    assert [c.date().day for c in libres()] == [16, 17, 18]  # le 15 à 8 h est passé ; jusqu'au 18


def test_slots_follow_the_israeli_clock_change(client, auth):
    """Fin de l'heure d'été le dimanche 25 octobre 2026 : 8 h en Israël = 5 h UTC avant, 6 h UTC après."""
    regler(client, auth, horizon=14, dimanche=[["08:00", "08:30"]])
    utc = [c.astimezone(UTC) for c in libres()]
    assert [(c.day, c.hour) for c in utc] == [(18, 5), (25, 6)]


def test_another_doctor_appointments_do_not_count(client, auth):
    regler(client, auth, jeudi=[["08:00", "09:00"]])
    autre = make_doctor(client, "autre@example.com")
    regler(client, autre, jeudi=[["08:00", "09:00"]])
    rdv(jour(22, 8), duree=60, doctor_id=2)
    assert libres(1) == [jour(22, 8), jour(22, 8, 30)] and libres(2) == []


# ---------- API publique ----------

def test_public_api_shows_hours_only(client, auth):
    page = regler(client, auth, jeudi=[["08:00", "09:00"]], vendredi=[["08:00", "08:30"]])
    client.put("/api/auth/reglages", json={"langue": "he"}, headers=auth)
    rdv(jour(22, 8, 30), duree=30)
    r = client.get(f"/api/public/rdv/{page['lien']}")
    assert r.status_code == 200, r.text
    corps = r.json()
    assert corps["medecin"] == "Test Docteur" and corps["duree_minutes"] == 30 and corps["langue"] == "he"
    assert corps["adresse"] == "12 rue Rothschild, 6688101 Tel-Aviv"
    assert corps["jours"] == [
        {"date": "2026-10-16", "creneaux": [{"heure": "08:00", "debut": "2026-10-16T08:00:00+03:00"}]},
        {"date": "2026-10-22", "creneaux": [{"heure": "08:00", "debut": "2026-10-22T08:00:00+03:00"}]},
    ]
    assert "Secret" not in r.text and "Motif" not in r.text
    assert r.headers["cache-control"] == "no-store"


def test_public_api_gives_the_calendar_bounds(client, auth):
    """Étape 17.2 : le calendrier de la page publique grise les jours hors de la période (passé, après l'horizon) ;
    il lui faut « aujourd'hui » et le dernier jour à l'heure du CABINET, pas à celle du téléphone du patient."""
    page = regler(client, auth, horizon=7, jeudi=[["08:00", "09:00"]])
    corps = client.get(f"/api/public/rdv/{page['lien']}").json()
    assert corps["aujourdhui"] == "2026-10-15" and corps["dernier_jour"] == "2026-10-22"


def test_public_page_takes_the_doctors_color(client, auth):
    """20.4 : la page du cabinet prend la couleur choisie par le médecin (le vert de la vidéo), en clair et en sombre,
    avec les couleurs lisibles de `couleurs.palette` ; sans choix, elle garde ses couleurs d'origine."""
    from app import couleurs

    page = regler(client, auth, jeudi=[["08:00", "09:00"]])
    assert client.get(f"/api/public/rdv/{page['lien']}").json()["couleurs"] is None
    with SessionLocal() as db:
        db.get(Doctor, 1).couleur = 140
        db.commit()
    p = couleurs.palette(140)
    assert client.get(f"/api/public/rdv/{page['lien']}").json()["couleurs"] == {
        theme: {"accent": p[theme]["accent"], "accent-texte": p[theme]["accent-ink"]} for theme in ("clair", "sombre")}


def test_public_page_applies_the_color_through_the_cssom():
    """La CSP de la page refuse un attribut style : la couleur passe par setProperty, choisie selon le thème."""
    from pathlib import Path

    source = (Path(__file__).parent.parent / "app" / "static" / "rdv.js").read_text(encoding="utf-8")
    assert "setProperty(\"--\" + cle" in source and "prefers-color-scheme: dark" in source


def test_calendar_today_is_the_cabinet_day(client, auth, monkeypatch):
    """23 h 30 à Paris le 14 = 0 h 30 le 15 en Israël : le calendrier commence le 15."""
    from app.routers import agenda

    monkeypatch.setattr(agenda, "maintenant", lambda fuseau: datetime(2026, 10, 14, 21, 30, tzinfo=UTC).astimezone(fuseau))
    page = regler(client, auth, horizon=3, jeudi=[["08:00", "09:00"]])
    corps = client.get(f"/api/public/rdv/{page['lien']}").json()
    assert corps["aujourdhui"] == "2026-10-15" and corps["dernier_jour"] == "2026-10-18"


@pytest.mark.parametrize("lien", ["inconnu", "x" * 16, "y" * 200])
def test_unknown_link_is_a_404(client, lien):
    assert client.get(f"/api/public/rdv/{lien}").status_code == 404


def test_a_turned_off_page_answers_like_an_unknown_link(client, auth):
    page = regler(client, auth, active=False, jeudi=[["08:00", "09:00"]])
    r = client.get(f"/api/public/rdv/{page['lien']}")
    assert r.status_code == 404 and r.json()["code"] == "serveur.prise_rdv_indisponible"


def test_an_old_link_no_longer_works(client, auth):
    ancien = regler(client, auth, jeudi=[["08:00", "09:00"]])["lien"]
    client.post("/api/prise-rdv/nouveau-lien", headers=auth)
    assert client.get(f"/api/public/rdv/{ancien}").status_code == 404
