"""API inputs and outputs (Pydantic): everything that comes in is validated here (lengths, formats, phone, ת״ז, dates),
everything that goes out is described here; plus the medical content shared by the AI, the API and the PDFs."""

import re
from datetime import date, datetime
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, computed_field, field_validator, model_validator

from app import couleurs, telephones
from app.config import FUSEAU
from app.crypto import normaliser_email
from app.i18n import t
from app.langues import LANGUE_DEFAUT, LANGUES

EMAIL_RE = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
# A patient's address (16.5b): stricter, because e-mails will go to it (16.5e): characters allowed by the standard in the
# part before @, domain in letters / digits / hyphens, without space or line break (forged header).
EMAIL_PATIENT_RE = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+"
                              r"[A-Za-z]{2,24}")
# Transcript of a consultation: 1 h of speech = 45,000 to 95,000 characters depending on the language and the pace (13.1e).
TRANSCRIPTION_MAX = 120_000

# Country of the phone number (2-letter ISO code, step 11.5): used to read the typed number, not saved.
PAYS_TELEPHONE = Field(default=None, pattern=r"^[A-Za-z]{2}$", exclude=True)


def telephone_international(saisie: str | None, pays: str | None) -> str | None:
    """Number typed + country → international format (+33612345678), or a validation error the doctor can read."""
    try:
        return telephones.normaliser(saisie, pays)
    except telephones.TelephoneInvalide as e:
        raise ValueError(str(e)) from None


def sans_blanc(v):
    """Typed text: spaces removed around it; empty = not filled in (None)."""
    return (v.strip() or None) if isinstance(v, str) else v


class _InfosTelephone(BaseModel):
    """Output that carries a `telephone` (doctor, patient): the number described for the screen."""

    @computed_field
    @property
    def telephone_infos(self) -> dict[str, str] | None:
        """Country, country code, national and readable form of the number (None: old number without a country code, to
        check)."""
        return telephones.decrire(self.telephone)


# ---------- Medical content (shared by the LLM, the API and the PDFs) ----------
class Medicament(BaseModel):
    nom: str = Field(max_length=200)
    posologie: str = Field(max_length=500)


class Mesures(BaseModel):
    """Poids et taille mesurés PENDANT la consultation (étape 13.1f2b) : à la validation, ils remplacent ceux du dossier
    permanent (choix du propriétaire). Mêmes bornes que le dossier (`PatientIn`)."""
    poids_kg: float | None = Field(default=None, gt=0, le=500)
    taille_cm: float | None = Field(default=None, ge=20, le=260)


class CompteRendu(BaseModel):
    """La consultation du jour uniquement : allergies, antécédents et traitements de fond sont dans le dossier
    patient (étape 7.2). `examen_clinique` et `mesures` (13.1f2b) : vides pour les comptes-rendus d'avant."""
    motif_consultation: str = Field(max_length=2000)
    symptomes: list[str] = Field(max_length=50)
    examen_clinique: list[str] = Field(default_factory=list, max_length=50)
    diagnostic_presume: str = Field(max_length=2000)
    mesures: Mesures = Field(default_factory=Mesures)


class CompteRenduOut(CompteRendu):
    # Old "history" field of the reports from before step 7.2: kept as it was validated (display, PDF), never filled in for a
    # new consultation.
    historique_medical: str | None = Field(default=None, max_length=4000)

    def a_enregistrer(self) -> dict:
        """The report as it is kept: without an empty "history" field, but with the empty measurements (null) as the AI
        writes them (13.1f2b), so that "nothing changed" can be seen (12.5)."""
        return self.model_dump(exclude={"historique_medical"} if self.historique_medical is None else None)


class Ordonnance(BaseModel):
    medicaments: list[Medicament] = Field(max_length=30)
    examens_a_realiser: list[str] = Field(max_length=30)
    recommandations_generales: str = Field(max_length=4000)


