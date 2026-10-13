from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, computed_field, field_validator

EMAIL_RE = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


# ---------- Contenu médical (partagé entre LLM, API et PDF) ----------
class Medicament(BaseModel):
    nom: str = Field(max_length=200)
    posologie: str = Field(max_length=500)


class CompteRendu(BaseModel):
    motif_consultation: str = Field(max_length=2000)
    historique_medical: str = Field(max_length=4000)
    symptomes: list[str] = Field(max_length=50)
    diagnostic_presume: str = Field(max_length=2000)


class Ordonnance(BaseModel):
    medicaments: list[Medicament] = Field(max_length=30)
    examens_a_realiser: list[str] = Field(max_length=30)
    recommandations_generales: str = Field(max_length=4000)


# ---------- Schéma imposé au LLM (structured output, aucun défaut) ----------
class Extrait(BaseModel):
    champ: str  # "motif", "diagnostic", "medicament:<nom>", "examen:<nom>"
    citation: str  # phrase COPIÉE MOT POUR MOT depuis la transcription


class Extraction(BaseModel):
    _model_used: str = PrivateAttr(default="")  # renseigné par llm.py ; non envoyé à l'IA
    _usage: dict = PrivateAttr(default_factory=dict)  # tokens consommés (renseigné par llm.py), pour mesurer le coût
    transcription: str
    compte_rendu: CompteRendu
    ordonnance: Ordonnance
    extraits: list[Extrait]


# ---------- API ----------
class ProfilIn(BaseModel):
    """Informations professionnelles du médecin : en-tête des PDF, documents rédigés par Jarvis (« Je soussigné(e)... »,
    « Fait à ... »). Demandées à l'inscription, modifiables dans « Mon compte »."""
    full_name: str = Field(min_length=2, max_length=120)
    specialty: str = Field(default="Médecine générale", min_length=2, max_length=80)
    # Répertoire Partagé des Professionnels de Santé : identifiant national à 11 chiffres (imprimé sur les PDF).
    rpps: str | None = Field(default=None, pattern=r"^\d{11}$")
    # Identifiant Assurance Maladie : 9 caractères, dont le département en tête (2A / 2B pour la Corse).
    numero_am: str | None = Field(default=None, pattern=r"^(\d{2}|2[AB])\d{7}$")
    adresse_cabinet: str = Field(min_length=3, max_length=300)
    code_postal: str = Field(pattern=r"^\d{5}$")
    ville: str = Field(min_length=1, max_length=100)
    telephone: str = Field(pattern=r"^\+?[0-9][0-9 .()-]{5,24}$")

    @field_validator("full_name", "specialty", "rpps", "numero_am", "adresse_cabinet", "code_postal", "ville",
                     "telephone", mode="before")
    @classmethod
    def _sans_espaces_autour(cls, v):
        """Espaces retirés champ par champ (pas via la config du modèle : RegisterIn en hérite, et le mot de passe ne
        doit jamais être modifié). Champ vide = non renseigné (refusé s'il est obligatoire)."""
        return (v.strip() or None) if isinstance(v, str) else v


class RegisterIn(ProfilIn):
    email: str = Field(pattern=EMAIL_RE, max_length=255)
    password: str = Field(min_length=10, max_length=128)


class DoctorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    specialty: str
    rpps: str | None
    numero_am: str | None = None
    adresse_cabinet: str | None = None
    code_postal: str | None = None
    ville: str | None = None
    telephone: str | None = None
    totp_enabled: bool = False

    @computed_field
    @property
    def profil_complet(self) -> bool:
        """Faux pour les comptes créés avant l'étape 7.4 : l'interface demande de compléter le profil."""
        return all((self.adresse_cabinet, self.code_postal, self.ville, self.telephone))


class TotpSetupOut(BaseModel):
    secret: str  # à saisir à la main si le QR code ne peut pas être scanné
    otpauth_uri: str
    qr_code: str  # image SVG « data: »


class TotpCodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=20)  # 6 chiffres, ou code de secours « XXXX-XXXX »


class TotpDisableIn(TotpCodeIn):
    password: str = Field(min_length=1, max_length=128)


class RecoveryCodesOut(BaseModel):
    recovery_codes: list[str]  # affichés UNE seule fois : seules leurs empreintes sont conservées
    access_token: str  # les autres sessions sont révoquées ; celle-ci continue avec ce nouveau jeton


class PreferencesIO(BaseModel):
    """Préférences de rédaction du médecin (style des comptes-rendus et des courriers de Jarvis). Stockées chiffrées."""
    preferences: str = Field(default="", max_length=2000)


class PasswordForgotIn(BaseModel):
    email: str = Field(max_length=255)


class PasswordResetIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    new_password: str = Field(min_length=10, max_length=128)


class PasswordChangeIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class PatientIn(BaseModel):
    nom: str = Field(min_length=1, max_length=100)
    prenom: str = Field(min_length=1, max_length=100)
    date_naissance: date | None = None
    telephone: str | None = Field(default=None, max_length=30)
    adresse: str | None = Field(default=None, max_length=300)
    antecedents: str | None = None


class PatientOut(PatientIn):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime


class ConsultationSummary(BaseModel):
    id: int
    created_at: datetime
    status: str
    source: str
    motif: str


class PatientDetail(PatientOut):
    consultations: list[ConsultationSummary]


class SuppressionOut(BaseModel):
    """« archive » : conservé (dossier médical) et restaurable ; « supprime » : effacé définitivement."""
    resultat: Literal["archive", "supprime"]


class PatientArchive(BaseModel):
    id: int
    nom: str
    prenom: str
    archived_at: datetime


class ConsultationArchive(BaseModel):
    id: int
    patient_id: int
    patient: str
    created_at: datetime
    archived_at: datetime
    motif: str


class ArchivesOut(BaseModel):
    patients: list[PatientArchive]
    consultations: list[ConsultationArchive]


class TextIn(BaseModel):
    transcription: str = Field(min_length=10, max_length=60000)
    consentement: str = Field(max_length=210)  # nom complet écrit par le patient (vérifié : routers/consultations.py)


class ComplementIn(BaseModel):
    """Information apprise après la consultation (résultat d'examen, appel du patient...), ajoutée sans réécrire le
    compte-rendu validé."""
    model_config = ConfigDict(str_strip_whitespace=True)
    texte: str = Field(min_length=1, max_length=4000)


class Complement(BaseModel):
    date: datetime
    texte: str


class ConsultationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    patient_id: int
    created_at: datetime
    source: str
    status: str
    validated_at: datetime | None
    transcription: str | None
    compte_rendu: CompteRendu
    ordonnance: Ordonnance
    warnings: list[str] = Field(default_factory=list)
    complements: list[Complement] = Field(default_factory=list)
    model: str
    prompt_version: str

    @field_validator("warnings", "complements", mode="before")
    @classmethod
    def _none_to_empty(cls, v):
        """Colonnes nullables en base : None doit devenir [] (sinon erreur 500 à la sérialisation)."""
        return [] if v is None else v


class ConsultationUpdate(BaseModel):
    compte_rendu: CompteRendu
    ordonnance: Ordonnance


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    action: str
    entity: str
    entity_id: int | None
    created_at: datetime
