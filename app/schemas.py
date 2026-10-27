"""Entrées et sorties de l'API (Pydantic) : tout ce qui entre est validé ici (longueurs, formats, téléphone,
ת״ז, dates), tout ce qui sort y est décrit ; plus le contenu médical partagé par l'IA, l'API et les PDF."""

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
# Adresse d'un patient (16.5b) : plus stricte, car des e-mails partiront vers elle (16.5e) : caractères permis par la
# norme dans la partie avant @, domaine en lettres / chiffres / tirets, sans espace ni retour à la ligne (en-tête forgé).
EMAIL_PATIENT_RE = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+"
                              r"[A-Za-z]{2,24}")
# Transcription d'une consultation : 1 h de parole = 45 000 à 95 000 caractères selon la langue et le débit (13.1e).
TRANSCRIPTION_MAX = 120_000

# Pays du numéro de téléphone (code ISO à 2 lettres, étape 11.5) : sert à lire le numéro saisi, n'est pas enregistré.
PAYS_TELEPHONE = Field(default=None, pattern=r"^[A-Za-z]{2}$", exclude=True)


def telephone_international(saisie: str | None, pays: str | None) -> str | None:
    """Numéro saisi + pays → format international (+33612345678), ou erreur de validation lisible par le médecin."""
    try:
        return telephones.normaliser(saisie, pays)
    except telephones.TelephoneInvalide as e:
        raise ValueError(str(e)) from None


def sans_blanc(v):
    """Texte saisi : espaces retirés autour ; vide = non renseigné (None)."""
    return (v.strip() or None) if isinstance(v, str) else v


class _InfosTelephone(BaseModel):
    """Sortie qui porte un `telephone` (médecin, patient) : le numéro décrit pour l'écran."""

    @computed_field
    @property
    def telephone_infos(self) -> dict[str, str] | None:
        """Pays, indicatif, forme nationale et lisible du numéro (None : ancien numéro sans indicatif, à vérifier)."""
        return telephones.decrire(self.telephone)


# ---------- Contenu médical (partagé entre LLM, API et PDF) ----------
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
    # Ancien champ « antécédents » des comptes-rendus d'avant l'étape 7.2 : conservé tel qu'il a été validé
    # (affichage, PDF), jamais rempli pour une nouvelle consultation.
    historique_medical: str | None = Field(default=None, max_length=4000)

    def a_enregistrer(self) -> dict:
        """Le compte-rendu tel qu'il est gardé : sans champ « antécédents » vide, mais avec les mesures vides (null)
        comme les écrit l'IA (13.1f2b), pour que « rien n'a changé » se voie (12.5)."""
        return self.model_dump(exclude={"historique_medical"} if self.historique_medical is None else None)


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
    langue_source: str | None = None  # langue parlée pendant la consultation (code ISO 639-1), étape 11.9


# ---------- API ----------
class ProfilIn(BaseModel):
    """Informations professionnelles du médecin : en-tête des PDF, documents rédigés par Jarvis (« Je soussigné(e)... »,
    « Fait à ... »). Demandées à l'inscription, modifiables dans « Mon compte »."""
    full_name: str = Field(min_length=2, max_length=120)
    specialty: str = Field(default="Médecine générale", min_length=2, max_length=80)
    # Licence du ministère de la Santé (מ.ר., étape 12.9), « 12345 » ou « 1-12345 » : seul identifiant du médecin
    # depuis 13.5b (RPPS et n° Assurance Maladie français retirés ; envoyés par un ancien écran, ils sont ignorés).
    numero_licence: str | None = Field(default=None, max_length=10)
    adresse_cabinet: str = Field(min_length=3, max_length=300)
    code_postal: str = Field(max_length=20)  # מיקוד : 7 chiffres (vérifié ci-dessous, message lisible)
    ville: str = Field(min_length=1, max_length=100)
    telephone: str = Field(max_length=40)
    telephone_pays: str | None = PAYS_TELEPHONE
    # Plus de pays du cabinet à choisir (13.5b : produit vendu en Israël seulement ; un « pays » envoyé est ignoré).

    @field_validator("full_name", "specialty", "numero_licence", "adresse_cabinet", "code_postal", "ville",
                     "telephone", mode="before")
    @classmethod
    def _sans_espaces_autour(cls, v):
        """Espaces retirés champ par champ (pas via la config du modèle : RegisterIn en hérite, et le mot de passe ne
        doit jamais être modifié). Champ vide = non renseigné (refusé s'il est obligatoire)."""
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
        # Numéro sans pays choisi : lu en Israël.
        self.telephone = telephone_international(self.telephone, self.telephone_pays or "IL")
        return self