# ---------- Schema imposed on the LLM (structured output, no defaults) ----------
class Extrait(BaseModel):
    champ: str  # "motif", "diagnostic", "medicament:<nom>", "examen:<nom>"
    citation: str  # sentence COPIED WORD FOR WORD from the transcript


class Extraction(BaseModel):
    _model_used: str = PrivateAttr(default="")  # filled in by llm.py; not sent to the AI
    _usage: dict = PrivateAttr(default_factory=dict)  # tokens used (filled in by llm.py), to measure the cost
    transcription: str
    compte_rendu: CompteRendu
    ordonnance: Ordonnance
    extraits: list[Extrait]
    langue_source: str | None = None  # language spoken during the consultation (ISO 639-1 code), step 11.9


# ---------- API ----------
class ProfilIn(BaseModel):
    """The doctor's professional information: header of the PDFs, documents written by Jarvis ("I, the undersigned...",
    "Done in ..."). Asked for at sign-up, editable in "My account"."""
    full_name: str = Field(min_length=2, max_length=120)
    specialty: str = Field(default="Médecine générale", min_length=2, max_length=80)
    # Ministry of Health licence (מ.ר., step 12.9), "12345" or "1-12345": the doctor's only identifier since 13.5b (French
    # RPPS and health insurance numbers removed; sent by an old screen, they are ignored).
    numero_licence: str | None = Field(default=None, max_length=10)
    adresse_cabinet: str = Field(min_length=3, max_length=300)
    code_postal: str = Field(max_length=20)  # מיקוד: 7 digits (checked below, readable message)
    ville: str = Field(min_length=1, max_length=100)
    telephone: str = Field(max_length=40)
    telephone_pays: str | None = PAYS_TELEPHONE
    # No more practice country to choose (13.5b: product sold in Israel only; a "pays" sent is ignored).

    @field_validator("full_name", "specialty", "numero_licence", "adresse_cabinet", "code_postal", "ville",
                     "telephone", mode="before")
    @classmethod
    def _sans_espaces_autour(cls, v):
        """Spaces removed field by field (not through the model config: RegisterIn inherits from it, and the password must
        never be changed). Empty field = not filled in (refused if it is required)."""
        return sans_blanc(v)

    @field_validator("numero_licence")
    @classmethod
    def _licence(cls, v):
        if v is not None and not re.fullmatch(r"(\d{1,2}-)?\d{4,7}", v):
            raise ValueError(t("serveur.licence_invalide"))
        return v

    @field_validator("code_postal")
    @classmethod
    def _code_postal(cls, v):
        if not re.fullmatch(r"\d{7}", v):
            raise ValueError(t("serveur.code_postal_invalide"))
        return v

    @model_validator(mode="after")
    def _telephone(self):
        # Number without a chosen country: read as Israeli.
        self.telephone = telephone_international(self.telephone, self.telephone_pays or "IL")
        return self


class ReglagesIn(BaseModel):
    """"Settings" page: appearance (step 11.6) and language (step 11.7) of the application, kept on the doctor's account.
    One setting at a time is enough; the others do not change."""
    theme: Literal["auto", "clair", "sombre"] | None = None
    langue: Literal[LANGUES] | None = None
    rappels_actifs: bool | None = None  # text message reminders 24 h before appointments (step 11.12)
    fuseau: str | None = Field(default=None, max_length=64)  # fuseau du cabinet (« Asia/Jerusalem »)
    couleur: int | None = Field(default=None, ge=0, le=359)  # site hue, in degrees (step 12.12c)

    @field_validator("fuseau")
    @classmethod
    def _fuseau_connu(cls, v):
        from zoneinfo import available_timezones

        if v is not None and v not in available_timezones():
            raise ValueError(t("serveur.fuseau_inconnu"))
        return v

    @model_validator(mode="after")
    def _au_moins_un(self):
        if all(v is None for v in (self.theme, self.langue, self.rappels_actifs, self.fuseau, self.couleur)):
            raise ValueError(t("serveur.aucun_reglage"))
        return self


