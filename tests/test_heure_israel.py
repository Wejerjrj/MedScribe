"""Step 13.5b: the product's default time is Israel's (no longer Paris's, `config.FUSEAU`).

Defect found in 13.2: between midnight and 1 am (Israel time), Paris is still on the day before, and the PDFs ("generated
on", header date) carried yesterday's date. Same clock for the calendar, Jarvis and Zikaron when the browser does not send
its time zone, and for the date of the export's tasks.
"""

from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app import pdf
from app.config import FUSEAU
from app.models import Doctor
from app.schemas import DoctorOut

# 20/10/2026 at 21:30 UTC = 00:30 on 21/10 in Tel Aviv (UTC+3), but 23:30 on 20/10 in Paris (UTC+2).
APRES_MINUIT = datetime(2026, 10, 20, 21, 30, tzinfo=UTC)


class HorlogeFigee(datetime):
    @classmethod
    def now(cls, tz=None):
        return APRES_MINUIT.astimezone(tz) if tz else APRES_MINUIT.replace(tzinfo=None)


def textes_pdf(client, auth, url, monkeypatch) -> str:
    textes = []
    original = pdf._p
    monkeypatch.setattr(pdf, "_p", lambda texte, style: textes.append(pdf._sans_marques(texte)) or original(texte, style))
    assert client.get(url, headers=auth).status_code == 200
    return chr(10).join(textes)


def test_default_time_zone_is_israel():
    assert ZoneInfo("Asia/Jerusalem") == FUSEAU
    assert Doctor.__table__.c.fuseau.default.arg == "Asia/Jerusalem"
    assert DoctorOut.model_fields["fuseau"].default == "Asia/Jerusalem"


def test_pdf_made_just_after_midnight_in_israel_carries_the_new_day(client, auth, patient, monkeypatch):
    monkeypatch.setattr(pdf, "datetime", HorlogeFigee)
    tout = textes_pdf(client, auth, f"/api/patients/{patient['id']}/resume-medical", monkeypatch)
    assert "21/10/2026" in tout and "20/10/2026" not in tout


def test_agenda_without_browser_time_zone_is_on_israeli_time():
    from app.routers import agenda

    assert agenda.fuseau_medecin(None) == ZoneInfo("Asia/Jerusalem")
    # time entered without a time zone = practice time, in Israel (UTC+3 in October)
    assert agenda._depuis_saisie(datetime(2026, 10, 21, 9, 0)) == datetime(2026, 10, 21, 6, 0, tzinfo=UTC)


def test_paris_time_is_gone_from_the_application():
    """No hidden Paris time any more (text message reminders of an account without a time zone, default values...); since
    13.5d, neither a country table (`app/pays.py` removed) nor a `doctors.fuseau` column value of the old accounts."""
    app = Path(__file__).parent.parent / "app"
    assert not (app / "pays.py").exists()
    assert not sorted(f.name for f in app.rglob("*.py") if "Europe/Paris" in f.read_text(encoding="utf-8"))


def test_a_baby_born_after_midnight_in_israel_is_not_born_in_the_future(monkeypatch):
    """18.5e (found by ruff's DTZ rule): the date of birth was compared with the server's `date.today()`, in UTC. Between
    midnight and 2 or 3 am in Israel, the server is still on the day before: a baby born at night was refused."""
    import pytest
    from pydantic import ValidationError

    from app import schemas

    nuit = datetime(2027, 1, 1, 22, 30, tzinfo=UTC)  # 2/1 at 0:30 in Tel Aviv, still 1/1 in UTC

    class Nuit(datetime):
        @classmethod
        def now(cls, tz=None):
            return nuit.astimezone(tz) if tz else nuit.replace(tzinfo=None)

    monkeypatch.setattr(schemas, "datetime", Nuit)
    assert schemas.PatientIn(nom="Levi", prenom="Noa", date_naissance=date(2027, 1, 2)).date_naissance == date(2027, 1, 2)
    with pytest.raises(ValidationError):
        schemas.PatientIn(nom="Levi", prenom="Noa", date_naissance=date(2027, 1, 3))