class ReglagesIn(BaseModel):
    """Page « Réglages » : apparence (étape 11.6) et langue (étape 11.7) de l'application, retenues sur le compte du
    médecin. Un réglage à la fois suffit ; les autres ne changent pas."""
    theme: Literal["auto", "clair", "sombre"] | None = None
    langue: Literal[LANGUES] | None = None
    rappels_actifs: bool | None = None  # rappels SMS 24 h avant les rendez-vous (étape 11.12)
    fuseau: str | None = Field(default=None, max_length=64)  # fuseau du cabinet (« Asia/Jerusalem »)
    couleur: int | None = Field(default=None, ge=0, le=359)  # teinte du site, en degrés (étape 12.12c)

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
    # Celle de l'écran d'inscription (étape 11.7) ; absente : l'hébreu.
    langue: Literal[LANGUES] | None = None


class DoctorOut(_InfosTelephone):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    specialty: str
    numero_licence: str | None = None  # étape 12.9
    adresse_cabinet: str | None = None
    code_postal: str | None = None
    ville: str | None = None
    telephone: str | None = None
    totp_enabled: bool = False
    double_auth_requise: bool = False  # 14.3e2 : exigée et pas encore activée → l'écran d'activation seul
    a_photo: bool = False  # la photo elle-même : GET /api/auth/photo
    a_signature: bool = False  # étape 12.7 ; l'image elle-même : GET /api/auth/signature
    theme: str = "auto"  # Réglages (étape 11.6)
    langue: str = LANGUE_DEFAUT  # Réglages (étape 11.7)
    rappels_actifs: bool = True  # Réglages (étape 11.12)
    fuseau: str = "Asia/Jerusalem"
    couleur: int | None = None  # Réglages (étape 12.12c) ; vide = couleur d'origine

    @computed_field
    @property
    def palette(self) -> dict[str, dict[str, str]] | None:
        """Couleurs du site pour la teinte choisie (clair et sombre), posées par l'interface dès la connexion."""
        return None if self.couleur is None else couleurs.palette(self.couleur)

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


class FermetureIn(BaseModel):
    """Fermer son compte (18.7h) : le mot de passe, et un code de double authentification s'il est activé."""
    password: str = Field(min_length=1, max_length=128)
    code: str | None = Field(default=None, max_length=20)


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


class PhotoOut(BaseModel):
    photo: str  # « data:image/jpeg;base64,... » : affichable directement (la CSP autorise les images data:)


class SignatureOut(BaseModel):
    signature: str  # « data:image/png;base64,... » (étape 12.7)


class CleAudioOut(BaseModel):
    cle: str  # 32 octets en base64 : clé AES-GCM de l'audio gardé sur le poste (étape 14.3b2)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


def tz_valide(numero: str) -> bool:
    """Carte d'identité israélienne (ת״ז) : 9 chiffres (zéros de tête souvent omis), le dernier est un chiffre de
    contrôle : chiffres multipliés tour à tour par 1 et 2, chiffres des produits additionnés, total multiple de 10."""
    if not re.fullmatch(r"\d{1,9}", numero) or not int(numero):
        return False
    total = sum(sum(divmod(int(c) * (1 + i % 2), 10)) for i, c in enumerate(numero.zfill(9)))
    return total % 10 == 0


CAISSES_MALADIE = ("clalit", "maccabi", "meuhedet", "leumit")  # les 4 קופות חולים