class RegisterIn(ProfilIn):
    email: str = Field(pattern=EMAIL_RE, max_length=255)
    password: str = Field(min_length=10, max_length=128)
    # That of the sign-up screen (step 11.7); missing: Hebrew.
    langue: Literal[LANGUES] | None = None


class DoctorOut(_InfosTelephone):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    specialty: str
    numero_licence: str | None = None  # step 12.9
    adresse_cabinet: str | None = None
    code_postal: str | None = None
    ville: str | None = None
    telephone: str | None = None
    totp_enabled: bool = False
    double_auth_requise: bool = False  # 14.3e2: required and not on yet → the activation screen only
    a_photo: bool = False  # the photo itself: GET /api/auth/photo
    a_signature: bool = False  # step 12.7; the image itself: GET /api/auth/signature
    theme: str = "auto"  # Settings (step 11.6)
    langue: str = LANGUE_DEFAUT  # Settings (step 11.7)
    rappels_actifs: bool = True  # Settings (step 11.12)
    fuseau: str = "Asia/Jerusalem"
    couleur: int | None = None  # Settings (step 12.12c); empty = original colour

    @computed_field
    @property
    def palette(self) -> dict[str, dict[str, str]] | None:
        """Site colours for the chosen hue (light and dark), set by the interface right at login."""
        return None if self.couleur is None else couleurs.palette(self.couleur)

    @computed_field
    @property
    def profil_complet(self) -> bool:
        """False for accounts created before step 7.4: the interface asks them to complete the profile."""
        return all((self.adresse_cabinet, self.code_postal, self.ville, self.telephone))


class TotpSetupOut(BaseModel):
    secret: str  # to type by hand if the QR code cannot be scanned
    otpauth_uri: str
    qr_code: str  # image SVG « data: »


class TotpCodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=20)  # 6 chiffres, ou code de secours « XXXX-XXXX »


class FermetureIn(BaseModel):
    """Closing one's account (18.7h): the password, and a two-factor code if it is on."""
    password: str = Field(min_length=1, max_length=128)
    code: str | None = Field(default=None, max_length=20)


class TotpDisableIn(TotpCodeIn):
    password: str = Field(min_length=1, max_length=128)


class RecoveryCodesOut(BaseModel):
    recovery_codes: list[str]  # shown ONCE only: only their fingerprints are kept
    access_token: str  # the other sessions are revoked; this one continues with this new token


class PreferencesIO(BaseModel):
    """The doctor's writing preferences (style of the reports and of Jarvis's letters). Stored encrypted."""
    preferences: str = Field(default="", max_length=2000)


class PasswordForgotIn(BaseModel):
    email: str = Field(max_length=255)


class PasswordResetIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    new_password: str = Field(min_length=10, max_length=128)


class PasswordChangeIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


class PhotoOut(BaseModel):
    photo: str  # "data:image/jpeg;base64,...": can be shown directly (the CSP allows data: images)


class SignatureOut(BaseModel):
    signature: str  # "data:image/png;base64,..." (step 12.7)


class CleAudioOut(BaseModel):
    cle: str  # 32 bytes in base64: AES-GCM key of the audio kept on the computer (step 14.3b2)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


def tz_valide(numero: str) -> bool:
    """Israeli identity card (ת״ז): 9 digits (leading zeros often left out), the last one is a check digit: digits
    multiplied in turn by 1 and 2, digits of the products added up, total a multiple of 10."""
    if not re.fullmatch(r"\d{1,9}", numero) or not int(numero):
        return False
    total = sum(sum(divmod(int(c) * (1 + i % 2), 10)) for i, c in enumerate(numero.zfill(9)))
    return total % 10 == 0


CAISSES_MALADIE = ("clalit", "maccabi", "meuhedet", "leumit")  # les 4 קופות חולים


