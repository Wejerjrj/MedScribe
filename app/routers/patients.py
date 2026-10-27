"""Dossiers des patients : création (`creer_patient`, seul endroit où naît un dossier), liste et
recherche, fiche, modification champ par champ ou entière, accords SMS / e-mail datés, photo, résumé médical en PDF,
export, archivage et restauration. `get_patient_or_404` est le seul accès à un patient (isolation par médecin)."""

import base64
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from pydantic import ValidationError
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app import audit, crypto, photos
from app.cabinet_export import dossier_complet
from app.database import get_db
from app.i18n import ErreurApi
from app.models import Doctor, Patient
from app.pdf import render_resume
from app.schemas import (
    DossierChampIn,
    MessageOut,
    PatientDetail,
    PatientIn,
    PatientOut,
    PatientResume,
    PhotoOut,
    SuppressionOut,
)
from app.security import current_doctor

router = APIRouter(prefix="/api/patients", tags=["patients"])


def _like(q: str) -> str:
    """Motif LIKE sûr : les caractères % et _ saisis par l'utilisateur sont littéraux (sinon « _ » trouverait tout)."""
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def filtre_nom(recherche: str):
    """Filtre de recherche par nom : chaque mot doit figurer dans le nom ou le prénom.

    « Jean Dupont », « Dupont Jean » et « dup » trouvent Jean Dupont ; « Jean Martin » ne le trouve pas.
    Utilisé par la barre de recherche ET par Jarvis. Appeler avec une recherche non vide.
    """
    conditions = []
    for mot in recherche.split():
        motif = _like(mot)
        conditions.append(or_(Patient.nom.ilike(motif, escape="\\"), Patient.prenom.ilike(motif, escape="\\")))
    return and_(*conditions)


def get_patient_or_404(db: Session, doctor: Doctor, patient_id: int, archive: bool | None = False) -> Patient:
    """Un médecin ne peut JAMAIS atteindre le patient d'un autre : même réponse qu'un id inexistant.
    Un patient archivé est invisible partout, sauf dans l'espace « Archives » et pour la restauration
    (`archive=True`) ; `archive=None` : l'un ou l'autre (export complet pour une demande légale, étape 12.13)."""
    p = db.get(Patient, patient_id)
    if p is None or p.doctor_id != doctor.id or (archive is not None and (p.archived_at is not None) != archive):
        raise ErreurApi(404, "serveur.patient_introuvable")
    return p


