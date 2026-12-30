"""Received medical documents (step 11.10): upload of a PDF, reading by the AI, review and validation by the doctor.

A document of another doctor, of an archived patient, non-existent, or a consent PDF gives the same 404. A validated document
is part of the medical record: it can no longer be changed or removed. The PDF itself opens through `GET /api/fichiers/{id}`
(logged). Reading logic and checks: `app/documents.py`.
"""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy import update
from sqlalchemy.orm import Session

from app import audit, documents, fichiers
from app.database import get_db
from app.i18n import ErreurApi
from app.models import Doctor, Fichier, Patient, PieceJointeCourriel
from app.routers.patients import get_patient_or_404
from app.schemas import AnalyseDocument, DocumentOut, PatientProbable
from app.security import current_doctor, generate_limiter

router = APIRouter(prefix="/api", tags=["documents"])


def _get_document(db: Session, doctor: Doctor, document_id: int) -> Fichier:
    f = db.get(Fichier, document_id)
    if f is None or f.doctor_id != doctor.id or f.categorie != "document":
        raise ErreurApi(404, "serveur.document_introuvable")
    try:
        get_patient_or_404(db, doctor, f.patient_id)  # archived patient: their documents are hidden with them
    except HTTPException:
        raise ErreurApi(404, "serveur.document_introuvable") from None
    return f


def _modifiable(f: Fichier) -> None:
    if f.statut == "valide":
        raise ErreurApi(409, "serveur.document_valide")


def _ordre(f: Fichier) -> tuple:
    """To review first, then from the newest to the oldest (date of the document, otherwise upload date)."""
    return f.statut == "valide", -documents.date_du_document(f).toordinal(), -f.id


def _lire_pdf_envoye(fichier: UploadFile) -> bytes:
    contenu = fichier.file.read(fichiers.taille_max() + 1)
    try:
        fichiers.verifier_pdf(contenu)
    except fichiers.FichierInvalide as e:
        raise HTTPException(400, str(e)) from None
    return contenu


@router.get("/patients/{patient_id}/documents", response_model=list[DocumentOut])
def lister(patient_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    p = get_patient_or_404(db, doctor, patient_id)
    return sorted((f for f in p.fichiers if f.categorie == "document"), key=_ordre)


@router.post("/patients/{patient_id}/documents", status_code=201, response_model=DocumentOut,
             dependencies=[Depends(generate_limiter)])
def deposer(patient_id: int, fichier: UploadFile = File(...), db: Session = Depends(get_db),
            doctor: Doctor = Depends(current_doctor)):
    """The PDF is checked, read by the AI, then filed "to review". A reading failure never makes it lost."""
    patient = get_patient_or_404(db, doctor, patient_id)
    contenu = _lire_pdf_envoye(fichier)
    # Reading BEFORE writing to the database: nothing is locked during the call to the AI (up to a minute).
    lecture = documents.analyser(contenu, patient, doctor.langue)
    f = fichiers.enregistrer(db, doctor.id, patient, contenu, fichier.filename or "", "document")  # « a_relire »
    f.analyse = lecture.analyse.model_dump(mode="json")
    f.alertes = lecture.alertes
    f.model, f.prompt_version = lecture.model, lecture.prompt_version
    audit.log(db, doctor.id, "document_analyse", "fichier", f.id)
    db.commit()
    return f


@router.post("/documents/patients-probables", response_model=list[PatientProbable])
def patients_probables(fichier: UploadFile = File(...), db: Session = Depends(get_db),
                       doctor: Doctor = Depends(current_doctor)):
    """PDF attached in Jarvis's chat with no record open (step 11.10b): which patient is it for? The names of THE doctor's
    patients are searched for in the text of the PDF, without AI; nothing is saved. The doctor then chooses the record,
    then the normal upload makes all its checks (including the name read by the AI)."""
    contenu = _lire_pdf_envoye(fichier)
    patients = db.query(Patient).filter(Patient.doctor_id == doctor.id, Patient.archived_at.is_(None)).all()
    trouves = documents.patients_cites(contenu, patients)[:documents.PROBABLES_MAX]
    audit.log(db, doctor.id, "document_identification", "patient")
    db.commit()
    return [PatientProbable(id=p.id, nom=f"{p.prenom} {p.nom.upper()}") for p in trouves]


@router.get("/documents/{document_id}", response_model=DocumentOut)
def lire(document_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    return _get_document(db, doctor, document_id)


@router.put("/documents/{document_id}", response_model=DocumentOut)
def corriger(document_id: int, body: AnalyseDocument, db: Session = Depends(get_db),
             doctor: Doctor = Depends(current_doctor)):
    """The doctor's corrections during the review. The upload warnings stay shown: they say what the AI had proposed, the
    doctor compares with the PDF."""
    f = _get_document(db, doctor, document_id)
    _modifiable(f)
    f.analyse = body.model_dump(mode="json")
    audit.log(db, doctor.id, "document_modif", "fichier", f.id)
    db.commit()
    return f


@router.post("/documents/{document_id}/valider", response_model=DocumentOut)
def valider(document_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    f = _get_document(db, doctor, document_id)
    _modifiable(f)
    f.statut, f.valide_le = "valide", datetime.now(UTC)
    audit.log(db, doctor.id, "document_validation", "fichier", f.id)
    db.commit()
    return f


@router.delete("/documents/{document_id}", status_code=204)
def supprimer(document_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Only before validation (wrong file, wrong patient): the PDF is erased."""
    f = _get_document(db, doctor, document_id)
    _modifiable(f)
    # The e-mail attachment it comes from becomes free again (SQLite does not apply the key's "SET NULL" on its own).
    db.execute(update(PieceJointeCourriel).where(PieceJointeCourriel.fichier_id == f.id).values(fichier_id=None))
    db.delete(f)
    audit.log(db, doctor.id, "document_suppression", "fichier", document_id)
    db.commit()
    return Response(status_code=204)
