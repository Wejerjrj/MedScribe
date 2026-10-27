"""Réglages de l'application, lus dans l'environnement (`.env`) et validés au démarrage : une clé de
chiffrement invalide, une ancienne clé égale à l'actuelle ou un secret trop court arrêtent le serveur. `get_settings()`
les garde en cache ; `FUSEAU` = heure d'Israël, par défaut partout."""

import base64
from functools import lru_cache
from typing import Literal
from zoneinfo import ZoneInfo

from cryptography.fernet import Fernet
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Heure d'Israël (13.5b, produit vendu en Israël seulement) : date du jour des documents (« Fait à ..., le ... »),
# agenda, Jarvis et Zikaron quand le navigateur n'envoie pas son fuseau.
FUSEAU = ZoneInfo("Asia/Jerusalem")


class Settings(BaseSettings):
    """Configuration 12-factor : tout vient de l'environnement (ou du .env)."""

    # hide_input_in_errors (14.3f) : un réglage refusé au démarrage n'écrit jamais sa valeur (clé, secret) au journal.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    database_url: str = "sqlite:///./medscribe.db"
    redis_url: str = "redis://localhost:6379/0"
    
    secret_key: str = Field(min_length=32)
    # Clé des données de santé chiffrées en base (app/crypto.py) : chiffre tout ce qui s'écrit. Étape 14.3f :
    # pour la changer sans rien perdre, l'ancienne passe dans ENCRYPTION_OLD_KEYS (lecture seule, séparées par des
    # virgules) le temps de `python -m app.rotation_cles` (docs/securite/cles_fr.md).
    encryption_key: str
    encryption_old_keys: str = ""
    # Session glissante : jeton court, renouvelé par le front tant que le médecin est actif (/api/auth/refresh).
    # Sans activité, la session meurt au plus tard après access_token_minutes, même si le front est contourné.
    access_token_minutes: int = 20
    # Le front ferme la session après ce délai sans clavier/souris (écran laissé ouvert dans le cabinet).
    session_idle_minutes: int = 15
    # Durée maximale d'une session depuis la connexion, même renouvelée sans cesse (étape 14.3e : une journée de
    # travail ; choix fait pendant l'absence du propriétaire le 24/10, à confirmer). Puis nouvelle connexion.
    session_max_heures: int = Field(default=12, ge=1)
    # Documentation interactive de l'API (/docs, /redoc, /openapi.json) : fermée par défaut (14.3e), elle décrit
    # toutes les routes à n'importe qui ; DOCS_API=true en développement seulement.
    docs_api: bool = False
    # Verrouillage du compte après N mots de passe faux d'affilée, pendant M minutes.
    login_max_attempts: int = 5
    login_lock_minutes: int = 15

    # Envoi d'e-mails (mot de passe oublié). Tous les services proposent SMTP : Brevo, Mailjet, Amazon SES, OVH...
    smtp_host: str | None = None  # vide = aucun e-mail envoyé
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_starttls: bool = True
    smtp_from: str = "MedScribe <no-reply@medscribe.local>"
    app_base_url: str = "http://localhost:8000"  # adresse publique, pour les liens envoyés par e-mail
    password_reset_minutes: int = 30

    # SMS aux patients (étape 11.11, app/sms.py). « simulation » : rien n'est envoyé (seul mode tant qu'aucun
    # fournisseur n'est branché ; Brevo recommandé, le même compte que les e-mails).
    sms_backend: Literal["simulation"] = "simulation"
    sms_expediteur: str = Field(default="MedScribe", min_length=1, max_length=11)  # nom affiché (norme : 11 car.)
    sms_max_par_jour: int = Field(default=200, ge=1)  # par médecin, sur 24 heures glissantes

    # Boîte MedScribe du médecin (étape 16.5c, app/courriels.py, docs/etude_messagerie.md). « simulation » : rien n'arrive
    # de l'extérieur (point d'entrée fermé) ; « webhook » : le fournisseur (ou son adaptateur) envoie chaque e-mail reçu,
    # signé avec COURRIEL_SECRET (HMAC-SHA256 + horodatage) ; « ses » (16.5h, app/ses_reception.py) : Amazon SES range
    # chaque e-mail dans le seau S3 `ses_seau` et prévient par une notification SNS signée par AWS (rubrique
    # `ses_sns_rubrique`) ; mêmes clés d'accès que l'envoi, région `ses_region`, `ses_prefixe` = début des noms d'objets.
    courriel_backend: Literal["simulation", "webhook", "ses"] = "simulation"
    courriel_secret: str | None = None
    ses_sns_rubrique: str | None = Field(default=None, pattern=r"^arn:aws:sns:[a-z0-9-]+:\d{12}:[A-Za-z0-9_-]{1,256}$")
    ses_seau: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$")  # sans point (HTTPS)
    ses_prefixe: str = Field(default="", pattern=r"^([A-Za-z0-9_-]+/)*$", max_length=200)
    messagerie_domaine: str = "messagerie.medscribe.local"  # sous-domaine des adresses des médecins (MX chez le fournisseur)
    # Notifications sur les appareils du médecin (étape 18.7g, app/push.py). Vide : coupées. Clé privée P-256 en
    # base64url (32 octets) : `python -m app.push` en tire une. Contact donné aux services de notification (RFC 8292).
    vapid_cle_privee: str | None = None
    vapid_contact: str = Field(default="mailto:admin@medscribe.local", pattern=r"^(mailto:|https://)\S+$")

    courriel_max_mb: int = Field(default=25, ge=1)  # notification entière (pièces jointes en base64 comprises)
    courriels_par_expediteur_heure: int = Field(default=20, ge=1)  # par médecin
    courriels_par_jour: int = Field(default=500, ge=1)  # par médecin, sur 24 heures glissantes
    # E-mails non rattachés à un patient et pourriels effacés après ces durées (à faire valider par l'avocat, 16.5a §5).
    courriels_inconnus_jours: int = Field(default=90, ge=1)
    courriels_indesirables_jours: int = Field(default=30, ge=1)
    # Envoi depuis la boîte du médecin (étape 16.5e1, `courriels.envoyer`) : « simulation » (rien ne part), « smtp »
    # (réglages SMTP_* ci-dessus) ou « ses » (API d'Amazon SES : à Tel-Aviv, SES n'a pas de SMTP). Le domaine des
    # adresses doit être vérifié chez le fournisseur (SPF, DKIM, DMARC : ✋ 16.5h).
    courriel_envoi: Literal["simulation", "smtp", "ses"] = "simulation"
    ses_region: str = Field(default="il-central-1", pattern=r"^[a-z]{2}(-[a-z]+)+-\d$")
    ses_access_key_id: str | None = None
    ses_secret_access_key: str | None = None
    courriels_envoyes_par_jour: int = Field(default=200, ge=1)  # par médecin, sur 24 heures glissantes
    courriels_envoyes_par_destinataire: int = Field(default=10, ge=1)  # par médecin et par adresse, sur 24 heures
    # Espace patient (étape 17.9, app/espace_patient.py) : ÉTEINT tant que l'avocat n'a pas répondu (la démo l'allume).
    # Le patient se connecte avec son ת״ז et un code reçu par SMS ou e-mail ; session courte, séparée de celle du médecin.
    espace_patient: bool = False
    patient_session_minutes: int = Field(default=30, ge=5, le=240)  # sans activité (renouvelée à chaque écran)
    patient_session_max_heures: int = Field(default=8, ge=1, le=24)  # depuis la connexion, renouvellements compris
    patient_code_minutes: int = Field(default=10, ge=2, le=30)
    patient_code_essais: int = Field(default=5, ge=3, le=10)  # par code
    patient_codes_par_heure: int = Field(default=5, ge=1, le=20)
    patient_echecs_max: int = Field(default=15, ge=5, le=100)  # essais faux depuis la dernière connexion : accès bloqué
    # Demandes du patient à son médecin (17.9b) : par 24 h, et en tout tant que le médecin n'a pas traité les anciennes.
    patient_demandes_par_jour: int = Field(default=5, ge=1, le=50)
    patient_demandes_ouvertes_max: int = Field(default=20, ge=1, le=200)
    # Jarvis du patient (17.9c) : questions par jour, modèle (vide = ANTHROPIC_MODEL ; essais : claude-haiku-5-5).
    patient_questions_par_jour: int = Field(default=40, ge=1)
    patient_model: str | None = None
    patient_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    # Fermeture du compte (18.7h) : jours pendant lesquels le compte peut être rouvert (rien n'est effacé automatiquement).
    compte_grace_jours: int = Field(default=30, ge=1, le=365)
    # PDF au patient par lien sécurisé (16.5e3, app/liens.py ; choix du propriétaire du 25/10) : durée du lien et
    # nombre de ת״ז faux avant blocage.
    lien_document_jours: int = Field(default=14, ge=1, le=90)
    lien_document_essais: int = Field(default=5, ge=1, le=10)

    # "anthropic" = API Claude ultra-rapide et fiable ; "stub" = IA simulée pour démo/tests.
    llm_backend: Literal["anthropic", "stub"] = "anthropic"

    # API Anthropic. Le modèle se change sans toucher au code (ex. claude-sonnet-5-5, moins cher).
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-opus-5-5"
    # Notes en direct pendant la consultation (étape 13.1d, app/notes.py). Choix du propriétaire (18/10) : pour la
    # vente, le meilleur modèle (Opus 5.5 tant que l'avocat n'a pas tranché la rétention de 30 jours de Fable 5.1,
    # 14.5) ; pour les essais, claude-haiku-5-5 dans le .env (~0,015 $ par heure). Un appel toutes les ~2 min 30.
    notes_direct: bool = True
    notes_model: str = "claude-opus-5-5"
    notes_effort: Literal["low", "medium", "high", "xhigh", "max"] = "high"
    notes_intervalle_s: int = Field(default=150, ge=0)

    # IA locale : transcription (faster-whisper)
    # Deux modèles (choix du propriétaire, 13.1f1d / 13.1f1e2) : turbo pour tout ce qui n'est pas de l'hébreu,
    # ivrit.ai (le meilleur en hébreu, inutilisable en arabe et en anglais) pour les passages en hébreu ; vide =
    # le modèle général pour tout. Licences MIT / Apache-2.0 ; ~1,5 Go chacun, téléchargés au premier lancement.
    whisper_model: str = "deepdml/faster-whisper-large-v3-turbo-ct2"
    whisper_model_hebreu: str = "ivrit-ai/whisper-large-v3-turbo-ct2"
    # Langue de chaque passage de l'écoute en direct (13.1f1e1) : petit modèle rapide (turbo : 12 s par passage).
    whisper_model_langue: str = "Systran/faster-whisper-base"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    # Cœurs du processeur par calcul (0 = défaut de faster-whisper, 4) : 8 ≈ 15 % plus rapide pour turbo (13.1f1d).
    whisper_cpu_threads: int = Field(default=8, ge=0)
    whisper_language: str = ""
    whisper_initial_prompt: str = ""

    max_audio_mb: int = 25
    # Écoute en direct (étape 13.1b) : un paquet envoyé toutes les ~30 s (~110 Ko à 32 kbit/s, ~450 Ko au débit par
    # défaut des navigateurs) ; total reçu par consultation (1 h ≈ 13 Mo à 32 kbit/s, ≈ 54 Mo au débit par défaut).
    flux_paquet_max_mb: int = 2
    flux_max_mb: int = 100
    # Fichiers du dossier patient (PDF de consentement, comptes-rendus et résultats reçus), chiffrés en base.
    max_fichier_mb: int = 20
    # Dossier des fichiers audio en attente d'analyse, partagé entre l'API et le worker (volume Docker).
    # Vide = dossier temporaire du système (suffisant quand API et worker tournent sur la même machine).
    audio_tmp_dir: str | None = None
    # Étape 19.7 : dossier des exports du cabinet (ZIP chiffré, fabriqué par le worker, lu par l'API : volume Docker
    # partagé) et durée pendant laquelle le médecin peut le télécharger, avant effacement. Vide = dossier temporaire.
    export_dir: str | None = None
    export_heures: int = 24
    # Étape 13.8c : dossier où le worker écrit chaque semaine la liste israélienne des médicaments mise à jour, lu par
    # l'API (volume Docker partagé). Vide = pas de mise à jour automatique : la liste livrée avec l'application.
    medicaments_maj_dir: str | None = None
    # Au-delà, une analyse audio toujours « en cours » est considérée perdue (worker arrêté) et passée en erreur.
    audio_processing_timeout_minutes: int = 60
    # Développement / démo sur un seul poste, sans Redis ni worker : l'audio est transcrit directement dans l'API
    # (la requête attend la fin de l'analyse). En production, laisser à false et lancer le worker Celery.
    audio_traitement_local: bool = False
    # Étape 14.4a : durée de conservation du journal des accès (✋ à confirmer avec l'avocat), puis effacement.
    audit_conservation_ans: int = 7
    # Étape 14.4c : dossier des sauvegardes chiffrées de la base (autre disque / autre serveur que la base) et nombre
    # de copies gardées. Vide = pas de sauvegarde automatique.
    backup_dir: str | None = None
    backup_keep: int = 14
    # Étape 14.6 : adresse qui reçoit les alertes de sécurité (message JSON sans donnée médicale ; Slack, Teams, ntfy...).
    alert_webhook_url: str | None = None
    # Étape 14.3e2 : double authentification obligatoire pour un vrai compte (démo exemptée) : sans elle, le compte ne
    # peut que l'activer. Éteint seulement dans les tests.
    double_auth_obligatoire: bool = True
    allow_registration: bool = True
    demo_mode: bool = False
    demo_password: str = "demo-medscribe"
    rate_limit_enabled: bool = True

    @field_validator("encryption_key")
    @classmethod
    def _check_fernet_key(cls, v: str) -> str:
        try:
            Fernet(v.encode())
        except Exception as e:
            raise ValueError(
                "ENCRYPTION_KEY invalide. Générez-en une avec : "
                'python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'
            ) from e
        return v

    @field_validator("encryption_old_keys")
    @classmethod
    def _check_old_keys(cls, v: str, info) -> str:
        for cle in _liste(v):
            try:
                Fernet(cle.encode())
            except Exception as e:
                raise ValueError("ENCRYPTION_OLD_KEYS : une des anciennes clés est invalide.") from e
            if cle == info.data.get("encryption_key"):
                raise ValueError("ENCRYPTION_OLD_KEYS : la clé actuelle (ENCRYPTION_KEY) n'est pas une ancienne clé.")
        return v

    @field_validator("vapid_cle_privee")
    @classmethod
    def _cle_vapid(cls, v: str | None) -> str | None:
        if not v:
            return None
        try:
            brut = base64.urlsafe_b64decode(v + "=" * (-len(v) % 4))
        except ValueError as e:
            raise ValueError("VAPID_CLE_PRIVEE : base64url illisible (python -m app.push en tire une).") from e
        if len(brut) != 32:
            raise ValueError("VAPID_CLE_PRIVEE : 32 octets attendus (python -m app.push en tire une).")
        return v

    @property
    def espace_patient_actif(self) -> bool:
        """L'espace patient répond : réglage allumé, ou démo (données fictives)."""
        return self.espace_patient or self.demo_mode

    @model_validator(mode="after")
    def _secret_courriel(self):
        if self.courriel_backend == "webhook" and len(self.courriel_secret or "") < 32:
            raise ValueError("COURRIEL_SECRET : 32 caractères au moins quand COURRIEL_BACKEND=webhook.")
        if self.courriel_backend == "ses":
            if not (self.ses_access_key_id and self.ses_secret_access_key):
                raise ValueError("SES_ACCESS_KEY_ID et SES_SECRET_ACCESS_KEY sont requis quand COURRIEL_BACKEND=ses.")
            if not self.ses_sns_rubrique:
                raise ValueError("SES_SNS_RUBRIQUE est requis quand COURRIEL_BACKEND=ses.")
            if not self.ses_seau:
                raise ValueError("SES_SEAU est requis quand COURRIEL_BACKEND=ses.")
        if self.courriel_envoi == "smtp" and not self.smtp_host:
            raise ValueError("SMTP_HOST est requis quand COURRIEL_ENVOI=smtp.")
        if self.courriel_envoi == "ses" and not (self.ses_access_key_id and self.ses_secret_access_key):
            raise ValueError("SES_ACCESS_KEY_ID et SES_SECRET_ACCESS_KEY sont requis quand COURRIEL_ENVOI=ses.")
        return self

    def cles_chiffrement(self) -> list[str]:
        """Clé actuelle d'abord (elle chiffre), puis les anciennes (elles ne servent qu'à relire)."""
        return [self.encryption_key, *_liste(self.encryption_old_keys)]


def _liste(cles: str) -> list[str]:
    return [c.strip() for c in cles.split(",") if c.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()