"""Étape 19.5 (amélioration n° 7 de l'essai complet 18.3) : pastille des rendez-vous pris en ligne.

Avant, le médecin ne voyait un rendez-vous pris sur sa page publique qu'en ouvrant l'agenda. Maintenant l'icône de
l'agenda porte le nombre de rendez-vous en ligne À VENIR qu'il n'a pas encore vus (comme la messagerie) ; ouvrir
l'agenda les montre avec « Nouveau » puis les marque vus. Colonne `rendez_vous.vu_le` (migration montée et descente)."""

from sqlalchemy import create_engine

from app.database import SessionLocal
from app.models import RendezVous
from tests.conftest import make_doctor
from tests.interface import source_js
from tests.test_migration_israel import alembic, colonnes, monter
from tests.test_prise_rdv_reservation import horloge_et_facteurs, lien, reserver  # noqa: F401 (fixtures)

AVANT = "e5a6b7c8d9f0"  # photo du patient (17.3e), dernière migration d'avant 19.5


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
    horloge_et_facteurs["maintenant"] = horloge_et_facteurs["maintenant"].replace(day=23)  # le rendez-vous est passé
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
