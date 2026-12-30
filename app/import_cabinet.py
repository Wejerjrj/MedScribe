"""Import of a MedScribe export (step 16.2c, decision 16.1): the practice ZIP (or its `donnees.json`).

Everything is checked again with the application's rules (nothing from the file is trusted: neither ids nor doctor); a
patient with a damaged part is skipped entirely, with the reason (never half a record); the preview writes nothing; the
import is "all or nothing". Messages (text messages) and e-mails have no place in a new practice: counted and reported."""

import base64
import binascii
import io
import json
import zipfile
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError
from sqlalchemy.orm import Session

from app import audit, photos
from app.cabinet_export import FORMAT, VERSION
from app.database import en_utc
from app.fichiers import FichierInvalide, nom_propre, verifier_pdf
from app.i18n import ErreurApi
from app.import_patients import _est_doublon, _existants
from app.models import Consultation, Fichier, Patient, RendezVous, Tache
from app.schemas import (
    TRANSCRIPTION_MAX,
    AnalyseDocument,
    Complement,
    CompteRenduOut,
    Ordonnance,
    PatientIn,
    VersionConsultation,
)

MAX_OCTETS = 100 * 1024 * 1024  # uploaded file
MAX_JSON = 400 * 1024 * 1024  # donnees.json once decompressed (protects against a ZIP "bomb")
MAX_PATIENTS = 5000
TYPE_PDF = "application/pdf"


class ConsultationImport(BaseModel):
    """Consultation from an export: only what can be restored (no id from the file is kept)."""
    model_config = ConfigDict(extra="ignore")
    id: int | None = None  # old id: used only to attach the files to the new consultation
    created_at: datetime
    source: Literal["audio", "texte", "manuel"]  # "manuel": consultation without recording (step 12.4)
    status: Literal["draft", "validated"]
    validated_at: datetime | None = None
    transcription: str | None = Field(default=None, max_length=TRANSCRIPTION_MAX)
    compte_rendu: CompteRenduOut
    ordonnance: Ordonnance
    warnings: list[str] = Field(default_factory=list, max_length=200)
    complements: list[Complement] = Field(default_factory=list, max_length=200)
    versions: list[VersionConsultation] = Field(default_factory=list, max_length=200)
    langue_source: str | None = Field(default=None, max_length=8)
    modifiee_le: datetime | None = None
    model: str = Field(default="", max_length=60)
    prompt_version: str = Field(default="", max_length=10)


class RdvImport(BaseModel):
    model_config = ConfigDict(extra="ignore")
    debut: datetime
    duree_minutes: int = Field(default=20, ge=5, le=480)
    motif: str | None = Field(default=None, max_length=300)


class TacheImport(BaseModel):
    model_config = ConfigDict(extra="ignore")
    texte: str = Field(min_length=1, max_length=300)
    echeance: date
    faite: bool = False


class FichierImport(BaseModel):
    model_config = ConfigDict(extra="ignore")
    categorie: Literal["consentement", "document"]
    consultation_id: int | None = None
    nom: str = Field(max_length=300)
    created_at: datetime | None = None
    statut: Literal["a_relire", "valide"] | None = None
    valide_le: datetime | None = None
    analyse: dict | None = None
    alertes: list[str] | None = None


@dataclass
class FichierPret:
    modele: FichierImport
    contenu: bytes


@dataclass
class PatientPret:
    patient: PatientIn
    archive: bool
    consultations: list = field(default_factory=list)
    rdv: list = field(default_factory=list)
    taches: list = field(default_factory=list)
    fichiers: list = field(default_factory=list)
    accords: dict = field(default_factory=dict)  # "sms_accepte_le" / "email_accepte_le" → date of the consent
    photo: bytes | None = None  # re-encoded by app/photos.py (17.3e), never the file's image as it is


# The patient's consents (text messages 11.11, e-mails 16.5b): taken over with their date; a consent without a valid date
# (file edited by hand, a date in the future) is not taken over: the doctor asks the patient again.
ACCORDS = (("sms_accepte", "sms_accepte_le"), ("email_accepte", "email_accepte_le"))
_DATE_ACCORD = TypeAdapter(datetime | None)


def _accords(pret: "PatientPret", brut: dict) -> None:
    for accord, champ_date in ACCORDS:
        if not getattr(pret.patient, accord):
            continue
        try:
            quand = _utc(_DATE_ACCORD.validate_python(brut.get(champ_date)))  # without a time zone (SQLite) = UTC
        except ValidationError:
            quand = None
        if quand is None or quand > datetime.now(UTC):
            setattr(pret.patient, accord, False)
        else:
            pret.accords[champ_date] = quand


