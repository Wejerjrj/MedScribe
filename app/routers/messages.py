"""Message au patient après des résultats (étape 11.13) : aperçu, puis envoi au clic du médecin.

Patient d'un autre médecin, archivé ou inexistant : même 404. L'envoi passe par `sms.envoyer_sms` (accord du patient,
portable, limite, historique chiffré, journal sans contenu). Un document cité doit être un document reçu du patient.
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
    """Texte proposé (rien n'est envoyé), et si l'envoi sera possible (accord du patient, portable)."""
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
    """Envoi du texte relu (et éventuellement modifié) par le médecin."""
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
