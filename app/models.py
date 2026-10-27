"""Tables de la base (SQLAlchemy 2). Toute donnée de santé est dans une colonne chiffrée (`app.crypto`) ;
chaque ligne appartient à un médecin (`doctor_id`, directement ou par le patient) : c'est la base de l'isolation."""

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
    # Coordonnées professionnelles (publiques, imprimées sur les PDF et les documents de Jarvis) : non chiffrées.
    # Nulles pour les comptes créés avant l'étape 7.4 : l'interface leur demande de compléter le profil.
    adresse_cabinet: Mapped[str | None] = mapped_column(String(300))
    code_postal: Mapped[str | None] = mapped_column(String(7))  # 7 chiffres (anciens comptes de France : 5)
    ville: Mapped[str | None] = mapped_column(String(100))
    telephone: Mapped[str | None] = mapped_column(String(30))
    # Numéro de licence du ministère de la Santé (מ.ר., étape 12.9) : seul identifiant du médecin (13.5b).
    numero_licence: Mapped[str | None] = mapped_column(String(10))
    # Photo de profil : JPEG 256 px ré-encodé par app/photos.py (jamais le fichier envoyé tel quel).
    photo: Mapped[bytes | None] = mapped_column(LargeBinary)
    # Signature (étape 12.7) : PNG transparent nettoyé par app/signatures.py, chiffré, apposé sur ses PDF. Différée :
    # pas lue (ni déchiffrée) à chaque requête, seulement pour un PDF ou « Mon compte ».
    signature: Mapped[bytes | None] = mapped_column(EncryptedBytes, deferred=True)
    # Clé de l'audio gardé sur le poste (étape 14.3b2) : 32 octets tirés au hasard à la première demande, jamais
    # remplacés (l'audio déjà chiffré deviendrait illisible), donnés seulement au médecin connecté (AES-GCM dans le
    # navigateur). Différée : lue seulement par GET /api/auth/cle-audio.
    cle_audio: Mapped[bytes | None] = mapped_column(EncryptedBytes, deferred=True)
    prompt_personnalise: Mapped[str | None] = mapped_column(EncryptedText)
    # Réglages (étape 11.6) : « auto » (comme l'appareil) | « clair » | « sombre ».
    theme: Mapped[str] = mapped_column(String(10), default="auto", server_default="auto")
    # Langue de l'application (étape 11.7) : un code de app/langues.py (« fr », « he »...).
    langue: Mapped[str] = mapped_column(String(5), default="fr", server_default="fr")
    # Rappels SMS 24 h avant les rendez-vous (étape 11.12) : activés par défaut (choix du propriétaire), à l'heure du
    # cabinet (nom IANA : l'agenda, lui, suit l'appareil du médecin).
    rappels_actifs: Mapped[bool] = mapped_column(default=True, server_default=true())
    # Heure d'Israël (13.5b ; les anciens comptes de France y sont passés par la migration de 13.5d).
    fuseau: Mapped[str] = mapped_column(String(64), default="Asia/Jerusalem", server_default="Asia/Jerusalem")
    # Couleur du site (étape 12.12c) : teinte de 0 à 359° choisie dans la barre arc-en-ciel des Réglages ; vide =
    # couleur d'origine (indigo). Toutes les couleurs en découlent (app/couleurs.py).
    couleur: Mapped[int | None] = mapped_column(SmallInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Protection contre la force brute (par compte, en plus du limiteur par IP) : voir routers/auth.py.
    failed_logins: Mapped[int] = mapped_column(default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Double authentification (voir app/totp.py). Secret chiffré ; codes de secours stockés en empreintes SHA-256.
    totp_enabled: Mapped[bool] = mapped_column(default=False, server_default=false())
    totp_secret: Mapped[str | None] = mapped_column(EncryptedText)
    @property
    def double_auth_requise(self) -> bool:
        from app.security import double_auth_exigee

        return double_auth_exigee(self)

    # Fermeture du compte (18.7h, app/fermeture.py) : demandée par le médecin ; accès coupé tout de suite, rien n'est effacé
    # avant `COMPTE_GRACE_JOURS` (et pas du tout tant que l'avocat n'a pas répondu).
    fermeture_demandee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    totp_last_step: Mapped[int | None]  # dernier code accepté : un code ne peut pas servir deux fois
    totp_recovery_codes: Mapped[list | None] = mapped_column(EncryptedJSON)
    # Version de session portée par chaque jeton : l'incrémenter révoque toutes les sessions (security.revoquer_sessions).
    session_version: Mapped[int] = mapped_column(default=0, server_default="0")
    # Mot de passe oublié : seule l'empreinte SHA-256 du jeton est stockée (le jeton n'existe que dans l'e-mail).
    reset_token_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    reset_token_expires: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def a_photo(self) -> bool:
        return self.photo is not None

    @property
    def a_signature(self) -> bool:
        return self.signature is not None


class Patient(Base):
    """Chaque patient appartient à UN médecin (isolation multi-tenant)."""

    __tablename__ = "patients"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    nom: Mapped[str] = mapped_column(String(100), index=True)
    prenom: Mapped[str] = mapped_column(String(100))
    date_naissance: Mapped[date | None] = mapped_column(Date)
    telephone: Mapped[str | None] = mapped_column(EncryptedText)
    adresse: Mapped[str | None] = mapped_column(EncryptedText)
    sexe: Mapped[str | None] = mapped_column(String(1))  # « F » | « M » (état civil)
    # Dossier médical permanent (étape 7.2) : tout est chiffré ; la consultation ne garde que le jour même.
    # Israël (étape 12.9) : carte d'identité (ת״ז, 9 chiffres, chiffre de contrôle vérifié) et caisse maladie
    # (קופת חולים : « clalit », « maccabi », « meuhedet », « leumit »), chiffrées.
    numero_identite: Mapped[str | None] = mapped_column(EncryptedText)
    caisse_maladie: Mapped[str | None] = mapped_column(EncryptedText)
    allergies: Mapped[str | None] = mapped_column(EncryptedText)
    antecedents: Mapped[str | None] = mapped_column(EncryptedText)
    traitements_fond: Mapped[str | None] = mapped_column(EncryptedText)
    poids_kg: Mapped[float | None] = mapped_column(EncryptedJSON)
    taille_cm: Mapped[float | None] = mapped_column(EncryptedJSON)
    groupe_sanguin: Mapped[str | None] = mapped_column(EncryptedText)
    medecin_traitant: Mapped[str | None] = mapped_column(EncryptedText)
    # Messages au patient (étape 11.11) : accord recueilli auprès de lui et coché par le médecin (jamais par Jarvis),
    # daté ; langue de ses messages (vide = celle du médecin).
    sms_accepte: Mapped[bool] = mapped_column(default=False, server_default=false())
    sms_accepte_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    langue_messages: Mapped[str | None] = mapped_column(String(5))
    # Adresse e-mail (étape 16.5b), chiffrée ; son empreinte HMAC (app/crypto.py) retrouve le patient qui écrit au
    # cabinet sans rien déchiffrer : calculée ici à chaque écriture, jamais à la main. Pas unique : une famille peut
    # partager une adresse. Accord du patient pour les e-mails : comme pour les SMS (coché par le médecin, daté).
    email: Mapped[str | None] = mapped_column(EncryptedText)
    email_empreinte: Mapped[str | None] = mapped_column(String(64), index=True)
    email_accepte: Mapped[bool] = mapped_column(default=False, server_default=false())
    email_accepte_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Photo (17.3e) : JPEG 256 px ré-encodé par app/photos.py puis chiffré ; chargée seulement quand on la demande
    # (liste des patients, recherche : jamais lue), `a_photo` se calcule en SQL sans la lire.
    photo: Mapped[bytes | None] = mapped_column(EncryptedBytes, deferred=True)
    a_photo: Mapped[bool] = column_property(photo.isnot(None))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Conservation du dossier médical : un patient avec des consultations validées est archivé, jamais effacé.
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
    # E-mails reçus de lui (16.5c) : effacés avec lui (droit à l'effacement), gardés s'il est archivé.
    courriels: Mapped[list["Courriel"]] = relationship(back_populates="patient", cascade="all, delete-orphan")
    # Liens vers ses PDF (16.5e3) : effacés avec lui (SQLite n'applique pas les ON DELETE sans PRAGMA).
    liens_documents: Mapped[list["LienDocument"]] = relationship(back_populates="patient", cascade="all, delete-orphan")
    # Espace patient (17.9) : son accès, ses demandes au médecin et ses échanges avec Jarvis, effacés avec lui.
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
    # "processing" (IA en cours, audio) | "draft" | "validated" | "error". Max 10 caractères.
    status: Mapped[str] = mapped_column(String(10), default="draft")
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Données de santé : toutes chiffrées au repos
    transcription: Mapped[str | None] = mapped_column(EncryptedText)
    compte_rendu: Mapped[dict] = mapped_column(EncryptedJSON)
    ordonnance: Mapped[dict] = mapped_column(EncryptedJSON)
    warnings: Mapped[list | None] = mapped_column(EncryptedJSON)
    # Ajouts datés après validation : [{"date": ISO 8601, "texte": ...}]. Le compte-rendu validé n'est jamais réécrit.
    complements: Mapped[list | None] = mapped_column(EncryptedJSON)
    # Corrections après validation (étape 12.5) : les versions remplacées, jamais effacées
    # [{"remplacee_le": ISO 8601, "raison": texte ou None, "compte_rendu", "ordonnance", "transcription"}].
    versions: Mapped[list | None] = mapped_column(EncryptedJSON)
    modifiee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    model: Mapped[str] = mapped_column(String(60), default="")
    # PostgreSQL refuse une valeur plus longue que la colonne (SQLite non) : llm.PROMPT_VERSION <= 10 car.
    prompt_version: Mapped[str] = mapped_column(String(10), default="")
    # Langue parlée pendant la consultation (code ISO 639-1 donné par l'IA, étape 11.9) ; le compte-rendu, lui, est
    # rédigé dans la langue du médecin. Vide pour les consultations d'avant.
    langue_source: Mapped[str | None] = mapped_column(String(8))
    # Une consultation validée fait partie du dossier médical : « supprimer » l'archive (masquée, restaurable).
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    patient: Mapped[Patient] = relationship(back_populates="consultations")
    # Sans cascade : supprimer un brouillon détache ses fichiers (consultation_id = None) sans les effacer.
    fichiers: Mapped[list["Fichier"]] = relationship(back_populates="consultation")
    # Écoute en direct (étape 13.1b) : l'audio pas encore transcrit ; effacé avec la consultation.
    flux: Mapped["FluxAudio | None"] = relationship(back_populates="consultation", cascade="all, delete-orphan")

    @property
    def consentement_id(self) -> int | None:
        """PDF de consentement de cette consultation (étape 11.4) ; None pour les consultations d'avant."""
        return next((f.id for f in self.fichiers if f.categorie == "consentement"), None)

    @property
    def direct(self) -> dict | None:
        """Écoute en direct pas encore rédigée (étape 13.1c) : de quoi reprendre au bon endroit après une coupure."""
        f = self.flux
        if f is None:
            return None
        return {"ouvert": not f.termine, "segment": f.prochain_segment, "secondes": f.duree_ms // 1000,
                "notes": f.notes or []}


class FluxAudio(Base):
    """Consultation écoutée en direct (étape 13.1b, app/flux.py) : ce qui n'est pas encore transcrit. Tout l'audio est
    chiffré et effacé dès qu'il est transcrit ; la ligne disparaît quand le brouillon est prêt."""

    __tablename__ = "flux_audio"

    id: Mapped[int] = mapped_column(primary_key=True)
    consultation_id: Mapped[int] = mapped_column(ForeignKey("consultations.id", ondelete="CASCADE"), unique=True)
    # Enregistreur en cours (un nouveau à chaque reprise, 13.1c) et prochain paquet attendu de celui-ci.
    segment: Mapped[int] = mapped_column(default=0)
    suivant: Mapped[int] = mapped_column(default=0)
    en_tete: Mapped[bytes | None] = mapped_column(EncryptedBytes)  # en-tête WebM ou MP4 de l'enregistreur en cours
    octets: Mapped[bytes | None] = mapped_column(EncryptedBytes)  # WebM du dernier Cluster, pas encore complet
    audio: Mapped[bytes | None] = mapped_column(EncryptedBytes)  # décodé (16 kHz, 16 bits) après le dernier silence
    octets_recus: Mapped[int] = mapped_column(default=0)
    duree_ms: Mapped[int] = mapped_column(default=0)  # audio reçu, durée dite par le navigateur (13.1c : limite d'1 h)
    termine: Mapped[bool] = mapped_column(default=False)  # « Terminer » cliqué : plus rien n'attend le paquet suivant
    alertes: Mapped[list | None] = mapped_column(EncryptedJSON)  # clés de traduction (passage manquant...)
    mis_a_jour: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)  # dernier paquet reçu
    # Notes en direct (13.1d, app/notes.py) : points vérifiés, fins de la transcription déjà lue à chaque appel
    # (blocs qui ne changent plus : cache de prompt), heure du dernier appel.
    notes: Mapped[list | None] = mapped_column(EncryptedJSON)
    notes_coupes: Mapped[list | None] = mapped_column(EncryptedJSON)
    notes_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Langues (13.1f1e1, app/flux.py) : celles entendues sûrement dans cette consultation et celle du dernier passage.
    langues: Mapped[dict | None] = mapped_column(EncryptedJSON)

    consultation: Mapped[Consultation] = relationship(back_populates="flux")
    paquets: Mapped[list["PaquetAudio"]] = relationship(back_populates="flux", cascade="all, delete-orphan")

    @property
    def prochain_segment(self) -> int:
        """Numéro de l'enregistreur qui reprendra après une coupure : après tous ceux dont un paquet est arrivé (le
        contenu des paquets, différé, n'est pas lu)."""
        return max([self.segment, *(p.segment for p in self.paquets)]) + 1


class PaquetAudio(Base):
    """Paquet reçu du navigateur (~30 s de WebM), chiffré, effacé dès qu'il est transcrit."""

    __tablename__ = "paquets_audio"
    __table_args__ = (UniqueConstraint("flux_id", "segment", "numero"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    flux_id: Mapped[int] = mapped_column(ForeignKey("flux_audio.id", ondelete="CASCADE"), index=True)
    segment: Mapped[int]
    numero: Mapped[int]
    contenu: Mapped[bytes] = mapped_column(EncryptedBytes, deferred=True)

    flux: Mapped[FluxAudio] = relationship(back_populates="paquets")


class RendezVous(Base):
    """Rendez-vous saisi par le médecin : avec un patient du cabinet, ou une personne sans dossier (nom libre)."""

    __tablename__ = "rendez_vous"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    patient_id: Mapped[int | None] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    nom_libre: Mapped[str | None] = mapped_column(EncryptedText)  # « M. Leroy (nouveau patient) »
    # Toujours en UTC (SQLite ne garde pas le fuseau) ; affiché dans le fuseau du médecin par routers/agenda.py.
    debut: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    duree_minutes: Mapped[int] = mapped_column(default=20)
    motif: Mapped[str | None] = mapped_column(EncryptedText)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Horaire pour lequel le rappel SMS est parti (étape 11.12) : différent de `debut` = rendez-vous déplacé depuis.
    rappel_pour: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Pris par le patient sur la page publique (16.7c) : « en_ligne » ; ses coordonnées, chiffrées ; empreinte SHA-256 du
    # jeton de son lien d'annulation (jamais le jeton).
    source: Mapped[str | None] = mapped_column(String(10))
    contact_telephone: Mapped[str | None] = mapped_column(EncryptedText)
    contact_email: Mapped[str | None] = mapped_column(EncryptedText)
    annulation_empreinte: Mapped[str | None] = mapped_column(String(64), unique=True)
    # Rendez-vous en ligne vu par le médecin (19.5) : vide = il allume la pastille de l'agenda tant qu'il est à venir.
    vu_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    patient: Mapped[Patient | None] = relationship(back_populates="rendez_vous")


class Tache(Base):
    """Rappel ou tâche datée du médecin (étape 10.9), liée à un patient ou non."""

    __tablename__ = "taches"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    patient_id: Mapped[int | None] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    texte: Mapped[str] = mapped_column(EncryptedText)  # « Rappeler pour ses résultats » : peut être médical
    echeance: Mapped[date] = mapped_column(Date, index=True)  # jour du fuseau du médecin
    faite_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # UTC ; None = à faire
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    patient: Mapped[Patient | None] = relationship(back_populates="taches")


class ExportCabinet(Base):
    """Export du cabinet en ZIP (étape 19.7) : fabriqué par le worker, chiffré sur le disque (`EXPORT_DIR`),
    téléchargeable `EXPORT_HEURES` heures puis effacé. Aucune donnée de santé dans cette table."""

    __tablename__ = "exports_cabinet"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    statut: Mapped[str] = mapped_column(String(10), default="en_cours")  # en_cours | pret | erreur | expire
    fait: Mapped[int] = mapped_column(default=0)  # dossiers de patients déjà dans le ZIP
    total: Mapped[int] = mapped_column(default=0)
    fichier: Mapped[str | None] = mapped_column(String(100))  # nom dans EXPORT_DIR, tiré au hasard par le serveur
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    fini_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AbonnementPush(Base):
    """Appareil du médecin abonné aux notifications (étape 18.7g, app/push.py) : adresse donnée par le service de
    notification (Apple, Google...) et clés de l'appareil. Aucune donnée de santé ; l'adresse et le secret `auth` sont
    chiffrés quand même (qui les a peut écrire à l'appareil). `empreinte` : un appareil = une ligne."""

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
    """Toute écriture d'un patient (formulaire, imports, démo) recalcule l'empreinte de son adresse."""
    patient.email_empreinte = empreinte_email(patient.doctor_id, patient.email)


class Fichier(Base):
    """Fichier du dossier patient (étape 11.3) : PDF de consentement (11.4), documents médicaux reçus (11.10).
    Contenu et nom chiffrés ; contrôlés et enregistrés uniquement par app/fichiers.py ; effacés avec le patient."""

    __tablename__ = "fichiers"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    # Consultation concernée (PDF de consentement, 11.4). Brouillon supprimé → None : le consentement reste au dossier.
    consultation_id: Mapped[int | None] = mapped_column(ForeignKey("consultations.id", ondelete="SET NULL"),
                                                        index=True)
    categorie: Mapped[str] = mapped_column(String(20))  # « consentement » | « document »
    nom: Mapped[str] = mapped_column(EncryptedText)  # « bilan_sanguin_dupont.pdf » : peut être médical
    type_mime: Mapped[str] = mapped_column(String(60))
    taille: Mapped[int]  # octets du fichier d'origine
    # Différée : lister les fichiers d'un dossier ne charge ni ne déchiffre des Mo de PDF.
    contenu: Mapped[bytes] = mapped_column(EncryptedBytes, deferred=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Document médical reçu (étape 11.10, app/documents.py) ; tout est vide pour un PDF de consentement.
    statut: Mapped[str | None] = mapped_column(String(10))  # « a_relire » | « valide » (alors non modifiable)
    valide_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    analyse: Mapped[dict | None] = mapped_column(EncryptedJSON)  # schemas.AnalyseDocument : valeurs, conclusion...
    alertes: Mapped[list | None] = mapped_column(EncryptedJSON)  # contrôles du dépôt (peuvent citer un nom)
    model: Mapped[str | None] = mapped_column(String(60))  # modèle qui a lu le document ; vide si non lu
    prompt_version: Mapped[str | None] = mapped_column(String(10))

    patient: Mapped[Patient] = relationship(back_populates="fichiers")
    consultation: Mapped["Consultation | None"] = relationship(back_populates="fichiers")


class Message(Base):
    """SMS envoyé (ou simulé) à un patient (étape 11.11), créé uniquement par app/sms.py. Texte et numéro chiffrés ;
    effacés avec le patient."""

    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(20))  # « rappel_rdv » (11.12) | « resultats » (11.13)
    destinataire: Mapped[str] = mapped_column(EncryptedText)  # numéro au moment de l'envoi (+33612345678)
    texte: Mapped[str] = mapped_column(EncryptedText)
    segments: Mapped[int]  # SMS facturés
    statut: Mapped[str] = mapped_column(String(10))  # « simule » (rien n'est parti) | « envoye » | « echec »
    reference: Mapped[str | None] = mapped_column(String(100))  # identifiant chez le fournisseur
    # Document reçu dont le message annonce les résultats (étape 11.13) ; document effacé → None, le message reste.
    document_id: Mapped[int | None] = mapped_column(ForeignKey("fichiers.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    patient: Mapped[Patient] = relationship(back_populates="messages")


class AdresseMessagerie(Base):
    """Adresse MedScribe d'un médecin (étape 16.5c) : `alias@MESSAGERIE_DOMAINE`. Une adresse quittée reste à lui
    (inactive, il peut la reprendre) et n'est JAMAIS redonnée à un autre médecin : il recevrait les e-mails des patients
    du premier. Une seule adresse active par médecin."""

    __tablename__ = "adresses_messagerie"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int | None] = mapped_column(ForeignKey("doctors.id", ondelete="SET NULL"), index=True)
    alias: Mapped[str] = mapped_column(String(40), unique=True)  # « dr.cohen » (pas une donnée de santé)
    active: Mapped[bool] = mapped_column(default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Courriel(Base):
    """E-mail reçu dans la boîte MedScribe du médecin (étape 16.5c), créé uniquement par app/courriels.py après ses
    contrôles. Tout ce qui vient de l'expéditeur est chiffré ; jamais de HTML (texte seul). `patient_id` : rattaché
    seulement si l'expéditeur est vérifié ET son adresse est celle d'UN patient du médecin."""

    __tablename__ = "courriels"
    __table_args__ = (UniqueConstraint("doctor_id", "empreinte_message", name="uq_courriels_doctor_message"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    patient_id: Mapped[int | None] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    sens: Mapped[str] = mapped_column(String(10), default="recu", server_default="recu")  # « recu » | « envoye »
    # SHA-256 de l'identifiant du message : la même notification renvoyée par le fournisseur n'est gardée qu'une fois.
    empreinte_message: Mapped[str] = mapped_column(String(64))
    expediteur: Mapped[str] = mapped_column(EncryptedText)  # adresse « De : », en minuscules
    # Empreinte HMAC de l'expéditeur (comme celle des patients, app/crypto.py) : limites par expéditeur sans déchiffrer.
    expediteur_empreinte: Mapped[str | None] = mapped_column(String(64), index=True)
    expediteur_nom: Mapped[str | None] = mapped_column(EncryptedText)
    repondre_a: Mapped[str | None] = mapped_column(EncryptedText)
    expediteur_verifie: Mapped[bool] = mapped_column(default=False)  # DMARC (ou DKIM sans politique DMARC) réussi
    indesirable: Mapped[bool] = mapped_column(default=False, server_default=false())  # pourriel, DMARC « quarantine »
    sujet: Mapped[str] = mapped_column(EncryptedText)
    texte: Mapped[str] = mapped_column(EncryptedText)
    alertes: Mapped[list] = mapped_column(EncryptedJSON)  # [{"code": ...}, {"code": "piece_refusee", "nom": ...}]
    recu_le: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    lu_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    # Réponse du médecin (16.5d, `courriels.repondre`) : `expediteur` = SON adresse MedScribe, `destinataire` = l'adresse
    # de l'expéditeur vérifié, `envoi` = « simule » (rien n'est parti ; l'envoi réel vient en 16.5e). Vides pour un reçu.
    destinataire: Mapped[str | None] = mapped_column(EncryptedText)
    envoi: Mapped[str | None] = mapped_column(String(10))
    # Envoi (16.5e1, `courriels.envoyer`) : « reponse » | « confirmation_rdv » | « rappel_rdv » | « document » ;
    # identifiant chez le fournisseur ; empreinte HMAC du destinataire (limite par destinataire sans déchiffrer).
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
    """Pièce jointe gardée d'un e-mail reçu (16.5c) : PDF entier, ou image JPEG / PNG réenregistrée sans métadonnées.
    Contenu et nom chiffrés. Entre dans le dossier seulement par les « documents reçus » (relecture du médecin, 16.5d)."""

    __tablename__ = "pieces_jointes_courriel"

    id: Mapped[int] = mapped_column(primary_key=True)
    courriel_id: Mapped[int] = mapped_column(ForeignKey("courriels.id", ondelete="CASCADE"), index=True)
    nom: Mapped[str] = mapped_column(EncryptedText)
    type_mime: Mapped[str] = mapped_column(String(60))  # établi d'après le contenu, jamais d'après l'expéditeur
    taille: Mapped[int]
    contenu: Mapped[bytes] = mapped_column(EncryptedBytes, deferred=True)
    # « Documents reçus » du patient où ce PDF a été versé (16.5d) ; document effacé avant validation → de nouveau libre.
    fichier_id: Mapped[int | None] = mapped_column(ForeignKey("fichiers.id", ondelete="SET NULL"))

    courriel: Mapped[Courriel] = relationship(back_populates="pieces")


class LienDocument(Base):
    """Lien sécurisé vers le PDF d'une consultation validée, envoyé au patient par e-mail (étape 16.5e3, app/liens.py).
    Seule l'empreinte SHA-256 du jeton est gardée : une copie de la base ne permet pas d'ouvrir les liens. Le PDF est
    refait à chaque ouverture (jamais stocké) ; le patient tape son ת״ז, `essais_rates` faux au plus puis bloqué."""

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
    """Page publique de prise de rendez-vous d'un médecin (étape 16.7, app/prise_rdv.py), une par médecin, éteinte par
    défaut. `lien` : tiré au hasard (jamais le nom du médecin), remplaçable ; il se montre au médecin pour être partagé,
    ce n'est pas un secret qui ouvre des données. `horaires` : {"lundi": [["08:00", "13:00"], ...], ...}, heure du
    cabinet. Rien de médical."""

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
    """Demande faite sur la page publique (16.7c, app/prise_rdv.py) : le créneau est TENU jusqu'à `expire_le` pendant
    que le patient tape le code reçu. Coordonnées chiffrées ; empreinte HMAC du téléphone (limites sans déchiffrer,
    comme les e-mails : rotation des clés comprise) ; seulement l'empreinte du jeton de la demande et celle du code."""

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
    canal: Mapped[str] = mapped_column(String(6))  # « sms » | « email » : par où sont partis le code et la confirmation
    langue: Mapped[str] = mapped_column(String(5))
    essais: Mapped[int] = mapped_column(default=0, server_default="0")
    expire_le: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confirmee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rdv_id: Mapped[int | None] = mapped_column(ForeignKey("rendez_vous.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class AccesPatient(Base):
    """Accès d'UN patient à son espace (étape 17.9, app/espace_patient.py), ouvert par son médecin. `lien` : l'adresse
    `/patient/<lien>`, tirée au hasard, une par patient, remplaçable : ce n'est pas un secret qui ouvre des données (il
    faut encore le ת״ז et un code reçu sur le téléphone ou l'e-mail du dossier). Le code n'est gardé qu'en empreinte
    HMAC, 10 minutes, `code_essais` faux au plus. `session_version` : l'incrémenter coupe toutes les sessions du patient.
    Statut : jamais invité (pas de ligne) | invité (jamais connecté) | actif | bloqué (trop d'échecs) | révoqué."""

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
    echecs: Mapped[int] = mapped_column(default=0, server_default="0")  # depuis la dernière connexion réussie
    codes_debut: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # fenêtre de la limite de codes
    codes_nb: Mapped[int] = mapped_column(default=0, server_default="0")

    patient: Mapped[Patient] = relationship(back_populates="acces")


class DemandePatient(Base):
    """Demande faite par le patient depuis son espace (17.9b) : « modifier » une information, poser une question. Il ne
    change rien lui-même : le médecin lit, agit, puis marque « traitée ». Texte chiffré ; effacée avec le patient."""

    __tablename__ = "demandes_patient"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    genre: Mapped[str] = mapped_column(String(12))  # « modification » | « question » | « autre »
    section: Mapped[str | None] = mapped_column(String(20))  # l'endroit de l'espace concerné (liste fermée)
    texte: Mapped[str] = mapped_column(EncryptedText)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    lu_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    traitee_le: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EchangePatient(Base):
    """Une question du patient à son Jarvis et la réponse (17.9c). Gardés chiffrés ET visibles du médecin : il peut voir ce
    que l'IA a expliqué à son patient. Effacés avec le patient."""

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
    """Qui a fait quoi, quand. Ne contient JAMAIS de contenu médical."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int | None] = mapped_column(index=True)
    action: Mapped[str] = mapped_column(String(40))
    entity: Mapped[str] = mapped_column(String(30))
    entity_id: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # Étape 14.4a : empreinte de scellé (chaîne HMAC, voir app/audit.py) ; vide tant que la ligne n'est pas scellée.
    empreinte: Mapped[str | None] = mapped_column(String(64))