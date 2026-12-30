"""List of patients in the menu (defect found in 18.3): a real practice has ~2,000 patients; the list arrives in pages of
100 and the server gives the total number (`X-Total-Count` header), so that the menu never says "100" when there are
2,000 and can show the rest."""

from app.database import SessionLocal
from app.models import Patient


def _patients(doctor_id: int, n: int, nom: str = "Nom") -> None:
    with SessionLocal() as db:
        db.add_all(Patient(doctor_id=doctor_id, nom=f"{nom}{i:03d}", prenom="Test") for i in range(n))
        db.commit()


def _medecin(client, auth) -> int:
    return client.get("/api/auth/me", headers=auth).json()["id"]


def test_first_page_gives_the_real_total(client, auth):
    _patients(_medecin(client, auth), 105)
    r = client.get("/api/patients", headers=auth)
    assert len(r.json()) == 100
    assert r.headers["X-Total-Count"] == "105"


def test_next_page_brings_the_rest_without_repeating(client, auth):
    _patients(_medecin(client, auth), 105)
    premiere = [p["id"] for p in client.get("/api/patients", headers=auth).json()]
    suite = client.get("/api/patients", params={"offset": 100}, headers=auth)
    assert len(suite.json()) == 5 and suite.headers["X-Total-Count"] == "105"
    assert not set(premiere) & {p["id"] for p in suite.json()}


def test_total_follows_the_search_and_ignores_archived_and_other_doctors(client, auth):
    from datetime import UTC, datetime

    from tests.conftest import make_doctor

    moi = _medecin(client, auth)
    _patients(moi, 3, "Cohen")
    _patients(moi, 2, "Levi")
    autre = make_doctor(client, "autre@example.com")
    _patients(client.get("/api/auth/me", headers=autre).json()["id"], 4, "Cohen")
    with SessionLocal() as db:
        db.query(Patient).filter(Patient.doctor_id == moi, Patient.nom == "Cohen000").one().archived_at = datetime.now(UTC)
        db.commit()
    r = client.get("/api/patients", params={"q": "cohen"}, headers=auth)
    assert len(r.json()) == 2 and r.headers["X-Total-Count"] == "2"
    assert client.get("/api/patients", headers=auth).headers["X-Total-Count"] == "4"