class PatientIn(BaseModel):
    """PERMANENT patient record (step 7.2): identity and lasting medical information. The consultation, for its part,
    keeps only what concerns that day."""
    nom: str = Field(min_length=1, max_length=100)
    prenom: str = Field(min_length=1, max_length=100)
    date_naissance: date | None = None
    sexe: Literal["F", "M"] | None = None
    numero_identite: str | None = None  # ת״ז (12.9): spaces and hyphens accepted, padded to 9 digits, checked
    caisse_maladie: Literal[CAISSES_MALADIE] | None = None
    telephone: str | None = Field(default=None, max_length=40)  # saved in international format (11.5)
    telephone_pays: str | None = PAYS_TELEPHONE
    adresse: str | None = Field(default=None, max_length=300)
    allergies: str | None = Field(default=None, max_length=4000)
    antecedents: str | None = Field(default=None, max_length=4000)
    traitements_fond: str | None = Field(default=None, max_length=4000)
    poids_kg: float | None = Field(default=None, gt=0, le=500)
    taille_cm: float | None = Field(default=None, ge=20, le=260)
    groupe_sanguin: Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"] | None = None
    medecin_traitant: str | None = Field(default=None, max_length=200)
    # Messages to the patient (step 11.11): consent collected from them; language of their messages (empty = mine).
    sms_accepte: bool = False
    langue_messages: Literal[LANGUES] | None = None
    # E-mail address and the patient's consent to e-mails (16.5b), same rule as text messages.
    email: str | None = Field(default=None, max_length=254)
    email_accepte: bool = False

    @field_validator("email", mode="before")
    @classmethod
    def _email(cls, v):
        email = normaliser_email(v) if isinstance(v, str) else v
        if email is not None and not (isinstance(email, str) and EMAIL_PATIENT_RE.fullmatch(email)):
            raise ValueError(t("serveur.email_invalide"))
        return email

    @field_validator("date_naissance")
    @classmethod
    def _naissance_plausible(cls, v):
        # "Today" in Israel, not on the server's clock (UTC): a baby born after midnight is not in the future.
        if v is not None and not date(1900, 1, 1) <= v <= datetime.now(FUSEAU).date():
            raise ValueError(t("serveur.naissance_invalide"))
        return v

    @field_validator("numero_identite", mode="before")
    @classmethod
    def _tz(cls, v):
        if v is None or not str(v).strip():
            return None
        numero = re.sub(r"[\s-]+", "", str(v))
        if not tz_valide(numero):
            raise ValueError(t("serveur.tz_invalide"))
        return numero.zfill(9)

    @field_validator("caisse_maladie", mode="before")
    @classmethod
    def _caisse_vide(cls, v):
        return v or None  # "" from the form = not filled in

    # On input only: PatientOut inherits from this model, and an old number without a country code (before 11.5) must stay
    # readable (flagged to check), not make the opening of the record fail.
    verifier_telephone: ClassVar[bool] = True

    @model_validator(mode="after")
    def _telephone_international(self):
        if self.verifier_telephone:
            self.telephone = telephone_international(self.telephone, self.telephone_pays)
        return self


class PatientResume(BaseModel):
    """Row of the patient menu: only what is shown (data minimisation). The full record (allergies, ת״ז...) is sent only
    when the file is opened."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    nom: str
    prenom: str
    date_naissance: date | None
    sexe: str | None


# Record fields editable one by one (Jarvis, confirmation in the chat): not the identity (last name, first name, ת״ז...).
CHAMPS_DOSSIER = ("allergies", "antecedents", "traitements_fond", "poids_kg", "taille_cm", "groupe_sanguin",
                  "medecin_traitant", "telephone", "adresse")


class DossierChampIn(BaseModel):
    """A record field, after the doctor's confirmation (validated with the rules of PatientIn)."""
    champ: Literal[CHAMPS_DOSSIER]
    valeur: str | float | None = None


