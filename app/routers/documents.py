"""Documents médicaux reçus (étape 11.10) : dépôt d'un PDF, lecture par l'IA, relecture et validation par le médecin.

Un document d'un autre médecin, d'un patient archivé, inexistant, ou un PDF de consentement donne le même 404. Un
document validé fait partie du dossier médical : il n'est plus modifiable ni supprimable. Le PDF lui-même s'ouvre par
`GET /api/fichiers/{id}` (journalisé). Logique de lecture et contrôles : `app/documents.py`.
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
        get_patient_or_404(db, doctor, f.patient_id)  # patient archivé : ses documents sont masqués avec lui
    except HTTPException:
        raise ErreurApi(404, "serveur.document_introuvable") from None
    return f


def _modifiable(f: Fichier) -> None:
    if f.statut == "valide":
        raise ErreurApi(409, "serveur.document_valide")


def _ordre(f: Fichier) -> tuple:
    """À relire d'abord, puis du plus récent au plus ancien (date du document, sinon date de dépôt)."""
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
    """Le PDF est contrôlé, lu par l'IA, puis rangé « à relire ». Un échec de lecture ne le fait jamais perdre."""
    patient = get_patient_or_404(db, doctor, patient_id)
    contenu = _lire_pdf_envoye(fichier)
    # Lecture AVANT d'écrire en base : rien n'est verrouillé pendant l'appel à l'IA (jusqu'à une minute).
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
    """PDF joint dans le chat de Jarvis sans dossier ouvert (étape 11.10b) : à quel patient est-il destiné ? Les noms
    des patients DU médecin sont cherchés dans le texte du PDF, sans IA ; rien n'est enregistré. Le médecin choisit
    ensuite le dossier, puis le dépôt normal fait tous ses contrôles (dont le nom lu par l'IA)."""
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
    """Corrections du médecin pendant la relecture. Les alertes du dépôt restent affichées : elles disent ce que
    l'IA avait proposé, le médecin compare avec le PDF."""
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
    """Seulement avant validation (mauvais fichier, mauvais patient) : le PDF est effacé."""
    f = _get_document(db, doctor, document_id)
    _modifiable(f)
    # La pièce jointe d'e-mail d'où il vient redevient libre (SQLite n'applique pas seul le « SET NULL » de la clé).
    db.execute(update(PieceJointeCourriel).where(PieceJointeCourriel.fichier_id == f.id).values(fichier_id=None))
    db.delete(f)
    audit.log(db, doctor.id, "document_suppression", "fichier", document_id)
    db.commit()
    return Response(status_code=204)
