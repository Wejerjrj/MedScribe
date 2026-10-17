import base64
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, Response
from pydantic import ValidationError
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app import audit
from app.database import get_db
from app.i18n import ErreurApi
from app.models import Consultation, Doctor, Patient
from app.pdf import render_resume
from app.schemas import (
    ArchivesOut,
    ConsultationOut,
    DocumentOut,
    DossierChampIn,
    FichierOut,
    MessageOut,
    PatientDetail,
    PatientIn,
    PatientOut,
    PatientResume,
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


def get_patient_or_404(db: Session, doctor: Doctor, patient_id: int, archive: bool = False) -> Patient:
    """Un médecin ne peut JAMAIS atteindre le patient d'un autre : même réponse qu'un id inexistant.
    Un patient archivé est invisible partout, sauf pour la restauration (`archive=True`)."""
    p = db.get(Patient, patient_id)
    if p is None or p.doctor_id != doctor.id or (p.archived_at is not None) != archive:
        raise ErreurApi(404, "serveur.patient_introuvable")
    return p


@router.post("", status_code=201, response_model=PatientOut)
def create_patient(body: PatientIn, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    p = Patient(doctor_id=doctor.id, **body.model_dump())
    db.add(p)
    db.flush()
    audit.log(db, doctor.id, "create", "patient", p.id)
    _dater_accord_sms(db, doctor, p, False)
    db.commit()
    return p


def _dater_accord_sms(db: Session, doctor: Doctor, p: Patient, avant: bool) -> None:
    """Accord du patient aux SMS (étape 11.11) : daté quand il est donné, effacé quand il est retiré ; journalisé."""
    if p.sms_accepte == avant:
        return
    p.sms_accepte_le = datetime.now(UTC) if p.sms_accepte else None
    audit.log(db, doctor.id, "sms_accord" if p.sms_accepte else "sms_accord_retire", "patient", p.id)


@router.get("", response_model=list[PatientResume])
def list_patients(q: str = Query("", max_length=100), limit: int = Query(100, ge=1, le=200),
                  offset: int = Query(0, ge=0), db: Session = Depends(get_db),
                  doctor: Doctor = Depends(current_doctor)):
    stmt = select(Patient).where(Patient.doctor_id == doctor.id, Patient.archived_at.is_(None))
    if q.strip():
        stmt = stmt.where(filtre_nom(q))
    return db.scalars(stmt.order_by(Patient.nom, Patient.prenom).limit(limit).offset(offset)).all()


@router.get("/archives", response_model=ArchivesOut)
def list_archives(db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Patients archivés et consultations archivées (des patients actifs), pour consultation et restauration."""
    patients = db.scalars(select(Patient).where(Patient.doctor_id == doctor.id, Patient.archived_at.is_not(None))
                          .order_by(Patient.archived_at.desc())).all()
    consultations = db.scalars(
        select(Consultation).join(Patient)
        .where(Patient.doctor_id == doctor.id, Patient.archived_at.is_(None), Consultation.archived_at.is_not(None))
        .order_by(Consultation.archived_at.desc())).all()
    audit.log(db, doctor.id, "view", "archives")
    db.commit()
    return ArchivesOut(
        patients=[{"id": p.id, "nom": p.nom, "prenom": p.prenom, "archived_at": p.archived_at} for p in patients],
        consultations=[{"id": c.id, "patient_id": c.patient_id, "patient": f"{c.patient.prenom} {c.patient.nom}",
                        "created_at": c.created_at, "archived_at": c.archived_at,
                        "motif": (c.compte_rendu or {}).get("motif_consultation", "")} for c in consultations],
    )


@router.get("/{patient_id}", response_model=PatientDetail)
def read_patient(patient_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    p = get_patient_or_404(db, doctor, patient_id)
    audit.log(db, doctor.id, "view", "patient", p.id)
    db.commit()
    return PatientDetail(
        **PatientOut.model_validate(p).model_dump(),
        consultations=[
            {"id": c.id, "created_at": c.created_at, "status": c.status, "source": c.source,
             "motif": (c.compte_rendu or {}).get("motif_consultation", "")}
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
    """Portabilité des données (RGPD art. 20) : tout le dossier du patient en JSON."""
    from app.config import FUSEAU
    from app.routers.agenda import maintenant, rdv_out  # import local : agenda importe déjà ce module
    from app.routers.taches import tache_out

    p = get_patient_or_404(db, doctor, patient_id)
    audit.log(db, doctor.id, "export", "patient", p.id)
    db.commit()
    return {
        "patient": PatientOut.model_validate(p).model_dump(mode="json"),
        # Les analyses « processing » / « error » n'ont pas encore de contenu valide : on ne les exporte pas.
        "consultations": [
            ConsultationOut.model_validate(c).model_dump(mode="json")
            for c in p.consultations if c.status in ("draft", "validated")
        ],
        "rendez_vous": [rdv_out(r).model_dump(mode="json") for r in sorted(p.rendez_vous, key=lambda r: r.debut)],
        "taches": [tache_out(t, maintenant(FUSEAU).date()).model_dump(mode="json")
                   for t in sorted(p.taches, key=lambda t: (t.echeance, t.id))],
        # PDF de consentement et documents reçus (étape 11.3), avec leur contenu : le dossier doit être complet.
        # SMS envoyés ou simulés (étape 11.11).
        "messages": [MessageOut.model_validate(m).model_dump(mode="json") for m in p.messages],
        # Document reçu : aussi ce qui en a été relu et validé (étape 11.10).
        "fichiers": [{**FichierOut.model_validate(f).model_dump(mode="json"), "type_mime": f.type_mime,
                      **(DocumentOut.model_validate(f).model_dump(
                          mode="json", include={"statut", "valide_le", "analyse", "alertes"})
                         if f.categorie == "document" else {}),
                      "contenu_base64": base64.b64encode(f.contenu).decode()} for f in p.fichiers],
    }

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
    accord_avant = p.sms_accepte

    # Met à jour dynamiquement tous les champs envoyés par le frontend
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(p, key, value)

    audit.log(db, doctor.id, "update", "patient", p.id)
    _dater_accord_sms(db, doctor, p, accord_avant)
    db.commit()
    db.refresh(p)
    return p


@router.delete("/{patient_id}", response_model=SuppressionOut)
def delete_patient(patient_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Retire un patient de la liste du médecin.

    Conservation du dossier médical (20 ans en principe en France) : s'il a des consultations ou des documents reçus
    VALIDÉS (étape 11.10), il est archivé (masqué, restaurable). Sinon rien n'est à conserver et il est effacé (RGPD
    art. 17). Règle à faire valider par un juriste (ROADMAP 6.5).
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


@router.post("/{patient_id}/restore", response_model=PatientOut)
def restore_patient(patient_id: int, db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    p = get_patient_or_404(db, doctor, patient_id, archive=True)
    p.archived_at = None
    audit.log(db, doctor.id, "restore", "patient", patient_id)
    db.commit()
    return p
