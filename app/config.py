"""Application settings, read from the environment (`.env`) and validated at start-up: an invalid encryption key, an old
key equal to the current one or a secret that is too short stops the server. `get_settings()` caches them; `FUSEAU` =
Israel time, the default everywhere."""

import base64
from functools import lru_cache
from typing import Literal
from zoneinfo import ZoneInfo

from cryptography.fernet import Fernet
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Israel time (13.5b, product designed for Israel only): date of the day on documents ("Done in ..., on ..."), calendar,
# Jarvis and Zikaron when the browser does not send its time zone.
FUSEAU = ZoneInfo("Asia/Jerusalem")


class Settings(BaseSettings):
    """12-factor configuration: everything comes from the environment (or the .env file)."""

    # hide_input_in_errors (14.3f): a setting refused at start-up never writes its value (key, secret) to the log.
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    database_url: str = "sqlite:///./medscribe.db"
    redis_url: str = "redis://localhost:6379/0"
    
    secret_key: str = Field(min_length=32)
    # Key of the health data encrypted in the database (app/crypto.py): encrypts everything that is written. Step 14.3f: to
    # change it without losing anything, the old one moves to ENCRYPTION_OLD_KEYS (read-only, comma-separated) for the time
    # of `python -m app.rotation_cles` (docs/security/keys_en.md).
    encryption_key: str
    encryption_old_keys: str = ""
    # Sliding session: a short token, renewed by the front end as long as the doctor is active (/api/auth/refresh). Without
    # activity, the session dies after access_token_minutes at the latest, even if the front end is bypassed.
    access_token_minutes: int = 20
    # The front end closes the session after this delay without keyboard/mouse (screen left open in the practice).
    session_idle_minutes: int = 15
    # Maximum length of a session since login, even if renewed all the time (step 14.3e: one working day; choice made during
    # the owner's absence on 24/10, to be confirmed). Then a new login.
    session_max_heures: int = Field(default=12, ge=1)
    # Interactive API documentation (/docs, /redoc, /openapi.json): closed by default (14.3e), it describes every route to
    # anyone; DOCS_API=true in development only.
    docs_api: bool = False
    # Account lockout after N wrong passwords in a row, for M minutes.
    login_max_attempts: int = 5
    login_lock_minutes: int = 15

    # Sending e-mails (forgotten password). Every provider offers SMTP: Brevo, Mailjet, Amazon SES, OVH...
    smtp_host: str | None = None  # empty = no e-mail sent
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_starttls: bool = True
    smtp_from: str = "MedScribe <no-reply@medscribe.local>"
    app_base_url: str = "http://localhost:8000"  # public address, for the links sent by e-mail
    password_reset_minutes: int = 30

    # Text messages to patients (step 11.11, app/sms.py). "simulation": nothing is sent (the only mode while no provider is
    # connected; Brevo recommended, the same account as the e-mails).
    sms_backend: Literal["simulation"] = "simulation"
    sms_expediteur: str = Field(default="MedScribe", min_length=1, max_length=11)  # displayed name (standard: 11 characters)
    sms_max_par_jour: int = Field(default=200, ge=1)  # per doctor, over a sliding 24 hours

    # The doctor's MedScribe mailbox (step 16.5c, app/courriels.py, docs/mailbox_study.md). "simulation": nothing comes in
    # from outside (entry point closed); "webhook": the provider (or its adapter) sends each received e-mail, signed with
    # COURRIEL_SECRET (HMAC-SHA256 + timestamp); "ses" (16.5h, app/ses_reception.py): Amazon SES stores each e-mail in the S3
    # bucket `ses_seau` and notifies through an SNS notification signed by AWS (topic `ses_sns_rubrique`); same access keys
    # as for sending, region `ses_region`, `ses_prefixe` = start of the object names.
    courriel_backend: Literal["simulation", "webhook", "ses"] = "simulation"
    courriel_secret: str | None = None
    ses_sns_rubrique: str | None = Field(default=None, pattern=r"^arn:aws:sns:[a-z0-9-]+:\d{12}:[A-Za-z0-9_-]{1,256}$")
    ses_seau: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$")  # sans point (HTTPS)
    ses_prefixe: str = Field(default="", pattern=r"^([A-Za-z0-9_-]+/)*$", max_length=200)
    messagerie_domaine: str = "messagerie.medscribe.local"  # subdomain of the doctors' addresses (MX at the provider)
    # Notifications on the doctor's devices (step 18.7g, app/push.py). Empty: turned off. P-256 private key in base64url (32
    # bytes): `python -m app.push` generates one. Contact given to the notification services (RFC 8292).
    vapid_cle_privee: str | None = None
    vapid_contact: str = Field(default="mailto:admin@medscribe.local", pattern=r"^(mailto:|https://)\S+$")

    courriel_max_mb: int = Field(default=25, ge=1)  # whole notification (base64 attachments included)
    courriels_par_expediteur_heure: int = Field(default=20, ge=1)  # per doctor
    courriels_par_jour: int = Field(default=500, ge=1)  # per doctor, over a sliding 24 hours
    # E-mails not attached to a patient, and spam, erased after these periods (to be approved by the lawyer, 16.5a §5).
    courriels_inconnus_jours: int = Field(default=90, ge=1)
    courriels_indesirables_jours: int = Field(default=30, ge=1)
    # Sending from the doctor's mailbox (step 16.5e1, `courriels.envoyer`): "simulation" (nothing goes out), "smtp" (SMTP_*
    # settings above) or "ses" (Amazon SES API: in Tel Aviv, SES has no SMTP). The addresses' domain must be verified at the
    # provider (SPF, DKIM, DMARC: ✋ 16.5h).
    courriel_envoi: Literal["simulation", "smtp", "ses"] = "simulation"
    ses_region: str = Field(default="il-central-1", pattern=r"^[a-z]{2}(-[a-z]+)+-\d$")
    ses_access_key_id: str | None = None
    ses_secret_access_key: str | None = None
    courriels_envoyes_par_jour: int = Field(default=200, ge=1)  # per doctor, over a sliding 24 hours
    courriels_envoyes_par_destinataire: int = Field(default=10, ge=1)  # per doctor and per address, over 24 hours
    # Patient space (step 17.9, app/espace_patient.py): OFF until the lawyer has answered (the demo turns it on). The patient
    # logs in with their Israeli ID and a code received by text message or e-mail; a short session, separate from the
    # doctor's.
    espace_patient: bool = False
    patient_session_minutes: int = Field(default=30, ge=5, le=240)  # without activity (renewed at every screen)
    patient_session_max_heures: int = Field(default=8, ge=1, le=24)  # depuis la connexion, renouvellements compris
    patient_code_minutes: int = Field(default=10, ge=2, le=30)
    patient_code_essais: int = Field(default=5, ge=3, le=10)  # par code
    patient_codes_par_heure: int = Field(default=5, ge=1, le=20)
    patient_echecs_max: int = Field(default=15, ge=5, le=100)  # wrong attempts since the last login: access blocked
    # The patient's requests to their doctor (17.9b): per 24 h, and in total as long as the doctor has not handled the older
    # ones.
    patient_demandes_par_jour: int = Field(default=5, ge=1, le=50)
    patient_demandes_ouvertes_max: int = Field(default=20, ge=1, le=200)
    # The patient's Jarvis (17.9c): questions per day, model (empty = ANTHROPIC_MODEL; trials: claude-haiku-5-5).
    patient_questions_par_jour: int = Field(default=40, ge=1)
    patient_model: str | None = None
    patient_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    # Account closing (18.7h): days during which the account can be reopened (nothing is erased automatically).
    compte_grace_jours: int = Field(default=30, ge=1, le=365)
    # PDF to the patient through a secure link (16.5e3, app/liens.py; the owner's choice of 25/10): life of the link and
    # number of wrong Israeli IDs before it is blocked.
    lien_document_jours: int = Field(default=14, ge=1, le=90)
    lien_document_essais: int = Field(default=5, ge=1, le=10)

    # "anthropic" = the Claude API, very fast and reliable; "stub" = simulated AI for the demo and tests.
    llm_backend: Literal["anthropic", "stub"] = "anthropic"

    # Anthropic API. The model can be changed without touching the code (e.g. claude-sonnet-5-5, cheaper).
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-opus-5-5"
    # Live notes during the consultation (step 13.1d, app/notes.py). The owner's choice (18/10): for production, the best
    # model (Opus 5.5 until the lawyer has decided on Fable 5.1's 30-day retention, 14.5); for trials, claude-haiku-5-5 in
    # the .env (~$0.015 an hour). One call every ~2 min 30 s.
    notes_direct: bool = True
    notes_model: str = "claude-opus-5-5"
    notes_effort: Literal["low", "medium", "high", "xhigh", "max"] = "high"
    notes_intervalle_s: int = Field(default=150, ge=0)

    # Local AI: transcription (faster-whisper)
    # Two models (the owner's choice, 13.1f1d / 13.1f1e2): turbo for everything that is not Hebrew, ivrit.ai (the best in
    # Hebrew, unusable in Arabic and English) for Hebrew passages; empty = the general model for everything. MIT / Apache-2.0
    # licences; ~1.5 GB each, downloaded on first launch.
    whisper_model: str = "deepdml/faster-whisper-large-v3-turbo-ct2"
    whisper_model_hebreu: str = "ivrit-ai/whisper-large-v3-turbo-ct2"
    # Language of each passage of live listening (13.1f1e1): a small fast model (turbo: 12 s per passage).
    whisper_model_langue: str = "Systran/faster-whisper-base"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    # CPU cores per computation (0 = faster-whisper's default, 4): 8 ≈ 15% faster for turbo (13.1f1d).
    whisper_cpu_threads: int = Field(default=8, ge=0)
    whisper_language: str = ""
    whisper_initial_prompt: str = ""

    max_audio_mb: int = 25
    # Live listening (step 13.1b): a chunk sent every ~30 s (~110 KB at 32 kbit/s, ~450 KB at the browsers' default bitrate);
    # total received per consultation (1 h ≈ 13 MB at 32 kbit/s, ≈ 54 MB at the default bitrate).
    flux_paquet_max_mb: int = 2
    flux_max_mb: int = 100
    # Files of the patient record (consent PDFs, received reports and results), encrypted in the database.
    max_fichier_mb: int = 20
    # Folder of the audio files waiting for analysis, shared between the API and the worker (Docker volume).
    # Empty = the system's temporary folder (enough when the API and the worker run on the same machine).
    audio_tmp_dir: str | None = None
    # Step 19.7: folder of the practice exports (encrypted ZIP, built by the worker, read by the API: shared Docker volume)
    # and how long the doctor can download it before it is erased. Empty = temporary folder.
    export_dir: str | None = None
    export_heures: int = 24
    # Step 13.8c: folder where the worker writes the updated Israeli drug list every week, read by the API (shared Docker
    # volume). Empty = no automatic update: the list shipped with the application.
    medicaments_maj_dir: str | None = None
    # Beyond this, an audio analysis still "in progress" is considered lost (worker stopped) and marked as failed.
    audio_processing_timeout_minutes: int = 60
    # Development / demo on a single computer, without Redis or a worker: the audio is transcribed directly in the API (the
    # request waits for the analysis to finish). In production, leave it false and run the Celery worker.
    audio_traitement_local: bool = False
    # Step 14.4a: retention period of the access log (✋ to confirm with the lawyer), then erasure.
    audit_conservation_ans: int = 7
    # Step 14.4c: folder of the encrypted database backups (another disk / another server than the database) and number of
    # copies kept. Empty = no automatic backup.
    backup_dir: str | None = None
    backup_keep: int = 14
    # Step 14.6: address that receives the security alerts (JSON message without medical data; Slack, Teams, ntfy...).
    alert_webhook_url: str | None = None
    # Step 14.3e2: two-factor authentication mandatory for a real account (the demo is exempt): without it, the account can
    # only turn it on. Turned off only in the tests.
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
        """The patient space answers: setting turned on, or the demo (fictitious data)."""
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
        """Current key first (it encrypts), then the old ones (they are only used to read)."""
        return [self.encryption_key, *_liste(self.encryption_old_keys)]


def _liste(cles: str) -> list[str]:
    return [c.strip() for c in cles.split(",") if c.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()