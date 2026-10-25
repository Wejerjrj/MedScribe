"""Page publique de prise de rendez-vous du médecin (étape 16.7, demande du propriétaire : « à tout prix »).

16.7a : réglages. Une page par médecin, ÉTEINTE par défaut, à une adresse tirée au hasard (`/rdv/<lien>`) : jamais le
nom du médecin (on ne devine pas les pages des autres), et un lien qui a fuité se remplace (`nouveau_lien`). Heures
d'ouverture par jour de la semaine, à l'heure du CABINET (`doctors.fuseau`) ; défaut : semaine israélienne, dimanche au
jeudi, 8 h–13 h et 16 h–19 h. Rien de médical ici."""

import re
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Doctor, PageRendezVous

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")  # index = datetime.weekday()
HEURE_RE = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
PLAGES_MAX = 4  # par jour (matin, après-midi, soir : 4 laisse de la marge)
DUREES = (10, 15, 20, 30, 45, 60)
SEMAINE_ISRAEL = [["08:00", "13:00"], ["16:00", "19:00"]]
HORAIRES_DEFAUT = {j: (SEMAINE_ISRAEL if j in ("dimanche", "lundi", "mardi", "mercredi", "jeudi") else [])
                   for j in JOURS}


def nouveau_lien() -> str:
    return secrets.token_urlsafe(12)  # 16 caractères, 96 bits : impossible à deviner


def minutes(heure: str) -> int:
    h, m = heure.split(":")
    return int(h) * 60 + int(m)


def plages_valides(plages: list) -> list[list[str]]:
    """Plages d'un jour, triées ; ValueError si l'une est mal écrite, vide, à l'envers, ou si deux se chevauchent."""
    if len(plages) > PLAGES_MAX:
        raise ValueError("trop de plages")
    propres = []
    for plage in plages:
        if not (isinstance(plage, list | tuple) and len(plage) == 2
                and all(isinstance(h, str) and HEURE_RE.fullmatch(h) for h in plage)):
            raise ValueError("plage mal écrite")
        if minutes(plage[0]) >= minutes(plage[1]):
            raise ValueError("plage vide ou à l'envers")
        propres.append([plage[0], plage[1]])
    propres.sort(key=lambda p: minutes(p[0]))
    for avant, apres in zip(propres, propres[1:], strict=False):
        if minutes(apres[0]) < minutes(avant[1]):
            raise ValueError("plages qui se chevauchent")
    return propres


def page_de(db: Session, doctor: Doctor) -> PageRendezVous:
    """La page du médecin, créée (éteinte, réglages par défaut) à la première lecture (le commit est fait par
    l'appelant)."""
    page = db.scalars(select(PageRendezVous).where(PageRendezVous.doctor_id == doctor.id)).first()
    if page is None:
        page = PageRendezVous(doctor_id=doctor.id, lien=nouveau_lien(), horaires=HORAIRES_DEFAUT)
        db.add(page)
        db.flush()
    return page
