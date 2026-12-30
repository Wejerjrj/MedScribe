"""Message to the patient after results (step 11.13): preview, then sending on the doctor's click.

Patient of another doctor, archived or non-existent: same 404. Sending goes through `sms.envoyer_sms` (patient consent,
mobile, limit, encrypted history, log without content). A cited document must be a document received for the patient.
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import resultats, sms
from app.database import get_db
from app.i18n import ErreurApi
from app.models import Doctor, Fichier
from app.routers.patients import get_patient_or_404
from app.schemas import ApercuResultatsOut, MessageOut, ResultatsApercuIn, ResultatsEnvoiIn
from app.security import current_doctor

router = APIRouter(prefix="/api/patients", tags=["messages"])


@router.post("/{patient_id}/messages/resultats/apercu", response_model=ApercuResultatsOut)
def apercu(patient_id: int, body: ResultatsApercuIn, db: Session = Depends(get_db),
           doctor: Doctor = Depends(current_doctor)):
    """Proposed text (nothing is sent), and whether sending will be possible (patient consent, mobile)."""
    patient = get_patient_or_404(db, doctor, patient_id)
    texte = resultats.rediger(patient, doctor, body.examen, body.appreciation, body.conseil)
    try:
        sms.verifier_destinataire(patient, doctor)
        raison = None
    except sms.EnvoiRefuse as e:
        raison = str(e)
    return ApercuResultatsOut(texte=texte, langue=resultats.langue_du_patient(patient, doctor),
                              segments=sms.segments(texte), envoi_possible=raison is None, raison=raison)


@router.post("/{patient_id}/messages/resultats", status_code=201, response_model=MessageOut)
def envoyer(patient_id: int, body: ResultatsEnvoiIn, db: Session = Depends(get_db),
            doctor: Doctor = Depends(current_doctor)):
    """Sends the text reviewed (and possibly changed) by the doctor."""
    patient = get_patient_or_404(db, doctor, patient_id)
    if body.document_id is not None:
        f = db.get(Fichier, body.document_id)
        if f is None or f.patient_id != patient.id or f.categorie != "document":
            raise ErreurApi(404, "serveur.document_introuvable")
    try:
        m = sms.envoyer_sms(db, doctor, patient, body.texte, "resultats", document_id=body.document_id)
    except sms.EnvoiRefuse as e:
        raise HTTPException(400, str(e)) from None
    db.commit()
    return m