class PatientIn(BaseModel):
    """Dossier patient PERMANENT (étape 7.2) : identité et informations médicales durables. La consultation, elle,
    ne garde que ce qui concerne le jour même."""
    nom: str = Field(min_length=1, max_length=100)
    prenom: str = Field(min_length=1, max_length=100)
    date_naissance: date | None = None
    sexe: Literal["F", "M"] | None = None
    numero_identite: str | None = None  # ת״ז (12.9) : espaces et tirets acceptés, complété à 9 chiffres, vérifié
    caisse_maladie: Literal[CAISSES_MALADIE] | None = None
    telephone: str | None = Field(default=None, max_length=40)  # enregistré au format international (11.5)
    telephone_pays: str | None = PAYS_TELEPHONE
    adresse: str | None = Field(default=None, max_length=300)
    allergies: str | None = Field(default=None, max_length=4000)
    antecedents: str | None = Field(default=None, max_length=4000)
    traitements_fond: str | None = Field(default=None, max_length=4000)
    poids_kg: float | None = Field(default=None, gt=0, le=500)
    taille_cm: float | None = Field(default=None, ge=20, le=260)
    groupe_sanguin: Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"] | None = None
    medecin_traitant: str | None = Field(default=None, max_length=200)
    # Messages au patient (étape 11.11) : accord recueilli auprès de lui ; langue de ses messages (vide = la mienne).
    sms_accepte: bool = False
    langue_messages: Literal[LANGUES] | None = None
    # Adresse e-mail et accord du patient pour les e-mails (16.5b), même règle que les SMS.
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
        # « Aujourd'hui » en Israël, pas sur l'horloge du serveur (UTC) : un bébé né après minuit n'est pas dans le futur.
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
        return v or None  # « » du formulaire = non renseignée

    # À la saisie seulement : PatientOut hérite de ce modèle, et un ancien numéro sans indicatif (avant 11.5) doit
    # rester lisible (signalé à vérifier), pas faire échouer l'ouverture du dossier.
    verifier_telephone: ClassVar[bool] = True

    @model_validator(mode="after")
    def _telephone_international(self):
        if self.verifier_telephone:
            self.telephone = telephone_international(self.telephone, self.telephone_pays)
        return self


class PatientResume(BaseModel):
    """Ligne du menu des patients : uniquement ce qui est affiché (minimisation des données). Le dossier
    complet (allergies, ת״ז...) n'est envoyé qu'à l'ouverture de la fiche."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    nom: str
    prenom: str
    date_naissance: date | None
    sexe: str | None


# Champs du dossier modifiables un par un (Jarvis, confirmation dans le chat) : pas l'identité (nom, prénom, ת״ז...).
CHAMPS_DOSSIER = ("allergies", "antecedents", "traitements_fond", "poids_kg", "taille_cm", "groupe_sanguin",
                  "medecin_traitant", "telephone", "adresse")


class DossierChampIn(BaseModel):
    """Un champ du dossier, après confirmation du médecin (validé avec les règles de PatientIn)."""
    champ: Literal[CHAMPS_DOSSIER]
    valeur: str | float | None = None


class PatientOut(PatientIn, _InfosTelephone):
    model_config = ConfigDict(from_attributes=True)
    verifier_telephone: ClassVar[bool] = False
    id: int
    created_at: datetime
    sms_accepte_le: datetime | None = None  # date de l'accord du patient (étape 11.11)
    email_accepte_le: datetime | None = None  # date de l'accord du patient pour les e-mails (16.5b)
    a_photo: bool = False  # photo sur la fiche (17.3e) ; l'image elle-même : GET /patients/{id}/photo


class ConsultationSummary(BaseModel):
    id: int
    created_at: datetime
    status: str
    source: str
    motif: str
    en_direct: bool = False  # écoute en direct pas terminée, en cours ou coupée (13.1c) : « Reprendre »
    a_relancer: bool = False  # écoute en direct dont la rédaction a échoué, audio gardé (13.1c2) : « Relancer »


class PatientDetail(PatientOut):
    consultations: list[ConsultationSummary]


class SuppressionOut(BaseModel):
    """« archive » : conservé (dossier médical) et restaurable ; « supprime » : effacé définitivement."""
    resultat: Literal["archive", "supprime"]


class PatientArchive(BaseModel):
    id: int
    nom: str
    prenom: str
    date_naissance: date | None
    archived_at: datetime
    consultations: int  # consultations validées ou brouillons conservés dans son dossier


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
    consentement: str = Field(max_length=210)  # nom complet écrit par le patient (vérifié : routers/consultations.py)


class ConsentementIn(BaseModel):
    """Nom complet écrit par le patient au démarrage de l'enregistrement (étape 11.4)."""
    consentement: str = Field(max_length=210)


