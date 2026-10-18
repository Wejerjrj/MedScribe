"""Espace « Archives » (étape 12.13, remarque R4 du propriétaire) : ce qui a quitté l'activité du cabinet.

Patients partis (archivés avec leur dossier) et consultations archivées à part : tout se LIT ici sans désarchiver
(dossier, consultations, PDF), rien ne s'y écrit. Désarchiver se fait au choix, par les routes `restore` des patients
et des consultations ; l'export complet (demandes légales) est `GET /api/patients/{id}/export`. Un élément d'un autre
médecin, actif ou inexistant donne le même 404. Chaque lecture est journalisée. Jarvis n'y a pas accès : ses outils ne
voient que les dossiers actifs.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit
from app.database import get_db
from app.i18n import ErreurApi
from app.models import Consultation, Doctor, Fichier, Patient
from app.routers.consultations import reponse_pdf
from app.routers.fichiers import reponse_fichier
from app.routers.patients import get_patient_or_404
from app.schemas import ArchivesOut, ConsultationArchiveDetail, ConsultationOut, PatientArchiveDetail, PatientOut
from app.security import current_doctor

router = APIRouter(prefix="/api/archives", tags=["archives"])

CONSERVEES = ("draft", "validated")  # une analyse en cours ou en erreur n'a aucun contenu à conserver


def _motif(c: Consultation) -> str:
    return (c.compte_rendu or {}).get("motif_consultation", "")


def _consultation_archivee(db: Session, doctor: Doctor, cid: int) -> Consultation:
    """Consultation archivée à part, ou d'un patient archivé ; sinon le même 404 qu'un id inexistant."""
    c = db.get(Consultation, cid)
    if c is None or c.patient.doctor_id != doctor.id or c.status not in CONSERVEES \
            or (c.archived_at is None and c.patient.archived_at is None):
        raise ErreurApi(404, "serveur.consultation_introuvable")
    return c


@router.get("", response_model=ArchivesOut)
def lister(db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Patients archivés (avec le nombre de consultations de leur dossier, compté par la base en une requête) et
    consultations archivées à part des patients actifs, les plus récemment archivés d'abord."""
    nombre = (select(func.count(Consultation.id))
              .where(Consultation.patient_id == Patient.id, Consultation.status.in_(CONSERVEES))
              .correlate(Patient).scalar_subquery())
    patients = db.execute(select(Patient, nombre).where(Patient.doctor_id == doctor.id, Patient.archived_at.is_not(None))
                          .order_by(Patient.archived_at.desc())).all()
    consultations = db.scalars(
        select(Consultation).join(Patient)
        .where(Patient.doctor_id == doctor.id, Patient.archived_at.is_(None), Consultation.archived_at.is_not(None))
        .order_by(Consultation.archived_at.desc())).all()
    audit.log(db, doctor.id, "view", "archives")
    db.commit()
    return ArchivesOut(
        patients=[{"id": p.id, "nom": p.nom, "prenom": p.prenom, "date_naissance": p.date_naissance,
                   "archived_at": p.archived_at, "consultations": n} for p, n in patients],
        consultations=[{"id": c.id, "patient_id": c.patient_id, "patient": f"{c.patient.prenom} {c.patient.nom}",
                        "created_at": c.created_at, "archived_at": c.archived_at, "motif": _motif(c)}
                       for c in consultations],
    )


@router.get("/patients/{patient_id}", response_model=PatientArchiveDetail)
def lire_patient(patient_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Dossier complet d'un patient archivé : identité, dossier médical, toutes ses consultations conservées (même
    celles archivées à part) et ses PDF (consentements, documents reçus), sans leur contenu."""
    p = get_patient_or_404(db, doctor, patient_id, archive=True)
    audit.log(db, doctor.id, "view_archive", "patient", p.id)
    db.commit()
    return PatientArchiveDetail(
        **PatientOut.model_validate(p).model_dump(), archived_at=p.archived_at,
        consultations=[{"id": c.id, "created_at": c.created_at, "status": c.status, "source": c.source,
                        "motif": _motif(c), "archivee": c.archived_at is not None}
                       for c in p.consultations if c.status in CONSERVEES],
        fichiers=[{"id": f.id, "categorie": f.categorie, "consultation_id": f.consultation_id, "nom": f.nom,
                   "taille": f.taille, "created_at": f.created_at, "statut": f.statut,
                   "titre": (f.analyse or {}).get("titre") or None} for f in p.fichiers],
    )


@router.get("/consultations/{cid}", response_model=ConsultationArchiveDetail)
def lire_consultation(cid: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    c = _consultation_archivee(db, doctor, cid)
    audit.log(db, doctor.id, "view_archive", "consultation", c.id)
    db.commit()
    return ConsultationArchiveDetail(**ConsultationOut.model_validate(c).model_dump(), archived_at=c.archived_at,
                                     patient=f"{c.patient.prenom} {c.patient.nom}",
                                     patient_archive=c.patient.archived_at is not None)


@router.get("/consultations/{cid}/pdf")
def pdf_consultation(cid: int, kind: str = Query("cr", pattern="^(cr|ordonnance)$"), db: Session = Depends(get_db),
                     doctor: Doctor = Depends(current_doctor)):
    return reponse_pdf(db, doctor, _consultation_archivee(db, doctor, cid), kind)


@router.get("/fichiers/{fichier_id}")
def lire_fichier(fichier_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """PDF d'un patient archivé, ou consentement d'une consultation archivée à part. Ceux des dossiers actifs
    s'ouvrent par `GET /api/fichiers/{id}`."""
    f = db.get(Fichier, fichier_id)
    if f is None or f.doctor_id != doctor.id or f.patient.doctor_id != doctor.id \
            or (f.patient.archived_at is None and (f.consultation is None or f.consultation.archived_at is None)):
        raise ErreurApi(404, "serveur.fichier_introuvable")
    return reponse_fichier(db, doctor, f)
