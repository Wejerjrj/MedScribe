"""Étape 13.5b : l'heure par défaut du produit est celle d'Israël (plus celle de Paris, `config.FUSEAU`).

Défaut trouvé en 13.2 : entre minuit et 1 h (heure d'Israël), Paris est encore la veille, et les PDF (« généré le »,
date de l'en-tête) portaient la date d'hier. Même horloge pour l'agenda, Jarvis et Zikaron quand le navigateur
n'envoie pas son fuseau, et pour la date des tâches de l'export.
"""

from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app import pdf
from app.config import FUSEAU
from app.models import Doctor
from app.schemas import DoctorOut

# 20/10/2026 à 21 h 30 UTC = 00 h 30 le 21/10 à Tel-Aviv (UTC+3), mais 23 h 30 le 20/10 à Paris (UTC+2).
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
    assert FUSEAU == ZoneInfo("Asia/Jerusalem")
    assert Doctor.__table__.c.fuseau.default.arg == "Asia/Jerusalem"
    assert DoctorOut.model_fields["fuseau"].default == "Asia/Jerusalem"


def test_pdf_made_just_after_midnight_in_israel_carries_the_new_day(client, auth, patient, monkeypatch):
    monkeypatch.setattr(pdf, "datetime", HorlogeFigee)
    tout = textes_pdf(client, auth, f"/api/patients/{patient['id']}/resume-medical", monkeypatch)
    assert "21/10/2026" in tout and "20/10/2026" not in tout


def test_agenda_without_browser_time_zone_is_on_israeli_time():
    from app.routers import agenda

    assert agenda.fuseau_medecin(None) == ZoneInfo("Asia/Jerusalem")
    # heure saisie sans fuseau = heure du cabinet, en Israël (UTC+3 en octobre)
    assert agenda._depuis_saisie(datetime(2026, 10, 21, 9, 0)) == datetime(2026, 10, 21, 6, 0, tzinfo=UTC)


def test_paris_time_is_left_only_in_the_country_table():
    """Plus aucune heure de Paris cachée (rappels SMS d'un compte sans fuseau, valeurs par défaut...) ; la table des
    pays (`app/pays.py`) part avec la colonne `doctors.pays` en 13.5d, et la valeur de la colonne `doctors.fuseau` des
    comptes d'avant (`server_default`) change avec la même migration."""
    app = Path(__file__).parent.parent / "app"
    restes = sorted(f.name for f in app.rglob("*.py") if "Europe/Paris" in f.read_text(encoding="utf-8"))
    assert restes == ["models.py", "pays.py"]
    modele = [ligne for ligne in (app / "models.py").read_text(encoding="utf-8").splitlines() if "Europe/Paris" in ligne]
    assert len(modele) == 1 and 'server_default="Europe/Paris"' in modele[0] and 'default="Asia/Jerusalem"' in modele[0]