class DirectIn(BaseModel):
    """Démarrage d'une consultation écoutée en direct (étape 13.1b) : nom écrit par le patient et PDF de consentement
    recueilli au clic « Démarrer »."""
    consentement: str = Field(max_length=210)
    consentement_id: int | None = None


class DirectFinIn(BaseModel):
    """« Terminer » : combien de paquets le navigateur a envoyés pour son dernier enregistreur (étape 13.1b2)."""
    segment: int = Field(ge=0)
    paquets: int = Field(ge=0, le=400)  # = flux.PAQUET_MAX (non importé : app.flux dépend de ce module via llm)


class NoteDirect(BaseModel):
    """Point important noté par l'IA pendant la consultation (étape 13.1d), appuyé sur une citation retrouvée."""
    categorie: str
    texte: str  # dans la langue du médecin
    citation: str  # mot pour mot, dans la langue parlée


class DirectEtat(BaseModel):
    """Écoute en direct pas encore rédigée (étape 13.1c) : de quoi reprendre au bon endroit après une coupure."""
    ouvert: bool  # enregistrement pas terminé : « Reprendre » ou « Terminer » ; fermé et en erreur : « Relancer »
    segment: int  # numéro du prochain enregistreur
    secondes: int  # audio déjà reçu (limite d'1 h)
    notes: list[NoteDirect] = []  # notes en direct (13.1d), dans l'ordre où elles ont été prises


class PaquetOut(BaseModel):
    recu: bool  # False : paquet déjà reçu (renvoi du navigateur), ignoré
    notes: list[NoteDirect] = []  # notes en direct à jour (13.1d) : le navigateur n'a rien d'autre à demander


class ComplementIn(BaseModel):
    """Information apprise après la consultation (résultat d'examen, appel du patient...), ajoutée sans réécrire le
    compte-rendu validé."""
    model_config = ConfigDict(str_strip_whitespace=True)
    texte: str = Field(min_length=1, max_length=4000)


class Complement(BaseModel):
    date: datetime
    texte: str


class VersionConsultation(BaseModel):
    """Version remplacée d'une consultation validée (étape 12.5) : gardée telle quelle, jamais modifiée."""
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
    consentement_id: int | None = None  # PDF de consentement (étape 11.4) : GET /api/fichiers/{id}
    langue_source: str | None = None  # langue parlée pendant la consultation (étape 11.9)
    # Réponse de la validation seulement (13.1f2b) : poids / taille du dossier remplacés par ceux mesurés ce jour.
    dossier_mis_a_jour: list[MesureChangee] = Field(default_factory=list)
    model: str
    prompt_version: str

    modifiee_le: datetime | None = None  # dernière correction après validation (étape 12.5)
    versions: list[VersionConsultation] = Field(default_factory=list)  # versions remplacées, la plus ancienne d'abord
    direct: DirectEtat | None = None  # écoute en direct pas encore rédigée (étape 13.1c)

    @field_validator("warnings", "complements", "versions", mode="before")
    @classmethod
    def _none_to_empty(cls, v):
        """Colonnes nullables en base : None doit devenir [] (sinon erreur 500 à la sérialisation)."""
        return [] if v is None else v


class ConsultationUpdate(BaseModel):
    compte_rendu: CompteRenduOut  # un ancien brouillon garde son champ « antécédents »
    ordonnance: Ordonnance
    # Notes écrites par le médecin d'une consultation SANS enregistrement (étape 12.4) ; refusées pour une consultation
    # enregistrée, dont la transcription est ce qui a été dit.
    transcription: str | None = Field(default=None, max_length=TRANSCRIPTION_MAX)


class ModificationIn(BaseModel):
    """Correction d'une consultation VALIDÉE (étape 12.5) : la version actuelle part dans l'historique."""
    compte_rendu: CompteRenduOut
    ordonnance: Ordonnance
    transcription: str | None = Field(default=None, max_length=TRANSCRIPTION_MAX)  # None = inchangée
    raison: str | None = Field(default=None, max_length=300)  # « l'IA a mal entendu le médicament »


