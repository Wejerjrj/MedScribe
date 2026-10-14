"""Agenda des rendez-vous (phase 9) : saisis par le médecin, affichés dans SON fuseau horaire.

Stockage en UTC (SQLite ne garde pas le fuseau horaire). Le navigateur indique son fuseau (`?fuseau=Europe/Paris`) :
« aujourd'hui », « demain », les jours d'un mois et les heures affichées en dépendent (un médecin à l'étranger, ou un
poste réglé sur un autre fuseau, verrait sinon des heures décalées). Sans précision : heure de Paris, de même pour une
heure reçue sans fuseau. Deux rendez-vous du même médecin ne peuvent pas se chevaucher.
"""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import audit
from app.config import FUSEAU
from app.database import get_db
from app.models import Doctor, Patient, RendezVous
from app.routers.patients import get_patient_or_404
from app.schemas import ProchainsOut, RdvIn, RdvOut
from app.security import current_doctor

router = APIRouter(prefix="/api/rdv", tags=["agenda"])

DUREE_MAX = timedelta(minutes=480)  # même borne que RdvIn.duree_minutes
PERIODE_MAX_JOURS = 62  # un mois affiché déborde sur les mois voisins : 6 semaines suffisent largement
JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre",
        "décembre")


def maintenant(fuseau: ZoneInfo) -> datetime:
    """L'heure qu'il est chez le médecin (remplacée dans les tests)."""
    return datetime.now(fuseau)


def fuseau_medecin(fuseau: str | None = Query(None, max_length=64)) -> ZoneInfo:
    """Fuseau horaire de l'appareil du médecin (nom IANA envoyé par le navigateur), Paris par défaut."""
    if fuseau is None:
        return FUSEAU
    try:
        return ZoneInfo(fuseau)
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(422, "Fuseau horaire inconnu.") from None


def _depuis_saisie(dt: datetime) -> datetime:
    """Heure reçue → UTC. Sans fuseau, c'est une heure de Paris (le médecin saisit l'heure de son cabinet)."""
    return (dt if dt.tzinfo else dt.replace(tzinfo=FUSEAU)).astimezone(UTC)


