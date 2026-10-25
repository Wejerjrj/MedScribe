"""Page publique de prise de rendez-vous du médecin (étape 16.7, demande du propriétaire : « à tout prix »).

16.7a : réglages. Une page par médecin, ÉTEINTE par défaut, à une adresse tirée au hasard (`/rdv/<lien>`) : jamais le
nom du médecin (on ne devine pas les pages des autres), et un lien qui a fuité se remplace (`nouveau_lien`). Heures
d'ouverture par jour de la semaine, à l'heure du CABINET (`doctors.fuseau`) ; défaut : semaine israélienne, dimanche au
jeudi, 8 h–13 h et 16 h–19 h. Rien de médical ici.

16.7b : créneaux libres = heures d'ouverture découpées en créneaux de `duree_minutes`, à l'heure du cabinet (pas de
temps « horloge murale » : 8 h reste 8 h après le changement d'heure), moins les rendez-vous qui les chevauchent (TOUS
ceux du médecin, même d'un patient archivé), moins ce qui commence avant `maintenant + delai_heures`, jusqu'à
`horizon_jours` jours après aujourd'hui."""

import re
import secrets
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import FUSEAU
from app.models import Doctor, PageRendezVous, RendezVous

DUREE_MAX_RDV = timedelta(minutes=480)  # même borne que RdvIn.duree_minutes : un rendez-vous plus ancien ne déborde pas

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


def fuseau_du_cabinet(doctor: Doctor) -> ZoneInfo:
    return ZoneInfo(doctor.fuseau) if doctor.fuseau else FUSEAU


def _utc(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=UTC)  # SQLite rend des dates sans fuseau (stockées en UTC)


def occupes(db: Session, doctor: Doctor, debut: datetime, fin: datetime) -> list[tuple[datetime, datetime]]:
    """(début, fin) en UTC des rendez-vous du médecin qui peuvent toucher [debut, fin[ — tous, même d'un patient
    archivé (`agenda._visibles` les masque à l'écran, mais l'heure est prise)."""
    lignes = db.scalars(select(RendezVous).where(RendezVous.doctor_id == doctor.id,
                                                 RendezVous.debut >= _sqlite(db, debut - DUREE_MAX_RDV),
                                                 RendezVous.debut < _sqlite(db, fin)))
    return [(_utc(r.debut), _utc(r.debut) + timedelta(minutes=r.duree_minutes)) for r in lignes]


def _sqlite(db: Session, d: datetime) -> datetime:
    return d.replace(tzinfo=None) if db.bind.dialect.name == "sqlite" else d


def creneaux_libres(db: Session, page: PageRendezVous, doctor: Doctor, maintenant: datetime) -> list[datetime]:
    """Débuts des créneaux libres, à l'heure du cabinet, dans l'ordre."""
    fuseau = fuseau_du_cabinet(doctor)
    maintenant = maintenant.astimezone(fuseau)
    premier = maintenant + timedelta(hours=page.delai_heures)
    duree = timedelta(minutes=page.duree_minutes)
    aujourd_hui = maintenant.date()
    dernier_jour = aujourd_hui + timedelta(days=page.horizon_jours)
    pris = occupes(db, doctor, datetime.combine(aujourd_hui, time(), fuseau).astimezone(UTC),
                   datetime.combine(dernier_jour + timedelta(days=1), time(), fuseau).astimezone(UTC))
    libres = []
    jour = aujourd_hui
    while jour <= dernier_jour:
        for ouverture, fermeture in page.horaires.get(JOURS[jour.weekday()], []):
            t = datetime.combine(jour, time.fromisoformat(ouverture), fuseau)
            fin_plage = datetime.combine(jour, time.fromisoformat(fermeture), fuseau)
            while t + duree <= fin_plage:  # arithmétique « horloge murale » de zoneinfo : 8 h, 8 h 20, 8 h 40...
                debut_utc, fin_utc = t.astimezone(UTC), (t + duree).astimezone(UTC)
                if t >= premier and not any(d < fin_utc and f > debut_utc for d, f in pris):
                    libres.append(t)
                t += duree
        jour += timedelta(days=1)
    return libres