# ---------- Agenda (phase 9) ----------
class RdvIn(BaseModel):
    """Un rendez-vous : un patient du cabinet OU une personne sans dossier (nom libre), jamais les deux.
    Une heure sans fuseau (envoyée par le navigateur) est une heure de Paris."""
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
    debut: datetime  # dans le fuseau du médecin, avec le décalage (+02:00 / +03:00 en Israël)
    fin: datetime
    duree_minutes: int
    patient_id: int | None
    patient: str  # « Jean DUPONT » ou le nom libre
    motif: str | None
    # Pris par le patient sur la page publique (16.7c) : ses coordonnées, pour le joindre ou lui créer un dossier.
    en_ligne: bool = False
    contact_telephone: str | None = None  # forme lisible (« +972 54-412-3456 »)
    contact_telephone_e164: str | None = None
    contact_telephone_infos: dict | None = None  # pour pré-remplir le dossier (même forme que PatientOut)
    contact_email: str | None = None
    nouveau: bool = False  # en ligne et pas encore vu par le médecin (19.5)


class ExportOut(BaseModel):
    """Export du cabinet (19.7) : où il en est ; `expire_le` = fin du téléchargement possible (pret)."""
    id: int
    statut: Literal["en_cours", "pret", "erreur", "expire"]
    fait: int
    total: int
    created_at: datetime
    expire_le: datetime | None = None


class ProchainsOut(BaseModel):
    """Accueil : les rendez-vous restants aujourd'hui, sinon ceux du prochain jour qui en a."""
    jour: date | None
    libelle: str | None  # « Aujourd'hui », « Demain », « Lundi 19 octobre »
    rendez_vous: list[RdvOut]


# ---------- Tâches (étape 10.9) ----------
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
    """Fichier du dossier patient, sans son contenu (téléchargé à part : GET /api/fichiers/{id})."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    categorie: str  # « consentement » | « document »
    consultation_id: int | None  # consultation concernée (PDF de consentement)
    nom: str
    taille: int  # octets
    created_at: datetime


# ---------- Documents médicaux reçus (étape 11.10) ----------
TYPES_DOCUMENT = ("biologie", "imagerie", "courrier", "autre")
RESULTATS_MAX = 200  # valeurs par document (un bilan complet en compte rarement plus de 60)


class ResultatDocument(BaseModel):
    """Une valeur mesurée, recopiée telle qu'écrite dans le document (même langue, même virgule)."""
    nom: str = Field(max_length=200)  # « Hémoglobine »
    valeur: str = Field(max_length=100)  # « 13,5 »
    unite: str = Field("", max_length=50)  # « g/dL »
    normes: str = Field("", max_length=100)  # « 13,0 - 17,0 » ; vide si le document n'en donne pas
    ligne: str = Field("", max_length=500)  # la ligne du document, recopiée : preuve vérifiée par documents.verifier


class AnalyseDocument(BaseModel):
    """Contenu d'un document reçu : proposé par l'IA, corrigé puis validé par le médecin. Valeurs, normes et
    conclusion telles qu'écrites ; titre et résumé dans la langue du médecin."""
    type_document: Literal[TYPES_DOCUMENT] = "autre"
    titre: str = Field("", max_length=200)  # « Bilan sanguin », « Radiographie du thorax »
    date_document: date | None = None  # examen, prélèvement ou courrier
    emetteur: str = Field("", max_length=200)  # laboratoire, hôpital, médecin
    patient_nom: str = Field("", max_length=200)  # nom écrit sur le document (comparé au dossier)
    resultats: list[ResultatDocument] = Field(default_factory=list, max_length=RESULTATS_MAX)
    conclusion: str = Field("", max_length=4000)  # conclusion du document, mot pour mot
    resume: str = Field("", max_length=2000)
    langue_document: str | None = Field(None, pattern=r"^[a-z]{2,3}$")

    @field_validator("date_document", mode="before")
    @classmethod
    def _date_vide(cls, v):
        """Champ date vidé dans le formulaire : « » = pas de date."""
        return None if v == "" else v


class PatientProbable(BaseModel):
    """Patient dont le nom figure sur un PDF joint dans le chat de Jarvis (étape 11.10b)."""
    id: int
    nom: str  # « Jean DUPONT »