@dataclass
class Analyse:
    prets: list = field(default_factory=list)
    doublons: list = field(default_factory=list)
    invalides: list = field(default_factory=list)
    messages_ignores: int = 0


def lire(brut: bytes) -> dict:
    """The content of `donnees.json`, of a ZIP or of a bare JSON file; clear errors, bounded sizes."""
    if not brut.strip():
        raise ErreurApi(422, "serveur.import_vide")
    if len(brut) > MAX_OCTETS:
        raise ErreurApi(413, "serveur.import_trop_gros", max=MAX_OCTETS // (1024 * 1024))
    if brut[:2] == b"PK":
        try:
            with zipfile.ZipFile(io.BytesIO(brut)) as z:
                try:
                    info = z.getinfo("donnees.json")
                except KeyError:
                    raise ErreurApi(422, "serveur.import_format") from None
                if info.file_size > MAX_JSON:
                    raise ErreurApi(413, "serveur.import_trop_gros", max=MAX_JSON // (1024 * 1024))
                with z.open(info) as f:
                    contenu = f.read(MAX_JSON + 1)  # the announced size can lie: the reading is bounded
        except zipfile.BadZipFile:
            raise ErreurApi(422, "serveur.import_illisible") from None
        if len(contenu) > MAX_JSON:
            raise ErreurApi(413, "serveur.import_trop_gros", max=MAX_JSON // (1024 * 1024))
    else:
        contenu = brut
    try:
        d = json.loads(contenu)
    except (ValueError, UnicodeDecodeError):
        raise ErreurApi(422, "serveur.import_illisible") from None
    if not isinstance(d, dict) or d.get("format") != FORMAT or d.get("version") != VERSION \
            or not isinstance(d.get("patients"), list):
        raise ErreurApi(422, "serveur.import_format")
    if len(d["patients"]) > MAX_PATIENTS:
        raise ErreurApi(413, "serveur.import_trop_de_lignes", max=MAX_PATIENTS)
    return d


def _liste(entree: dict, cle: str) -> list:
    v = entree.get(cle)
    if not isinstance(v, list):
        raise ValueError(cle)
    return v


def _preparer(entree) -> PatientPret:
    """A patient of the export → their validated data; raises ValueError(reason) if a part is unusable."""
    if not isinstance(entree, dict) or not isinstance(entree.get("patient"), dict):
        raise ValueError("patient_invalide")
    try:
        champs = {k: v for k, v in entree["patient"].items() if k in PatientIn.model_fields}
        pret = PatientPret(PatientIn(**champs), archive=entree.get("archive") is True)
    except (ValidationError, TypeError):
        raise ValueError("patient_invalide") from None
    _accords(pret, entree["patient"])
    try:
        pret.consultations = [ConsultationImport.model_validate(c) for c in _liste(entree, "consultations")]
    except (ValidationError, ValueError):
        raise ValueError("consultation_invalide") from None
    try:
        pret.rdv = [RdvImport.model_validate(r) for r in _liste(entree, "rendez_vous")]
        pret.taches = [TacheImport.model_validate(t) for t in _liste(entree, "taches")]
    except (ValidationError, ValueError):
        raise ValueError("agenda_invalide") from None
    try:
        for f in _liste(entree, "fichiers"):
            modele = FichierImport.model_validate(f)
            contenu = base64.b64decode(f.get("contenu_base64") or "", validate=True)
            verifier_pdf(contenu)
            if modele.analyse is not None:
                AnalyseDocument.model_validate(modele.analyse)
            pret.fichiers.append(FichierPret(modele, contenu))
    except (ValidationError, ValueError, binascii.Error, FichierInvalide):
        raise ValueError("fichier_invalide") from None
    if entree.get("photo_base64"):
        try:
            brut = base64.b64decode(entree["photo_base64"], validate=True)
            if len(brut) > photos.PHOTO_MAX_OCTETS:
                raise ValueError("photo_invalide")
            pret.photo = photos.normaliser(brut)
        except (TypeError, ValueError, binascii.Error):  # PhotoInvalide inherits from ValueError
            raise ValueError("photo_invalide") from None
    return pret


def analyser(db: Session, doctor_id: int, brut: bytes) -> Analyse:
    d = lire(brut)
    existants = _existants(db, doctor_id)
    dans_le_fichier: dict = {}
    a = Analyse()
    for entree in d["patients"]:
        nom = ""
        try:
            pret = _preparer(entree)
        except ValueError as e:
            if isinstance(entree, dict) and isinstance(entree.get("patient"), dict):
                nom = f"{entree['patient'].get('nom', '')} {entree['patient'].get('prenom', '')}".strip()
            a.invalides.append({"nom": nom, "raison": str(e)})
            continue
        p = pret.patient
        nom = f"{p.nom} {p.prenom}"
        motif = ("existant" if _est_doublon(existants, p.nom, p.prenom, p.date_naissance)
                 else "fichier" if _est_doublon(dans_le_fichier, p.nom, p.prenom, p.date_naissance) else None)
        if motif:
            a.doublons.append({"nom": nom, "motif": motif})
            continue
        dans_le_fichier.setdefault((p.nom.casefold(), p.prenom.casefold()), []).append(p.date_naissance)
        a.prets.append(pret)
        a.messages_ignores += sum(len(entree[cle]) if isinstance(entree.get(cle), list) else 0
                                  for cle in ("messages", "courriels", "demandes_patient", "echanges_patient"))
    return a


def totaux(a: Analyse) -> dict:
    return {"patients": len(a.prets), "consultations": sum(len(p.consultations) for p in a.prets),
            "rendez_vous": sum(len(p.rdv) for p in a.prets), "taches": sum(len(p.taches) for p in a.prets),
            "fichiers": sum(len(p.fichiers) for p in a.prets)}


def apercu(a: Analyse) -> dict:
    return {**totaux(a), "doublons": len(a.doublons), "doublons_liste": a.doublons[:50],
            "invalides": a.invalides[:50], "nb_invalides": len(a.invalides), "messages_ignores": a.messages_ignores,
            "exemples": [f"{p.patient.nom} {p.patient.prenom}" for p in a.prets[:5]]}


def _utc(d: datetime | None) -> datetime | None:
    return None if d is None else en_utc(d).astimezone(UTC)


def ecrire(db: Session, doctor_id: int, a: Analyse) -> dict:
    """Creates everything that was analysed (the caller commits: all or nothing)."""
    maintenant = datetime.now(UTC)
    for pret in a.prets:
        p = Patient(doctor_id=doctor_id, **pret.patient.model_dump(), **pret.accords,
                    archived_at=maintenant if pret.archive else None, photo=pret.photo)
        db.add(p)
        db.flush()
        audit.log(db, doctor_id, "create", "patient", p.id)
        nouvelles: dict[int, int] = {}
        for c in pret.consultations:
            valide = c.status == "validated"
            nouvelle = Consultation(
                patient_id=p.id, created_at=_utc(c.created_at), source=c.source, status=c.status,
                validated_at=_utc(c.validated_at or c.created_at) if valide else None,
                transcription=c.transcription, compte_rendu=c.compte_rendu.a_enregistrer(),
                ordonnance=c.ordonnance.model_dump(), warnings=c.warnings,
                complements=[x.model_dump(mode="json") for x in c.complements],
                versions=[v.model_dump(mode="json") for v in c.versions],
                modifiee_le=_utc(c.modifiee_le), model=c.model, prompt_version=c.prompt_version,
                langue_source=c.langue_source)
            db.add(nouvelle)
            db.flush()
            if c.id is not None:
                nouvelles[c.id] = nouvelle.id
        for r in pret.rdv:
            db.add(RendezVous(doctor_id=doctor_id, patient_id=p.id, debut=_utc(r.debut),
                              duree_minutes=r.duree_minutes, motif=r.motif))
        for t in pret.taches:
            db.add(Tache(doctor_id=doctor_id, patient_id=p.id, texte=t.texte, echeance=t.echeance,
                         faite_le=maintenant if t.faite else None))
        for f in pret.fichiers:
            m = f.modele
            db.add(Fichier(doctor_id=doctor_id, patient_id=p.id, consultation_id=nouvelles.get(m.consultation_id),
                           categorie=m.categorie, nom=nom_propre(m.nom), type_mime=TYPE_PDF, taille=len(f.contenu),
                           contenu=f.contenu, created_at=_utc(m.created_at) or maintenant,
                           statut=(m.statut or "a_relire") if m.categorie == "document" else None,
                           valide_le=_utc(m.valide_le) if m.statut == "valide" else None,
                           analyse=m.analyse, alertes=m.alertes))
    audit.log(db, doctor_id, "import_cabinet", "cabinet", doctor_id)
    return {**totaux(a), "doublons_ignores": len(a.doublons), "invalides": len(a.invalides)}