class PatientOut(PatientIn, _InfosTelephone):
    model_config = ConfigDict(from_attributes=True)
    verifier_telephone: ClassVar[bool] = False
    id: int
    created_at: datetime
    sms_accepte_le: datetime | None = None  # date of the patient's consent (step 11.11)
    email_accepte_le: datetime | None = None  # date of the patient's consent to e-mails (16.5b)
    a_photo: bool = False  # photo on the file (17.3e); the image itself: GET /patients/{id}/photo


class ConsultationSummary(BaseModel):
    id: int
    created_at: datetime
    status: str
    source: str
    motif: str
    en_direct: bool = False  # live listening not finished, in progress or cut (13.1c): "Resume"
    a_relancer: bool = False  # live listening whose writing failed, audio kept (13.1c2): "Retry"


class PatientDetail(PatientOut):
    consultations: list[ConsultationSummary]


class SuppressionOut(BaseModel):
    """"archive": kept (medical record) and restorable; "supprime": erased for good."""
    resultat: Literal["archive", "supprime"]


class PatientArchive(BaseModel):
    id: int
    nom: str
    prenom: str
    date_naissance: date | None
    archived_at: datetime
    consultations: int  # validated consultations or drafts kept in their record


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
    transcription: str = Field(min_length=10, max_length=TRANSCRIPTION_MAX)
    consentement: str = Field(max_length=210)  # full name written by the patient (checked: routers/consultations.py)


class ConsentementIn(BaseModel):
    """Full name written by the patient at the start of the recording (step 11.4)."""
    consentement: str = Field(max_length=210)


class DirectIn(BaseModel):
    """Start of a consultation with live listening (step 13.1b): name written by the patient and consent PDF collected on
    the "Start" click."""
    consentement: str = Field(max_length=210)
    consentement_id: int | None = None


class DirectFinIn(BaseModel):
    """"Finish": how many chunks the browser sent for its last recorder (step 13.1b2)."""
    segment: int = Field(ge=0)
    paquets: int = Field(ge=0, le=400)  # = flux.PAQUET_MAX (not imported: app.flux depends on this module through llm)


class NoteDirect(BaseModel):
    """Important point noted by the AI during the consultation (step 13.1d), backed by a quote that was found."""
    categorie: str
    texte: str  # in the doctor's language
    citation: str  # word for word, in the language spoken


class DirectEtat(BaseModel):
    """Live listening not written up yet (step 13.1c): enough to resume at the right place after a cut."""
    ouvert: bool  # recording not finished: "Resume" or "Finish"; closed and in error: "Retry"
    segment: int  # number of the next recorder
    secondes: int  # audio already received (1 h limit)
    notes: list[NoteDirect] = []  # live notes (13.1d), in the order they were taken


class PaquetOut(BaseModel):
    recu: bool  # False: chunk already received (sent again by the browser), ignored
    notes: list[NoteDirect] = []  # live notes up to date (13.1d): the browser has nothing else to ask for


class ComplementIn(BaseModel):
    """Information learned after the consultation (test result, patient's call...), added without rewriting the validated
    report."""
    model_config = ConfigDict(str_strip_whitespace=True)
    texte: str = Field(min_length=1, max_length=4000)


class Complement(BaseModel):
    date: datetime
    texte: str


class VersionConsultation(BaseModel):
    """Replaced version of a validated consultation (step 12.5): kept as it is, never changed."""
    remplacee_le: datetime
    raison: str | None = None
    compte_rendu: CompteRenduOut
    ordonnance: Ordonnance
    transcription: str | None = None


class MesureChangee(BaseModel):
    champ: Literal["poids_kg", "taille_cm"]
    avant: float | None
    apres: float


class ConsultationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    patient_id: int
    created_at: datetime
    source: str
    status: str
    validated_at: datetime | None
    transcription: str | None
    compte_rendu: CompteRenduOut
    ordonnance: Ordonnance
    warnings: list[str] = Field(default_factory=list)
    complements: list[Complement] = Field(default_factory=list)
    consentement_id: int | None = None  # consent PDF (step 11.4): GET /api/fichiers/{id}
    langue_source: str | None = None  # language spoken during the consultation (step 11.9)
    # Answer of the validation only (13.1f2b): weight / height of the record replaced by those measured that day.
    dossier_mis_a_jour: list[MesureChangee] = Field(default_factory=list)
    model: str
    prompt_version: str

    modifiee_le: datetime | None = None  # last correction after validation (step 12.5)
    versions: list[VersionConsultation] = Field(default_factory=list)  # replaced versions, the oldest first
    direct: DirectEtat | None = None  # live listening not written up yet (step 13.1c)

    @field_validator("warnings", "complements", "versions", mode="before")
    @classmethod
    def _none_to_empty(cls, v):
        """Nullable columns in the database: None must become [] (otherwise a 500 error on serialisation)."""
        return [] if v is None else v


class ConsultationUpdate(BaseModel):
    compte_rendu: CompteRenduOut  # an old draft keeps its "history" field
    ordonnance: Ordonnance
    # Notes written by the doctor for a consultation WITHOUT recording (step 12.4); refused for a recorded consultation,
    # whose transcript is what was said.
    transcription: str | None = Field(default=None, max_length=TRANSCRIPTION_MAX)


class ModificationIn(BaseModel):
    """Correction of a VALIDATED consultation (step 12.5): the current version goes into the history."""
    compte_rendu: CompteRenduOut
    ordonnance: Ordonnance
    transcription: str | None = Field(default=None, max_length=TRANSCRIPTION_MAX)  # None = unchanged
    raison: str | None = Field(default=None, max_length=300)  # "the AI misheard the drug"


# ---------- Agenda (phase 9) ----------
class RdvIn(BaseModel):
    """An appointment: a patient of the practice OR a person without a record (free name), never both.
    A time without a time zone (sent by the browser) is an Israel time."""
    debut: datetime
    duree_minutes: int = Field(default=20, ge=5, le=480)
    patient_id: int | None = None
    nom_libre: str | None = Field(default=None, max_length=120)
    motif: str | None = Field(default=None, max_length=300)

    @field_validator("nom_libre", "motif", mode="before")
    @classmethod
    def _vide_si_blanc(cls, v):
        return sans_blanc(v)

    @model_validator(mode="after")
    def _une_seule_personne(self):
        if (self.patient_id is None) == (self.nom_libre is None):
            raise ValueError(t("serveur.rdv_patient_ou_nom"))
        return self


class RdvOut(BaseModel):
    id: int
    debut: datetime  # in the doctor's time zone, with the offset (+02:00 / +03:00 in Israel)
    fin: datetime
    duree_minutes: int
    patient_id: int | None
    patient: str  # "Jean DUPONT" or the free name
    motif: str | None
    # Booked by the patient on the public page (16.7c): their contact details, to reach them or create a record for them.
    en_ligne: bool = False
    contact_telephone: str | None = None  # forme lisible (« +972 54-412-3456 »)
    contact_telephone_e164: str | None = None
    contact_telephone_infos: dict | None = None  # to pre-fill the record (same shape as PatientOut)
    contact_email: str | None = None
    nouveau: bool = False  # online and not seen by the doctor yet (19.5)


class ExportOut(BaseModel):
    """Practice export (19.7): how far it has got; `expire_le` = end of the possible download (pret)."""
    id: int
    statut: Literal["en_cours", "pret", "erreur", "expire"]
    fait: int
    total: int
    created_at: datetime
    expire_le: datetime | None = None


class ProchainsOut(BaseModel):
    """Home: the appointments left today, otherwise those of the next day that has some."""
    jour: date | None
    libelle: str | None  # « Aujourd'hui », « Demain », « Lundi 19 octobre »
    rendez_vous: list[RdvOut]