class DocumentOut(BaseModel):
    """Document reçu, sans le PDF (ouvert à part : GET /api/fichiers/{id})."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    patient_id: int
    nom: str  # nom du fichier
    taille: int
    created_at: datetime
    statut: str  # « a_relire » | « valide »
    valide_le: datetime | None
    analyse: AnalyseDocument
    alertes: list[str] = Field(default_factory=list)  # contrôles faits au dépôt, dans la langue du médecin

    @field_validator("analyse", mode="before")
    @classmethod
    def _analyse_vide(cls, v):
        return {} if v is None else v

    @field_validator("alertes", mode="before")
    @classmethod
    def _aucune_alerte(cls, v):
        return [] if v is None else v


class MessageOut(BaseModel):
    """SMS envoyé (ou simulé) à un patient (étape 11.11)."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    type: str  # « rappel_rdv » | « resultats »
    statut: str  # « simule » | « envoye » | « echec »
    segments: int
    texte: str
    destinataire: str
    created_at: datetime
    document_id: int | None = None  # document reçu dont il annonce les résultats (étape 11.13)

    @field_validator("destinataire")
    @classmethod
    def _lisible(cls, v: str) -> str:
        return telephones.affiche(v)


class ResultatsApercuIn(BaseModel):
    """Message après des résultats (étape 11.13) : l'appréciation et le conseil viennent du MÉDECIN."""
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
    langue: str  # langue des messages du patient
    segments: int  # SMS facturés
    envoi_possible: bool
    raison: str | None = None  # pourquoi l'envoi sera refusé (pas d'accord, numéro fixe...)


class ResultatsEnvoiIn(BaseModel):
    texte: str = Field(min_length=1, max_length=1000)  # relu, éventuellement modifié par le médecin
    document_id: int | None = None


class TacheOut(BaseModel):
    id: int
    texte: str
    echeance: date
    patient_id: int | None
    patient: str | None  # « Jean DUPONT »
    faite: bool
    en_retard: bool  # à faire, échéance passée
    libelle: str  # « Aujourd'hui », « Demain », « Vendredi 16 octobre »


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    action: str
    entity: str
    entity_id: int | None
    created_at: datetime


# ---------- Espace « Archives » (étape 12.13) : tout se lit, rien ne s'y écrit ----------

class ConsultationArchiveResume(ConsultationSummary):
    archivee: bool  # archivée à part (elle reste aux archives si le patient est restauré)


class FichierArchive(FichierOut):
    titre: str | None = None  # document reçu : titre lu dans le PDF ; consentement : rien
    statut: str | None = None  # document reçu : « a_relire » | « valide »


class PatientArchiveDetail(PatientOut):
    archived_at: datetime
    consultations: list[ConsultationArchiveResume]
    fichiers: list[FichierArchive]


class ConsultationArchiveDetail(ConsultationOut):
    archived_at: datetime | None  # vide : archivée avec son patient, pas à part
    patient: str
    patient_archive: bool


# ---------- Boîte MedScribe du médecin (étape 16.5d) ----------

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
    fichier_id: int | None  # « document reçu » où elle a été versée (vide : pas encore)


class CourrielResume(BaseModel):
    """Ligne de la boîte : l'objet et un extrait, jamais le message entier."""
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
    envoi: str | None  # envoyé (16.5e1) : « simule » | « envoye » | « echec » ; vide pour un e-mail reçu
    genre: str | None = None  # envoyé : « reponse » | « confirmation_rdv » | « rappel_rdv » | « document »


class CourrielDetail(CourrielResume):
    texte: str
    pieces: list[PieceCourrielOut]
    patients_possibles: list[PatientCourriel]  # patients du médecin qui ont l'adresse de l'expéditeur vérifié
    reponses: list[CourrielResume]
    reponse_a_id: int | None


class ListeCourriels(BaseModel):
    courriels: list[CourrielResume]
    total: int
    compteurs: dict[str, int]  # non_lus, inconnus, indesirables


class RattacherIn(BaseModel):
    patient_id: int | None = None  # vide : détacher


class EnvoiOut(BaseModel):
    """Un e-mail envoyé par la boîte du médecin (16.5e) : « simule » | « envoye » | « echec »."""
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