def _depuis_base(dt: datetime) -> datetime:
    """SQLite rend des dates sans fuseau : ce sont des heures UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _minuit(jour: date, fuseau: ZoneInfo) -> datetime:
    """Début du jour dans le fuseau du médecin, en UTC (gère le changement d'heure)."""
    return datetime.combine(jour, time(), fuseau).astimezone(UTC)


def rdv_out(r: RendezVous, fuseau: ZoneInfo = FUSEAU) -> RdvOut:
    debut = _depuis_base(r.debut).astimezone(fuseau)
    nom = f"{r.patient.prenom} {r.patient.nom.upper()}" if r.patient else r.nom_libre
    return RdvOut(id=r.id, debut=debut, fin=debut + timedelta(minutes=r.duree_minutes), duree_minutes=r.duree_minutes,
                  patient_id=r.patient_id, patient=nom, motif=r.motif)


def _visibles(doctor_id: int):
    """Rendez-vous du médecin ; ceux d'un patient archivé sont masqués (comme son dossier)."""
    return (select(RendezVous).outerjoin(Patient, RendezVous.patient_id == Patient.id)
            .where(RendezVous.doctor_id == doctor_id, or_(RendezVous.patient_id.is_(None), Patient.archived_at.is_(None))))


def _entre(db: Session, doctor: Doctor, debut: datetime, fin: datetime) -> list[RendezVous]:
    """Rendez-vous qui COMMENCENT dans [debut, fin[ (bornes en UTC), dans l'ordre."""
    return list(db.scalars(_visibles(doctor.id).where(RendezVous.debut >= debut, RendezVous.debut < fin)
                           .order_by(RendezVous.debut)))


def _verifier_creneau(db: Session, doctor: Doctor, debut: datetime, duree: int, fuseau: ZoneInfo,
                      ignorer: int | None = None) -> None:
    fin = debut + timedelta(minutes=duree)
    for autre in _entre(db, doctor, debut - DUREE_MAX, fin):  # un rendez-vous dure au plus DUREE_MAX
        autre_debut = _depuis_base(autre.debut)
        if autre.id != ignorer and autre_debut < fin and autre_debut + timedelta(minutes=autre.duree_minutes) > debut:
            sortie = rdv_out(autre, fuseau)
            raise HTTPException(409, f"Ce créneau chevauche le rendez-vous de {sortie.debut:%H:%M} "
                                     f"({sortie.patient}, {autre.duree_minutes} min).")


def _rdv_ou_404(db: Session, doctor: Doctor, rid: int) -> RendezVous:
    r = db.scalar(_visibles(doctor.id).where(RendezVous.id == rid))
    if r is None:
        raise HTTPException(404, "Rendez-vous introuvable.")
    return r


def _appliquer(db: Session, doctor: Doctor, r: RendezVous, body: RdvIn, fuseau: ZoneInfo) -> None:
    if body.patient_id is not None:
        get_patient_or_404(db, doctor, body.patient_id)  # patient de CE médecin, non archivé
    debut = _depuis_saisie(body.debut)
    _verifier_creneau(db, doctor, debut, body.duree_minutes, fuseau, ignorer=r.id)
    r.patient_id, r.nom_libre = body.patient_id, body.nom_libre
    r.debut, r.duree_minutes, r.motif = debut, body.duree_minutes, body.motif


@router.get("", response_model=list[RdvOut])
def lister(debut: date = Query(...), fin: date = Query(...), fuseau: ZoneInfo = Depends(fuseau_medecin),
           db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Rendez-vous des jours `debut` à `fin` inclus (jours du fuseau du médecin)."""
    if not 0 <= (fin - debut).days < PERIODE_MAX_JOURS:
        raise HTTPException(422, f"Période invalide (du premier au dernier jour, {PERIODE_MAX_JOURS} jours au plus).")
    rdvs = _entre(db, doctor, _minuit(debut, fuseau), _minuit(fin + timedelta(days=1), fuseau))
    return [rdv_out(r, fuseau) for r in rdvs]


def _libelle(jour: date, aujourd_hui: date) -> str:
    if jour == aujourd_hui:
        return "Aujourd'hui"
    if jour == aujourd_hui + timedelta(days=1):
        return "Demain"
    texte = f"{JOURS[jour.weekday()].capitalize()} {jour.day} {MOIS[jour.month - 1]}"
    return texte if jour.year == aujourd_hui.year else f"{texte} {jour.year}"


@router.get("/prochains", response_model=ProchainsOut)
def prochains(fuseau: ZoneInfo = Depends(fuseau_medecin), db: Session = Depends(get_db),
              doctor: Doctor = Depends(current_doctor)):
    """Accueil : les rendez-vous d'aujourd'hui pas encore terminés ; s'il n'en reste plus, ceux du prochain jour qui
    en a (« Demain » le soir, « Lundi 19 octobre » un vendredi soir...)."""
    now = maintenant(fuseau)
    aujourd_hui = now.date()
    demain = _minuit(aujourd_hui + timedelta(days=1), fuseau)
    restants = [r for r in _entre(db, doctor, _minuit(aujourd_hui, fuseau), demain)
                if _depuis_base(r.debut) + timedelta(minutes=r.duree_minutes) > now]  # en cours compris
    if restants:
        return ProchainsOut(jour=aujourd_hui, libelle=_libelle(aujourd_hui, aujourd_hui),
                            rendez_vous=[rdv_out(r, fuseau) for r in restants])
    suivant = db.scalar(_visibles(doctor.id).where(RendezVous.debut >= demain).order_by(RendezVous.debut).limit(1))
    if suivant is None:
        return ProchainsOut(jour=None, libelle=None, rendez_vous=[])
    jour = _depuis_base(suivant.debut).astimezone(fuseau).date()
    rdvs = _entre(db, doctor, _minuit(jour, fuseau), _minuit(jour + timedelta(days=1), fuseau))
    return ProchainsOut(jour=jour, libelle=_libelle(jour, aujourd_hui), rendez_vous=[rdv_out(r, fuseau) for r in rdvs])


def rdv_a_venir(db: Session, doctor_id: int, patient_id: int, fuseau: ZoneInfo, limite: int = 10) -> list[RendezVous]:
    """Rendez-vous d'un patient pas encore terminés (en cours compris) : fiche du patient, résumé de Jarvis (10.7)."""
    now = maintenant(fuseau)
    proches = db.scalars(_visibles(doctor_id).where(RendezVous.patient_id == patient_id, RendezVous.debut >= now - DUREE_MAX)
                         .order_by(RendezVous.debut).limit(limite + 10))  # marge pour ceux déjà terminés, écartés ici
    return [r for r in proches if _depuis_base(r.debut) + timedelta(minutes=r.duree_minutes) > now][:limite]


@router.get("/patient/{patient_id}", response_model=list[RdvOut])
def a_venir(patient_id: int, fuseau: ZoneInfo = Depends(fuseau_medecin), db: Session = Depends(get_db),
            doctor: Doctor = Depends(current_doctor)):
    """Fiche du patient : ses rendez-vous pas encore terminés (en cours compris), les 10 prochains."""
    get_patient_or_404(db, doctor, patient_id)
    return [rdv_out(r, fuseau) for r in rdv_a_venir(db, doctor.id, patient_id, fuseau)]


@router.post("", status_code=201, response_model=RdvOut)
def creer(body: RdvIn, fuseau: ZoneInfo = Depends(fuseau_medecin), db: Session = Depends(get_db),
          doctor: Doctor = Depends(current_doctor)):
    r = RendezVous(doctor_id=doctor.id)
    _appliquer(db, doctor, r, body, fuseau)
    db.add(r)
    db.flush()
    audit.log(db, doctor.id, "rdv_create", "rendez_vous", r.id)
    db.commit()
    return rdv_out(r, fuseau)


@router.put("/{rid}", response_model=RdvOut)
def modifier(rid: int, body: RdvIn, fuseau: ZoneInfo = Depends(fuseau_medecin), db: Session = Depends(get_db),
             doctor: Doctor = Depends(current_doctor)):
    r = _rdv_ou_404(db, doctor, rid)
    _appliquer(db, doctor, r, body, fuseau)
    audit.log(db, doctor.id, "rdv_update", "rendez_vous", r.id)
    db.commit()
    return rdv_out(r, fuseau)


@router.delete("/{rid}", status_code=204)
def annuler(rid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    r = _rdv_ou_404(db, doctor, rid)
    db.delete(r)
    audit.log(db, doctor.id, "rdv_delete", "rendez_vous", rid)
    db.commit()
    return Response(status_code=204)