# ---------- Tasks (step 10.9) ----------
class TacheIn(BaseModel):
    texte: str = Field(min_length=1, max_length=300)
    echeance: date
    patient_id: int | None = None

    @field_validator("texte", mode="before")
    @classmethod
    def _sans_blancs(cls, v):
        return v.strip() if isinstance(v, str) else v


class TacheFaiteIn(BaseModel):
    faite: bool


class FichierOut(BaseModel):
    """File of the patient record, without its content (downloaded separately: GET /api/fichiers/{id})."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    categorie: str  # « consentement » | « document »
    consultation_id: int | None  # consultation concerned (consent PDF)
    nom: str
    taille: int  # octets
    created_at: datetime


# ---------- Received medical documents (step 11.10) ----------
TYPES_DOCUMENT = ("biologie", "imagerie", "courrier", "autre")
RESULTATS_MAX = 200  # valeurs par document (un bilan complet en compte rarement plus de 60)


class ResultatDocument(BaseModel):
    """Une valeur mesurée, recopiée telle qu'écrite dans le document (même langue, même virgule)."""
    nom: str = Field(max_length=200)  # "Hémoglobine"
    valeur: str = Field(max_length=100)  # « 13,5 »
    unite: str = Field("", max_length=50)  # « g/dL »
    normes: str = Field("", max_length=100)  # "13,0 - 17,0"; empty if the document gives none
    ligne: str = Field("", max_length=500)  # the line of the document, copied: proof checked by documents.verifier


class AnalyseDocument(BaseModel):
    """Contenu d'un document reçu : proposé par l'IA, corrigé puis validé par le médecin. Valeurs, normes et
    conclusion telles qu'écrites ; titre et résumé dans la langue du médecin."""
    type_document: Literal[TYPES_DOCUMENT] = "autre"
    titre: str = Field("", max_length=200)  # « Bilan sanguin », « Radiographie du thorax »
    date_document: date | None = None  # test, sample or letter
    emetteur: str = Field("", max_length=200)  # laboratory, hospital, doctor
    patient_nom: str = Field("", max_length=200)  # name written on the document (compared with the record)
    resultats: list[ResultatDocument] = Field(default_factory=list, max_length=RESULTATS_MAX)
    conclusion: str = Field("", max_length=4000)  # conclusion of the document, word for word
    resume: str = Field("", max_length=2000)
    langue_document: str | None = Field(None, pattern=r"^[a-z]{2,3}$")

    @field_validator("date_document", mode="before")
    @classmethod
    def _date_vide(cls, v):
        """Date field cleared in the form: "" = no date."""
        return None if v == "" else v


class PatientProbable(BaseModel):
    """Patient whose name appears on a PDF attached in Jarvis's chat (step 11.10b)."""
    id: int
    nom: str  # « Jean DUPONT »


class DocumentOut(BaseModel):
    """Received document, without the PDF (opened separately: GET /api/fichiers/{id})."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    patient_id: int
    nom: str  # nom du fichier
    taille: int
    created_at: datetime
    statut: str  # « a_relire » | « valide »
    valide_le: datetime | None
    analyse: AnalyseDocument
    alertes: list[str] = Field(default_factory=list)  # checks made on upload, in the doctor's language

    @field_validator("analyse", mode="before")
    @classmethod
    def _analyse_vide(cls, v):
        return {} if v is None else v

    @field_validator("alertes", mode="before")
    @classmethod
    def _aucune_alerte(cls, v):
        return [] if v is None else v


class MessageOut(BaseModel):
    """Text message sent (or simulated) to a patient (step 11.11)."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    type: str  # « rappel_rdv » | « resultats »
    statut: str  # « simule » | « envoye » | « echec »
    segments: int
    texte: str
    destinataire: str
    created_at: datetime
    document_id: int | None = None  # received document whose results it announces (step 11.13)

    @field_validator("destinataire")
    @classmethod
    def _lisible(cls, v: str) -> str:
        return telephones.affiche(v)


