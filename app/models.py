"""Database tables (SQLAlchemy 2). All health data is in an encrypted column (`app.crypto`); each row belongs to a doctor
(`doctor_id`, directly or through the patient): this is the basis of the isolation."""

from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    LargeBinary,
    SmallInteger,
    String,
    UniqueConstraint,
    event,
    false,
    true,
)
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship

from app.crypto import EncryptedBytes, EncryptedJSON, EncryptedText, empreinte_email
from app.database import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class Doctor(Base):
    __tablename__ = "doctors"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(120))
    specialty: Mapped[str] = mapped_column(String(80), default="Médecine générale")
    # Professional contact details (public, printed on the PDFs and Jarvis's documents): not encrypted.
    # Null for accounts created before step 7.4: the interface asks them to complete the profile.
    adresse_cabinet: Mapped[str | None] = mapped_column(String(300))
    code_postal: Mapped[str | None] = mapped_column(String(7))  # 7 chiffres (anciens comptes de France : 5)
    ville: Mapped[str | None] = mapped_column(String(100))
    telephone: Mapped[str | None] = mapped_column(String(30))
    # Ministry of Health licence number (מ.ר., step 12.9): the doctor's only identifier (13.5b).
    numero_licence: Mapped[str | None] = mapped_column(String(10))
    # Profile photo: a 256 px JPEG re-encoded by app/photos.py (never the uploaded file as it is).
    photo: Mapped[bytes | None] = mapped_column(LargeBinary)
    # Signature (step 12.7): a transparent PNG cleaned by app/signatures.py, encrypted, placed on their PDFs. Deferred: not
    # read (or decrypted) at every request, only for a PDF or "My account".
    signature: Mapped[bytes | None] = mapped_column(EncryptedBytes, deferred=True)
    # Key of the audio kept on the computer (step 14.3b2): 32 random bytes drawn at the first request, never replaced (audio
    # already encrypted would become unreadable), given only to the logged-in doctor (AES-GCM in the browser). Deferred: read
    # only by GET /api/auth/cle-audio.
    cle_audio: Mapped[bytes | None] = mapped_column(EncryptedBytes, deferred=True)
    prompt_personnalise: Mapped[str | None] = mapped_column(EncryptedText)
    # Settings (step 11.6): "auto" (like the device) | "clair" | "sombre".
    theme: Mapped[str] = mapped_column(String(10), default="auto", server_default="auto")
    # Application language (step 11.7): a code from app/langues.py ("fr", "he"...).
    langue: Mapped[str] = mapped_column(String(5), default="fr", server_default="fr")
    # Text message reminders 24 h before appointments (step 11.12): on by default (the owner's choice), at the practice's
    # time (IANA name: the calendar itself follows the doctor's device).
    rappels_actifs: Mapped[bool] = mapped_column(default=True, server_default=true())
    # Israel time (13.5b; the old accounts in France moved to it through the 13.5d migration).
    fuseau: Mapped[str] = mapped_column(String(64), default="Asia/Jerusalem", server_default="Asia/Jerusalem")
    # Site colour (step 12.12c): a hue from 0 to 359° chosen in the rainbow bar of the Settings; empty = the original colour
    # (indigo). Every colour derives from it (app/couleurs.py).
    couleur: Mapped[int | None] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Protection against brute force (per account, on top of the per-IP limiter): see routers/auth.py.
    failed_logins: Mapped[int] = mapped_column(default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Two-factor authentication (see app/totp.py). Encrypted secret; backup codes stored as SHA-256 fingerprints.
    totp_enabled: Mapped[bool] = mapped_column(default=False, server_default=false())
    totp_secret: Mapped[str | None] = mapped_column(EncryptedText)
    @property
    def double_auth_requise(self) -> bool:
        from app.security import double_auth_exigee

        return double_auth_exigee(self)

    # Account closing (18.7h, app/fermeture.py): requested by the doctor; access cut at once, nothing erased before
    # `COMPTE_GRACE_JOURS` (and not at all until the lawyer has answered).
    fermeture_demandee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    totp_last_step: Mapped[int | None]  # last accepted code: a code cannot be used twice
    totp_recovery_codes: Mapped[list | None] = mapped_column(EncryptedJSON)
    # Session version carried by each token: incrementing it revokes every session (security.revoquer_sessions).
    session_version: Mapped[int] = mapped_column(default=0, server_default="0")
    # Forgotten password: only the SHA-256 fingerprint of the token is stored (the token exists only in the e-mail).
    reset_token_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    reset_token_expires: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def a_photo(self) -> bool:
        return self.photo is not None

    @property
    def a_signature(self) -> bool:
        return self.signature is not None


class Patient(Base):
    """Each patient belongs to ONE doctor (multi-tenant isolation)."""

    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    nom: Mapped[str] = mapped_column(String(100), index=True)
    prenom: Mapped[str] = mapped_column(String(100))
    date_naissance: Mapped[date | None] = mapped_column(Date)
    telephone: Mapped[str | None] = mapped_column(EncryptedText)
    adresse: Mapped[str | None] = mapped_column(EncryptedText)
    sexe: Mapped[str | None] = mapped_column(String(1))  # "F" | "M" (civil status)
    # Permanent medical record (step 7.2): everything is encrypted; the consultation keeps only that day.
    # Israel (step 12.9): identity card (ת״ז, 9 digits, check digit verified) and health fund (קופת חולים: "clalit",
    # "maccabi", "meuhedet", "leumit"), encrypted.
    numero_identite: Mapped[str | None] = mapped_column(EncryptedText)
    caisse_maladie: Mapped[str | None] = mapped_column(EncryptedText)
    allergies: Mapped[str | None] = mapped_column(EncryptedText)
    antecedents: Mapped[str | None] = mapped_column(EncryptedText)
    traitements_fond: Mapped[str | None] = mapped_column(EncryptedText)
    poids_kg: Mapped[float | None] = mapped_column(EncryptedJSON)
    taille_cm: Mapped[float | None] = mapped_column(EncryptedJSON)
    groupe_sanguin: Mapped[str | None] = mapped_column(EncryptedText)
    medecin_traitant: Mapped[str | None] = mapped_column(EncryptedText)
    # Messages to the patient (step 11.11): consent collected from them and ticked by the doctor (never by Jarvis), dated;
    # language of their messages (empty = the doctor's).
    sms_accepte: Mapped[bool] = mapped_column(default=False, server_default=false())
    sms_accepte_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    langue_messages: Mapped[str | None] = mapped_column(String(5))
    # E-mail address (step 16.5b), encrypted; its HMAC fingerprint (app/crypto.py) finds the patient who writes to the
    # practice without decrypting anything: computed here at every write, never by hand. Not unique: a family can share an
    # address. The patient's consent to e-mails: as for text messages (ticked by the doctor, dated).
    email: Mapped[str | None] = mapped_column(EncryptedText)
    email_empreinte: Mapped[str | None] = mapped_column(String(64), index=True)
    email_accepte: Mapped[bool] = mapped_column(default=False, server_default=false())
    email_accepte_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Photo (17.3e): a 256 px JPEG re-encoded by app/photos.py, then encrypted; loaded only when asked for (patient list,
    # search: never read), `a_photo` is computed in SQL without reading it.
    photo: Mapped[bytes | None] = mapped_column(EncryptedBytes, deferred=True)
    a_photo: Mapped[bool] = column_property(photo.isnot(None))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Medical record retention: a patient with validated consultations is archived, never erased.
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    consultations: Mapped[list["Consultation"]] = relationship(
        back_populates="patient", cascade="all, delete-orphan", order_by="Consultation.id.desc()"
    )
    rendez_vous: Mapped[list["RendezVous"]] = relationship(back_populates="patient", cascade="all, delete-orphan")
    taches: Mapped[list["Tache"]] = relationship(back_populates="patient", cascade="all, delete-orphan")
    fichiers: Mapped[list["Fichier"]] = relationship(back_populates="patient", cascade="all, delete-orphan",
                                                     order_by="Fichier.id.desc()")
    messages: Mapped[list["Message"]] = relationship(back_populates="patient", cascade="all, delete-orphan",
                                                     order_by="Message.id.desc()")
    # E-mails received from them (16.5c): erased with them (right to erasure), kept if they are archived.
    courriels: Mapped[list["Courriel"]] = relationship(back_populates="patient", cascade="all, delete-orphan")
    # Links to their PDFs (16.5e3): erased with them (SQLite does not apply ON DELETE without a PRAGMA).
    liens_documents: Mapped[list["LienDocument"]] = relationship(back_populates="patient", cascade="all, delete-orphan")
    # Patient space (17.9): their access, their requests to the doctor and their exchanges with Jarvis, erased with them.
    acces: Mapped["AccesPatient | None"] = relationship(back_populates="patient", cascade="all, delete-orphan",
                                                        uselist=False)
    demandes_patient: Mapped[list["DemandePatient"]] = relationship(cascade="all, delete-orphan")
    echanges_patient: Mapped[list["EchangePatient"]] = relationship(cascade="all, delete-orphan")


class Consultation(Base):
    __tablename__ = "consultations"

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    source: Mapped[str] = mapped_column(String(10))  # "audio" | "texte"
    # "processing" (AI running, audio) | "draft" | "validated" | "error". 10 characters max.
    status: Mapped[str] = mapped_column(String(10), default="draft")
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Health data: all encrypted at rest
    transcription: Mapped[str | None] = mapped_column(EncryptedText)
    compte_rendu: Mapped[dict] = mapped_column(EncryptedJSON)
    ordonnance: Mapped[dict] = mapped_column(EncryptedJSON)
    warnings: Mapped[list | None] = mapped_column(EncryptedJSON)
    # Dated additions after validation: [{"date": ISO 8601, "texte": ...}]. The validated report is never rewritten.
    complements: Mapped[list | None] = mapped_column(EncryptedJSON)
    # Corrections after validation (step 12.5): the replaced versions, never erased
    # [{"remplacee_le": ISO 8601, "raison": text or None, "compte_rendu", "ordonnance", "transcription"}].
    versions: Mapped[list | None] = mapped_column(EncryptedJSON)
    modifiee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    model: Mapped[str] = mapped_column(String(60), default="")
    # PostgreSQL refuses a value longer than the column (SQLite does not): llm.PROMPT_VERSION <= 10 characters.
    prompt_version: Mapped[str] = mapped_column(String(10), default="")
    # Language spoken during the consultation (ISO 639-1 code given by the AI, step 11.9); the report itself is written in
    # the doctor's language. Empty for earlier consultations.
    langue_source: Mapped[str | None] = mapped_column(String(8))
    # A validated consultation is part of the medical record: "deleting" archives it (hidden, restorable).
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    patient: Mapped[Patient] = relationship(back_populates="consultations")
    # No cascade: deleting a draft detaches its files (consultation_id = None) without erasing them.
    fichiers: Mapped[list["Fichier"]] = relationship(back_populates="consultation")
    # Live listening (step 13.1b): the audio not yet transcribed; erased with the consultation.
    flux: Mapped["FluxAudio | None"] = relationship(back_populates="consultation", cascade="all, delete-orphan")

    @property
    def consentement_id(self) -> int | None:
        """Consent PDF of this consultation (step 11.4); None for earlier consultations."""
        return next((f.id for f in self.fichiers if f.categorie == "consentement"), None)

    @property
    def direct(self) -> dict | None:
        """Live listening not written up yet (step 13.1c): enough to resume at the right place after a cut."""
        f = self.flux
        if f is None:
            return None
        return {"ouvert": not f.termine, "segment": f.prochain_segment, "secondes": f.duree_ms // 1000,
                "notes": f.notes or []}


class FluxAudio(Base):
    """Consultation listened to live (step 13.1b, app/flux.py): what is not transcribed yet. All the audio is encrypted
    and erased as soon as it is transcribed; the row disappears when the draft is ready."""

    __tablename__ = "flux_audio"

    id: Mapped[int] = mapped_column(primary_key=True)
    consultation_id: Mapped[int] = mapped_column(ForeignKey("consultations.id", ondelete="CASCADE"), unique=True)
    # Current recorder (a new one at each resume, 13.1c) and the next chunk expected from it.
    segment: Mapped[int] = mapped_column(default=0)
    suivant: Mapped[int] = mapped_column(default=0)
    en_tete: Mapped[bytes | None] = mapped_column(EncryptedBytes)  # WebM or MP4 header of the current recorder
    octets: Mapped[bytes | None] = mapped_column(EncryptedBytes)  # WebM of the last Cluster, not yet complete
    audio: Mapped[bytes | None] = mapped_column(EncryptedBytes)  # decoded (16 kHz, 16 bits) after the last silence
    octets_recus: Mapped[int] = mapped_column(default=0)
    duree_ms: Mapped[int] = mapped_column(default=0)  # audio received, duration stated by the browser (13.1c: limit of 1 h)
    termine: Mapped[bool] = mapped_column(default=False)  # "Finish" clicked: nothing waits for the next chunk any more
    alertes: Mapped[list | None] = mapped_column(EncryptedJSON)  # translation keys (missing passage...)
    mis_a_jour: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)  # last chunk received
    # Live notes (13.1d, app/notes.py): checked points, ends of the transcript already read at each call (blocks that no
    # longer change: prompt cache), time of the last call.
    notes: Mapped[list | None] = mapped_column(EncryptedJSON)
    notes_coupes: Mapped[list | None] = mapped_column(EncryptedJSON)
    notes_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Languages (13.1f1e1, app/flux.py): those heard with certainty in this consultation and that of the last passage.
    langues: Mapped[dict | None] = mapped_column(EncryptedJSON)

    consultation: Mapped[Consultation] = relationship(back_populates="flux")
    paquets: Mapped[list["PaquetAudio"]] = relationship(back_populates="flux", cascade="all, delete-orphan")

    @property
    def prochain_segment(self) -> int:
        """Number of the recorder that will resume after a cut: after all those from which a chunk arrived (the content of
        the chunks, deferred, is not read)."""
        return max([self.segment, *(p.segment for p in self.paquets)]) + 1


class PaquetAudio(Base):
    """Chunk received from the browser (~30 s of WebM), encrypted, erased as soon as it is transcribed."""

    __tablename__ = "paquets_audio"
    __table_args__ = (UniqueConstraint("flux_id", "segment", "numero"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    flux_id: Mapped[int] = mapped_column(ForeignKey("flux_audio.id", ondelete="CASCADE"), index=True)
    segment: Mapped[int]
    numero: Mapped[int]
    contenu: Mapped[bytes] = mapped_column(EncryptedBytes, deferred=True)

    flux: Mapped[FluxAudio] = relationship(back_populates="paquets")


class RendezVous(Base):
    """Appointment entered by the doctor: with a patient of the practice, or a person without a record (free name)."""

    __tablename__ = "rendez_vous"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    patient_id: Mapped[int | None] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    nom_libre: Mapped[str | None] = mapped_column(EncryptedText)  # « M. Leroy (nouveau patient) »
    # Always in UTC (SQLite does not keep the time zone); shown in the doctor's time zone by routers/agenda.py.
    debut: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    duree_minutes: Mapped[int] = mapped_column(default=20)
    motif: Mapped[str | None] = mapped_column(EncryptedText)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Time for which the text message reminder went out (step 11.12): different from `debut` = appointment moved since.
    rappel_pour: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Booked by the patient on the public page (16.7c): "en_ligne"; their contact details, encrypted; SHA-256 fingerprint of
    # the token of their cancellation link (never the token).
    source: Mapped[str | None] = mapped_column(String(10))
    contact_telephone: Mapped[str | None] = mapped_column(EncryptedText)
    contact_email: Mapped[str | None] = mapped_column(EncryptedText)
    annulation_empreinte: Mapped[str | None] = mapped_column(String(64), unique=True)
    # Online appointment seen by the doctor (19.5): empty = it lights up the calendar badge while it is upcoming.
    vu_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    patient: Mapped[Patient | None] = relationship(back_populates="rendez_vous")


class Tache(Base):
    """The doctor's reminder or dated task (step 10.9), linked to a patient or not."""

    __tablename__ = "taches"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    patient_id: Mapped[int | None] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    texte: Mapped[str] = mapped_column(EncryptedText)  # "Call back about the results": may be medical
    echeance: Mapped[date] = mapped_column(Date, index=True)  # day in the doctor's time zone
    faite_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # UTC; None = to do
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    patient: Mapped[Patient | None] = relationship(back_populates="taches")


class ExportCabinet(Base):
    """Practice export as a ZIP (step 19.7): built by the worker, encrypted on disk (`EXPORT_DIR`), downloadable for
    `EXPORT_HEURES` hours, then erased. No health data in this table."""

    __tablename__ = "exports_cabinet"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    statut: Mapped[str] = mapped_column(String(10), default="en_cours")  # en_cours | pret | erreur | expire
    fait: Mapped[int] = mapped_column(default=0)  # patient folders already in the ZIP
    total: Mapped[int] = mapped_column(default=0)
    fichier: Mapped[str | None] = mapped_column(String(100))  # name in EXPORT_DIR, drawn at random by the server
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    fini_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AbonnementPush(Base):
    """The doctor's device subscribed to notifications (step 18.7g, app/push.py): address given by the notification
    service (Apple, Google...) and the device's keys. No health data; the address and the `auth` secret are encrypted
    anyway (whoever has them can write to the device). `empreinte`: one device = one row."""

    __tablename__ = "abonnements_push"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    endpoint: Mapped[str] = mapped_column(EncryptedText)
    empreinte: Mapped[str] = mapped_column(String(64), unique=True)
    p256dh: Mapped[str] = mapped_column(String(100))
    auth: Mapped[str] = mapped_column(EncryptedText)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


@event.listens_for(Patient, "before_insert")
@event.listens_for(Patient, "before_update")
def _empreinte_email(mapper, connection, patient: Patient) -> None:
    """Every write of a patient (form, imports, demo) recomputes the fingerprint of their address."""
    patient.email_empreinte = empreinte_email(patient.doctor_id, patient.email)


class Fichier(Base):
    """File of the patient record (step 11.3): consent PDFs (11.4), received medical documents (11.10).
    Content and name encrypted; checked and saved only by app/fichiers.py; erased with the patient."""

    __tablename__ = "fichiers"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    # Consultation concerned (consent PDF, 11.4). Draft deleted → None: the consent stays in the record.
    consultation_id: Mapped[int | None] = mapped_column(ForeignKey("consultations.id", ondelete="SET NULL"),
                                                        index=True)
    categorie: Mapped[str] = mapped_column(String(20))  # « consentement » | « document »
    nom: Mapped[str] = mapped_column(EncryptedText)  # "bilan_sanguin_dupont.pdf": may be medical
    type_mime: Mapped[str] = mapped_column(String(60))
    taille: Mapped[int]  # octets du fichier d'origine
    # Deferred: listing a record's files neither loads nor decrypts MBs of PDF.
    contenu: Mapped[bytes] = mapped_column(EncryptedBytes, deferred=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Received medical document (step 11.10, app/documents.py); everything is empty for a consent PDF.
    statut: Mapped[str | None] = mapped_column(String(10))  # « a_relire » | « valide » (alors non modifiable)
    valide_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    analyse: Mapped[dict | None] = mapped_column(EncryptedJSON)  # schemas.AnalyseDocument : valeurs, conclusion...
    alertes: Mapped[list | None] = mapped_column(EncryptedJSON)  # checks of the upload (may quote a name)
    model: Mapped[str | None] = mapped_column(String(60))  # model that read the document; empty if not read
    prompt_version: Mapped[str | None] = mapped_column(String(10))

    patient: Mapped[Patient] = relationship(back_populates="fichiers")
    consultation: Mapped["Consultation | None"] = relationship(back_populates="fichiers")


class Message(Base):
    """Text message sent (or simulated) to a patient (step 11.11), created only by app/sms.py. Text and number encrypted;
    erased with the patient."""

    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(20))  # « rappel_rdv » (11.12) | « resultats » (11.13)
    destinataire: Mapped[str] = mapped_column(EncryptedText)  # number at the time of sending (+33612345678)
    texte: Mapped[str] = mapped_column(EncryptedText)
    segments: Mapped[int]  # billed text messages
    statut: Mapped[str] = mapped_column(String(10))  # « simule » (rien n'est parti) | « envoye » | « echec »
    reference: Mapped[str | None] = mapped_column(String(100))  # identifiant chez le fournisseur
    # Received document whose message announces the results (step 11.13); document erased → None, the message stays.
    document_id: Mapped[int | None] = mapped_column(ForeignKey("fichiers.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    patient: Mapped[Patient] = relationship(back_populates="messages")


class AdresseMessagerie(Base):
    """A doctor's MedScribe address (step 16.5c): `alias@MESSAGERIE_DOMAINE`. An address that was left stays theirs
    (inactive, they can take it back) and is NEVER given to another doctor: they would receive the first one's
    patients' e-mails. Only one active address per doctor."""

    __tablename__ = "adresses_messagerie"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int | None] = mapped_column(ForeignKey("doctors.id", ondelete="SET NULL"), index=True)
    alias: Mapped[str] = mapped_column(String(40), unique=True)  # "dr.cohen" (not health data)
    active: Mapped[bool] = mapped_column(default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Courriel(Base):
    """E-mail received in the doctor's MedScribe mailbox (step 16.5c), created only by app/courriels.py after its checks.
    Everything that comes from the sender is encrypted; never HTML (text only). `patient_id`: attached only if the
    sender is verified AND their address is that of ONE of the doctor's patients."""

    __tablename__ = "courriels"
    __table_args__ = (UniqueConstraint("doctor_id", "empreinte_message", name="uq_courriels_doctor_message"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    patient_id: Mapped[int | None] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    sens: Mapped[str] = mapped_column(String(10), default="recu", server_default="recu")  # « recu » | « envoye »
    # SHA-256 of the message id: the same notification sent again by the provider is kept only once.
    empreinte_message: Mapped[str] = mapped_column(String(64))
    expediteur: Mapped[str] = mapped_column(EncryptedText)  # adresse « De : », en minuscules
    # HMAC fingerprint of the sender (like that of patients, app/crypto.py): limits per sender without decrypting.
    expediteur_empreinte: Mapped[str | None] = mapped_column(String(64), index=True)
    expediteur_nom: Mapped[str | None] = mapped_column(EncryptedText)
    repondre_a: Mapped[str | None] = mapped_column(EncryptedText)
    expediteur_verifie: Mapped[bool] = mapped_column(default=False)  # DMARC (or DKIM without a DMARC policy) passed
    indesirable: Mapped[bool] = mapped_column(default=False, server_default=false())  # pourriel, DMARC « quarantine »
    sujet: Mapped[str] = mapped_column(EncryptedText)
    texte: Mapped[str] = mapped_column(EncryptedText)
    alertes: Mapped[list] = mapped_column(EncryptedJSON)  # [{"code": ...}, {"code": "piece_refusee", "nom": ...}]
    recu_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    lu_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    # The doctor's reply (16.5d, `courriels.repondre`): `expediteur` = THEIR MedScribe address, `destinataire` = the address
    # of the verified sender, `envoi` = "simule" (nothing went out; real sending comes in 16.5e). Empty for a received one.
    destinataire: Mapped[str | None] = mapped_column(EncryptedText)
    envoi: Mapped[str | None] = mapped_column(String(10))
    # Sending (16.5e1, `courriels.envoyer`): "reponse" | "confirmation_rdv" | "rappel_rdv" | "document"; id at the provider;
    # HMAC fingerprint of the recipient (limit per recipient without decrypting).
    genre: Mapped[str | None] = mapped_column(String(20))
    reference: Mapped[str | None] = mapped_column(String(200))
    destinataire_empreinte: Mapped[str | None] = mapped_column(String(64), index=True)
    reponse_a_id: Mapped[int | None] = mapped_column(ForeignKey("courriels.id", ondelete="SET NULL"), index=True)

    patient: Mapped[Patient | None] = relationship(back_populates="courriels")
    pieces: Mapped[list["PieceJointeCourriel"]] = relationship(back_populates="courriel", cascade="all, delete-orphan",
                                                              order_by="PieceJointeCourriel.id")


@event.listens_for(Courriel, "before_insert")
@event.listens_for(Courriel, "before_update")
def _empreinte_expediteur(mapper, connection, courriel: Courriel) -> None:
    courriel.expediteur_empreinte = empreinte_email(courriel.doctor_id, courriel.expediteur)
    courriel.destinataire_empreinte = empreinte_email(courriel.doctor_id, courriel.destinataire)


class PieceJointeCourriel(Base):
    """Attachment kept from a received e-mail (16.5c): a whole PDF, or a JPEG / PNG image re-saved without metadata.
    Content and name encrypted. It enters the record only through the "received documents" (the doctor's review, 16.5d)."""

    __tablename__ = "pieces_jointes_courriel"

    id: Mapped[int] = mapped_column(primary_key=True)
    courriel_id: Mapped[int] = mapped_column(ForeignKey("courriels.id", ondelete="CASCADE"), index=True)
    nom: Mapped[str] = mapped_column(EncryptedText)
    type_mime: Mapped[str] = mapped_column(String(60))  # established from the content, never from the sender
    taille: Mapped[int]
    contenu: Mapped[bytes] = mapped_column(EncryptedBytes, deferred=True)
    # The patient's "Received documents" where this PDF was filed (16.5d); document erased before validation → free again.
    fichier_id: Mapped[int | None] = mapped_column(ForeignKey("fichiers.id", ondelete="SET NULL"))

    courriel: Mapped[Courriel] = relationship(back_populates="pieces")


class LienDocument(Base):
    """Secure link to the PDF of a validated consultation, sent to the patient by e-mail (step 16.5e3, app/liens.py).
    Only the SHA-256 fingerprint of the token is kept: a copy of the database cannot open the links. The PDF is rebuilt at
    each opening (never stored); the patient types their Israeli ID, `essais_rates` wrong ones at most, then blocked."""

    __tablename__ = "liens_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    consultation_id: Mapped[int] = mapped_column(ForeignKey("consultations.id", ondelete="CASCADE"), index=True)
    genre: Mapped[str] = mapped_column(String(12))  # « cr » | « ordonnance » (comme /consultations/{id}/pdf)
    jeton_empreinte: Mapped[str] = mapped_column(String(64), unique=True)
    courriel_id: Mapped[int | None] = mapped_column(ForeignKey("courriels.id", ondelete="SET NULL"))
    expire_le: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoque_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    bloque_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    essais_rates: Mapped[int] = mapped_column(default=0, server_default="0")
    ouvertures: Mapped[int] = mapped_column(default=0, server_default="0")
    derniere_ouverture: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    patient: Mapped[Patient] = relationship(back_populates="liens_documents")
    consultation: Mapped["Consultation"] = relationship()
    courriel: Mapped[Courriel | None] = relationship()


class PageRendezVous(Base):
    """A doctor's public booking page (step 16.7, app/prise_rdv.py), one per doctor, off by default. `lien`: random (never
    the doctor's name), replaceable; it is shown to the doctor to be shared, it is not a secret that opens data.
    `horaires`: {"lundi": [["08:00", "13:00"], ...], ...}, practice time. Nothing medical."""

    __tablename__ = "pages_rendez_vous"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), unique=True)
    active: Mapped[bool] = mapped_column(default=False, server_default=false())
    lien: Mapped[str] = mapped_column(String(32), unique=True)
    horaires: Mapped[dict] = mapped_column(JSON)
    duree_minutes: Mapped[int] = mapped_column(default=20, server_default="20")
    horizon_jours: Mapped[int] = mapped_column(default=21, server_default="21")
    delai_heures: Mapped[int] = mapped_column(default=2, server_default="2")
    message: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DemandeRendezVous(Base):
    """Request made on the public page (16.7c, app/prise_rdv.py): the slot is HELD until `expire_le` while the patient
    types the code received. Contact details encrypted; HMAC fingerprint of the phone (limits without decrypting, like
    e-mails: key rotation included); only the fingerprint of the request's token and that of the code."""

    __tablename__ = "demandes_rdv"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    jeton_empreinte: Mapped[str] = mapped_column(String(64), unique=True)
    code_empreinte: Mapped[str] = mapped_column(String(64))
    debut: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    duree_minutes: Mapped[int]
    prenom: Mapped[str] = mapped_column(EncryptedText)
    nom: Mapped[str] = mapped_column(EncryptedText)
    telephone: Mapped[str] = mapped_column(EncryptedText)
    telephone_empreinte: Mapped[str] = mapped_column(String(64), index=True)
    email: Mapped[str | None] = mapped_column(EncryptedText)
    canal: Mapped[str] = mapped_column(String(6))  # "sms" | "email": the way the code and the confirmation went out
    langue: Mapped[str] = mapped_column(String(5))
    essais: Mapped[int] = mapped_column(default=0, server_default="0")
    expire_le: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confirmee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rdv_id: Mapped[int | None] = mapped_column(ForeignKey("rendez_vous.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class AccesPatient(Base):
    """Access of ONE patient to their space (step 17.9, app/espace_patient.py), opened by their doctor. `lien`: the
    `/patient/<lien>` address, random, one per patient, replaceable: it is not a secret that opens data (the Israeli ID
    and a code received on the record's phone or e-mail are still needed). The code is kept only as an HMAC fingerprint,
    10 minutes, `code_essais` wrong ones at most. `session_version`: incrementing it cuts all of the patient's sessions.
    Status: never invited (no row) | invited (never logged in) | active | blocked (too many failures) | revoked."""

    __tablename__ = "acces_patient"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), unique=True)
    lien: Mapped[str] = mapped_column(String(32), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    invite_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    invite_canal: Mapped[str | None] = mapped_column(String(6))  # « sms » | « email »
    revoque_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    bloque_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    session_version: Mapped[int] = mapped_column(default=0, server_default="0")
    derniere_connexion: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    connexions: Mapped[int] = mapped_column(default=0, server_default="0")
    code_empreinte: Mapped[str | None] = mapped_column(String(64))
    code_canal: Mapped[str | None] = mapped_column(String(6))
    code_expire_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    code_essais: Mapped[int] = mapped_column(default=0, server_default="0")
    echecs: Mapped[int] = mapped_column(default=0, server_default="0")  # since the last successful login
    codes_debut: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # window of the code limit
    codes_nb: Mapped[int] = mapped_column(default=0, server_default="0")

    patient: Mapped[Patient] = relationship(back_populates="acces")


class DemandePatient(Base):
    """Request made by the patient from their space (17.9b): "change" a piece of information, ask a question. They change
    nothing themselves: the doctor reads, acts, then marks it "handled". Text encrypted; erased with the patient."""

    __tablename__ = "demandes_patient"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    genre: Mapped[str] = mapped_column(String(12))  # « modification » | « question » | « autre »
    section: Mapped[str | None] = mapped_column(String(20))  # the place in the space concerned (closed list)
    texte: Mapped[str] = mapped_column(EncryptedText)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    lu_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    traitee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EchangePatient(Base):
    """A patient's question to their Jarvis and the answer (17.9c). Kept encrypted AND visible to the doctor: they can see
    what the AI explained to their patient. Erased with the patient."""

    __tablename__ = "echanges_patient"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    question: Mapped[str] = mapped_column(EncryptedText)
    reponse: Mapped[str] = mapped_column(EncryptedText)
    langue: Mapped[str] = mapped_column(String(5))
    model: Mapped[str] = mapped_column(String(60), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class AuditLog(Base):
    """Who did what, when. NEVER contains medical content."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int | None] = mapped_column(index=True)
    action: Mapped[str] = mapped_column(String(40))
    entity: Mapped[str] = mapped_column(String(30))
    entity_id: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Step 14.4a: seal fingerprint (HMAC chain, see app/audit.py); empty as long as the line is not sealed.
    empreinte: Mapped[str | None] = mapped_column(String(64))