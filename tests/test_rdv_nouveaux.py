"""Step 19.5 (improvement no. 7 from the full trial 18.3): badge for the appointments booked online.

Before, the doctor only saw an appointment booked on their public page by opening the calendar. Now the calendar icon
carries the number of UPCOMING online appointments they have not seen yet (like the messages); opening the calendar shows
them with "New" then marks them as seen. Column `rendez_vous.vu_le` (migration up and down)."""

from sqlalchemy import create_engine

from app.database import SessionLocal
from app.models import RendezVous
from tests.conftest import make_doctor
from tests.interface import source_js
from tests.test_migration_israel import alembic, colonnes, monter
from tests.test_prise_rdv_reservation import horloge_et_facteurs, lien, reserver  # noqa: F401 (fixtures)

AVANT = "e5a6b7c8d9f0"  # patient's photo (17.3e), last migration before 19.5


def nouveaux(client, auth) -> int:
    r = client.get("/api/rdv/nouveaux", headers=auth)
    assert r.status_code == 200, r.text
    return r.json()["nombre"]


def test_an_online_booking_lights_the_badge_until_the_calendar_is_opened(client, auth, lien):  # noqa: F811
    assert nouveaux(client, auth) == 0
    reserver(client, lien)
    assert nouveaux(client, auth) == 1
    semaine = client.get("/api/rdv?debut=2026-10-19&fin=2026-10-25", headers=auth).json()
    assert [r["nouveau"] for r in semaine] == [True]
    assert client.post("/api/rdv/nouveaux/vus", headers=auth).json() == {"nombre": 0}
    assert nouveaux(client, auth) == 0
    assert [r["nouveau"] for r in client.get("/api/rdv?debut=2026-10-19&fin=2026-10-25", headers=auth).json()] == [False]


def test_appointments_entered_by_the_doctor_are_never_new(client, auth, lien):  # noqa: F811
    r = client.post("/api/rdv", json={"debut": "2026-10-20T09:00:00+03:00", "nom_libre": "M. Levi"}, headers=auth)
    assert r.status_code == 201, r.text
    assert r.json()["nouveau"] is False and nouveaux(client, auth) == 0


def test_a_past_unseen_booking_no_longer_counts(client, auth, lien, horloge_et_facteurs):  # noqa: F811
    reserver(client, lien)
    horloge_et_facteurs["maintenant"] = horloge_et_facteurs["maintenant"].replace(day=23)  # the appointment is past
    assert nouveaux(client, auth) == 0


def test_another_doctor_sees_nothing_and_marks_nothing(client, auth, lien):  # noqa: F811
    reserver(client, lien)
    autre = make_doctor(client, "autre@example.com")
    assert nouveaux(client, autre) == 0
    client.post("/api/rdv/nouveaux/vus", headers=autre)
    assert nouveaux(client, auth) == 1
    with SessionLocal() as db:
        assert db.query(RendezVous).one().vu_le is None


def test_the_calendar_icon_has_a_badge_and_the_calendar_marks_them_seen():
    from tests.test_frontend import _fonction
    source = source_js()
    assert 'id: "pastille-agenda"' in _fonction(source, "function renderShell(")
    assert '"/rdv/nouveaux"' in _fonction(source, "async function majPastilleAgenda(")
    agenda = _fonction(source, "async function viewAgenda(")
    assert '"/rdv/nouveaux/vus"' in agenda and ".then(majPastilleAgenda)" in agenda
    assert 'tr("rdv.nouveau")' in source


def test_migration_adds_an_empty_column_and_back(tmp_path):
    chemin = tmp_path / "migration.db"
    monter(chemin, AVANT)
    moteur = create_engine(f"sqlite:///{chemin}")
    try:
        monter(chemin, "head")
        assert "vu_le" in colonnes(moteur, "rendez_vous")
        r = alembic(chemin, "check")
        assert r.returncode == 0, r.stdout + r.stderr
        r = alembic(chemin, "downgrade", AVANT)
        assert r.returncode == 0, r.stderr
        assert "vu_le" not in colonnes(moteur, "rendez_vous")
        monter(chemin, "head")
        assert "vu_le" in colonnes(moteur, "rendez_vous")
    finally:
        moteur.dispose()