class ResultatsApercuIn(BaseModel):
    """Message after results (step 11.13): the assessment and the advice come from the DOCTOR."""
    examen: str = Field(min_length=1, max_length=100)  # « prise de sang », « radio du thorax »
    appreciation: Literal["bons", "a_revoir"]
    conseil: str = Field(default="", max_length=300)

    @model_validator(mode="after")
    def _conseil_si_a_revoir(self):
        if self.appreciation == "a_revoir" and not self.conseil.strip():
            raise ValueError(t("serveur.resultats_conseil_requis"))
        if not self.examen.strip():
            raise ValueError(t("serveur.resultats_examen_requis"))
        return self


class ApercuResultatsOut(BaseModel):
    texte: str
    langue: str  # language of the patient's messages
    segments: int  # billed text messages
    envoi_possible: bool
    raison: str | None = None  # why the sending will be refused (no consent, landline...)


class ResultatsEnvoiIn(BaseModel):
    texte: str = Field(min_length=1, max_length=1000)  # reviewed, possibly changed by the doctor
    document_id: int | None = None


class TacheOut(BaseModel):
    id: int
    texte: str
    echeance: date
    patient_id: int | None
    patient: str | None  # « Jean DUPONT »
    faite: bool
    en_retard: bool  # to do, due date passed
    libelle: str  # « Aujourd'hui », « Demain », « Vendredi 16 octobre »


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    action: str
    entity: str
    entity_id: int | None
    created_at: datetime


# ---------- "Archives" space (step 12.13): everything is read, nothing is written ----------

class ConsultationArchiveResume(ConsultationSummary):
    archivee: bool  # archived on its own (it stays in the archives if the patient is restored)


class FichierArchive(FichierOut):
    titre: str | None = None  # received document: title read in the PDF; consent: nothing
    statut: str | None = None  # received document: "a_relire" | "valide"


class PatientArchiveDetail(PatientOut):
    archived_at: datetime
    consultations: list[ConsultationArchiveResume]
    fichiers: list[FichierArchive]


class ConsultationArchiveDetail(ConsultationOut):
    archived_at: datetime | None  # empty: archived with its patient, not on its own
    patient: str
    patient_archive: bool


# ---------- The doctor's MedScribe mailbox (step 16.5d) ----------

class PatientCourriel(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nom: str
    prenom: str


class PieceCourrielOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    nom: str
    type_mime: str
    taille: int
    fichier_id: int | None  # "received document" where it was filed (empty: not yet)


class CourrielResume(BaseModel):
    """Row of the mailbox: the subject and an excerpt, never the whole message."""
    id: int
    sens: Literal["recu", "envoye"]
    expediteur: str
    expediteur_nom: str | None
    destinataire: str | None
    sujet: str
    extrait: str
    recu_le: datetime
    lu: bool
    expediteur_verifie: bool
    indesirable: bool
    patient: PatientCourriel | None
    nb_pieces: int
    alertes: list[dict]
    envoi: str | None  # sent (16.5e1): "simule" | "envoye" | "echec"; empty for a received e-mail
    genre: str | None = None  # sent: "reponse" | "confirmation_rdv" | "rappel_rdv" | "document"


class CourrielDetail(CourrielResume):
    texte: str
    pieces: list[PieceCourrielOut]
    patients_possibles: list[PatientCourriel]  # the doctor's patients who have the verified sender's address
    reponses: list[CourrielResume]
    reponse_a_id: int | None


class ListeCourriels(BaseModel):
    courriels: list[CourrielResume]
    total: int
    compteurs: dict[str, int]  # non_lus, inconnus, indesirables


class RattacherIn(BaseModel):
    patient_id: int | None = None  # empty: detach


class EnvoiOut(BaseModel):
    """An e-mail sent by the doctor's mailbox (16.5e): "simule" | "envoye" | "echec"."""
    id: int
    envoi: str


class ReponseIn(BaseModel):
    texte: str = Field(max_length=10_000)

    @field_validator("texte")
    @classmethod
    def _non_vide(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("vide")
        return v