@router.post("", status_code=201, response_model=PatientOut)
def create_patient(body: PatientIn, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    p = creer_patient(db, doctor, body)
    db.commit()
    return p


def creer_patient(db: Session, doctor: Doctor, donnees: PatientIn, action: str = "create") -> Patient:
    """Seul endroit où naît un dossier (formulaire, import CSV, Jarvis) : ligne du journal et accords datés. Le commit
    revient à l'appelant (un import est tout ou rien)."""
    p = Patient(doctor_id=doctor.id, **donnees.model_dump())
    db.add(p)
    db.flush()
    audit.log(db, doctor.id, action, "patient", p.id)
    dater_accords(db, doctor, p)
    return p


def dater_accords(db: Session, doctor: Doctor, p: Patient, sms_avant: bool = False, email_avant: bool = False) -> None:
    """Accords du patient aux SMS (étape 11.11) et aux e-mails (16.5b) : datés quand ils sont donnés, effacés quand ils
    sont retirés ; journalisés."""
    if p.sms_accepte != sms_avant:
        p.sms_accepte_le = datetime.now(UTC) if p.sms_accepte else None
        audit.log(db, doctor.id, "sms_accord" if p.sms_accepte else "sms_accord_retire", "patient", p.id)
    if p.email_accepte != email_avant:
        p.email_accepte_le = datetime.now(UTC) if p.email_accepte else None
        audit.log(db, doctor.id, "email_accord" if p.email_accepte else "email_accord_retire", "patient", p.id)


def patients_par_email(db: Session, doctor_id: int, email: str | None) -> list[Patient]:
    """Patients de CE médecin qui ont cette adresse (plusieurs : une famille), retrouvés par l'empreinte sans rien
    déchiffrer (16.5b, pour la messagerie 16.5c). Archivés compris : un ancien patient peut encore écrire."""
    empreintes = crypto.empreintes_email(doctor_id, email)
    if not empreintes:
        return []
    return list(db.scalars(select(Patient).where(Patient.doctor_id == doctor_id,
                                                 Patient.email_empreinte.in_(empreintes)).order_by(Patient.id)))


@router.get("", response_model=list[PatientResume])
def list_patients(response: Response, q: str = Query("", max_length=100), limit: int = Query(100, ge=1, le=200),
                  offset: int = Query(0, ge=0), db: Session = Depends(get_db),
                  doctor: Doctor = Depends(current_doctor)):
    """Une page de la liste (100 par défaut). En-tête `X-Total-Count` : le nombre total de patients trouvés (18.3 : un
    cabinet de 2 000 patients n'est plus annoncé « 100 » dans le menu, qui peut montrer la suite)."""
    criteres = [Patient.doctor_id == doctor.id, Patient.archived_at.is_(None), *([filtre_nom(q)] if q.strip() else [])]
    response.headers["X-Total-Count"] = str(db.scalar(select(func.count()).select_from(Patient).where(*criteres)))
    stmt = select(Patient).where(*criteres).order_by(Patient.nom, Patient.prenom, Patient.id)
    return db.scalars(stmt.limit(limit).offset(offset)).all()


@router.get("/{patient_id}", response_model=PatientDetail)
def read_patient(patient_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    p = get_patient_or_404(db, doctor, patient_id)
    audit.log(db, doctor.id, "view", "patient", p.id)
    db.commit()
    return PatientDetail(
        **PatientOut.model_validate(p).model_dump(),
        consultations=[
            {"id": c.id, "created_at": c.created_at, "status": c.status, "source": c.source,
             "motif": (c.compte_rendu or {}).get("motif_consultation", ""),
             # Écoute en direct pas terminée (13.1c) ; le flux n'est lu que pour une consultation pas encore rédigée.
             "en_direct": c.status in ("processing", "error") and c.flux is not None and not c.flux.termine,
             "a_relancer": c.status == "error" and c.flux is not None and c.flux.termine}
            for c in p.consultations if c.archived_at is None
        ],
    )


@router.get("/{patient_id}/resume-medical")
def resume_medical(patient_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Résumé médical en PDF à remettre au patient (étape 12.6) : remplace le bouton « Exporter » de la fiche."""
    p = get_patient_or_404(db, doctor, patient_id)
    audit.log(db, doctor.id, "resume_pdf", "patient", p.id)
    db.commit()
    return Response(render_resume(doctor, p), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="resume_medical_{p.id}.pdf"'})


@router.get("/{patient_id}/export")
def export_patient(patient_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Export complet (demande d'accès du patient à ses données, demandes légales) : tout le dossier en JSON, qu'il soit
    actif ou archivé (bouton « Export complet » de l'espace « Archives », étape 12.13)."""
    p = get_patient_or_404(db, doctor, patient_id, archive=None)
    audit.log(db, doctor.id, "export", "patient", p.id)
    db.commit()
    return dossier_complet(p)


def valeur_validee(p: Patient, champ: str, valeur):
    """Valeur d'un champ du dossier contrôlée avec les règles du formulaire (PatientIn) ; lève ValidationError."""
    actuel = PatientOut.model_validate(p).model_dump(exclude={"id", "created_at", "telephone_infos"})
    if champ != "telephone":
        # Un ancien numéro sans indicatif (avant 11.5) ne doit pas bloquer, par exemple, une allergie confirmée.
        actuel["telephone"] = None
    if isinstance(valeur, str):
        valeur = valeur.strip() or None
    return getattr(PatientIn(**{**actuel, champ: valeur}), champ)


@router.patch("/{patient_id}/dossier", response_model=PatientOut)
def modifier_champ(patient_id: int, body: DossierChampIn, db: Session = Depends(get_db),
                   doctor: Doctor = Depends(current_doctor)):
    """Un champ du dossier, confirmé par le médecin (ex. allergie retirée sur proposition de Jarvis)."""
    p = get_patient_or_404(db, doctor, patient_id)
    try:
        setattr(p, body.champ, valeur_validee(p, body.champ, body.valeur))
    except ValidationError as e:
        raise ErreurApi(422, "serveur.valeur_invalide", details="; ".join(err["msg"] for err in e.errors())) from None
    audit.log(db, doctor.id, "update", "patient", p.id)
    db.commit()
    return p


@router.put("/{patient_id}", response_model=PatientOut)
def update_patient(patient_id: int, body: PatientIn, db: Session = Depends(get_db),
                   doctor: Doctor = Depends(current_doctor)):
    """Met à jour les informations d'un patient existant (incluant les antécédents)."""
    p = get_patient_or_404(db, doctor, patient_id)
    accords_avant = (p.sms_accepte, p.email_accepte)

    # Met à jour dynamiquement tous les champs envoyés par le frontend
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(p, key, value)

    audit.log(db, doctor.id, "update", "patient", p.id)
    dater_accords(db, doctor, p, *accords_avant)
    db.commit()
    db.refresh(p)
    return p


@router.delete("/{patient_id}", response_model=SuppressionOut)
def delete_patient(patient_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Retire un patient de la liste du médecin.

    Conservation du dossier médical : s'il a des consultations ou des documents reçus VALIDÉS (étape 11.10), il est
    archivé (masqué, restaurable). Sinon rien n'est à conserver et il est effacé (droit à l'effacement). Durée de
    conservation et règle à faire valider par un juriste au regard de la loi israélienne (phase 14).
    """
    p = get_patient_or_404(db, doctor, patient_id)
    if any(c.status == "validated" for c in p.consultations) or any(f.statut == "valide" for f in p.fichiers):
        p.archived_at = datetime.now(UTC)
        audit.log(db, doctor.id, "archive", "patient", patient_id)
        db.commit()
        return SuppressionOut(resultat="archive")
    db.delete(p)
    audit.log(db, doctor.id, "delete", "patient", patient_id)
    db.commit()
    return SuppressionOut(resultat="supprime")


@router.get("/{patient_id}/messages", response_model=list[MessageOut])
def list_messages(patient_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """SMS envoyés (ou simulés) au patient par le médecin, du plus récent au plus ancien (étape 11.11). Les rappels de
    rendez-vous partent en arrière-plan et ne sont pas montrés (étape 12.2) ; ils restent dans l'export légal."""
    return [m for m in get_patient_or_404(db, doctor, patient_id).messages if m.type != "rappel_rdv"]


# ---------- Photo du patient (17.3e) : comme celle du médecin, mais chiffrée et isolée par médecin ----------

@router.put("/{patient_id}/photo", response_model=PatientOut)
def set_photo(patient_id: int, photo: UploadFile = File(...), db: Session = Depends(get_db),
              doctor: Doctor = Depends(current_doctor)):
    """Recadrée et ré-encodée (app/photos.py : plus de position GPS ni de fichier piégé) ; l'envoi n'est jamais gardé."""
    p = get_patient_or_404(db, doctor, patient_id)
    contenu = photo.file.read(photos.PHOTO_MAX_OCTETS + 1)
    if len(contenu) > photos.PHOTO_MAX_OCTETS:
        raise ErreurApi(413, "compte.photo_lourde")
    try:
        p.photo = photos.normaliser(contenu)
    except photos.PhotoInvalide as e:
        raise HTTPException(415, str(e)) from None
    audit.log(db, doctor.id, "patient_photo", "patient", patient_id)
    db.commit()
    return p


@router.get("/{patient_id}/photo", response_model=PhotoOut)
def get_photo(patient_id: int, response: Response, db: Session = Depends(get_db),
              doctor: Doctor = Depends(current_doctor)):
    p = get_patient_or_404(db, doctor, patient_id)
    if p.photo is None:
        raise ErreurApi(404, "serveur.aucune_photo")
    response.headers["Cache-Control"] = "no-store"
    return PhotoOut(photo="data:image/jpeg;base64," + base64.b64encode(p.photo).decode())


@router.delete("/{patient_id}/photo", response_model=PatientOut)
def delete_photo(patient_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    p = get_patient_or_404(db, doctor, patient_id)
    p.photo = None
    audit.log(db, doctor.id, "patient_photo_supprimee", "patient", patient_id)
    db.commit()
    return p


@router.post("/{patient_id}/restore", response_model=PatientOut)
def restore_patient(patient_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    p = get_patient_or_404(db, doctor, patient_id, archive=True)
    p.archived_at = None
    audit.log(db, doctor.id, "restore", "patient", patient_id)
    db.commit()
    return p
