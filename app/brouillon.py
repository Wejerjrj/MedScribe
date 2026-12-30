"""Filling a consultation with the AI's result: shared by the text route and the audio worker.

One single place, so that both paths produce exactly the same draft and the same warnings.
"""

from datetime import UTC, datetime, timedelta

from app import llm
from app.config import get_settings
from app.database import en_utc
from app.i18n import langue_courante, t
from app.models import Consultation
from app.schemas import Extraction

MODEL_MAX_LEN = 60  # size of the consultations.model column


def expirer_si_bloquee(c: Consultation) -> bool:
    """An audio analysis "in progress" for too long (worker stopped, task lost): it is marked as failed so that the doctor
    does not wait for it forever. A recent analysis is never touched: the worker, a separate process, may still be
    working on it. Returns True if the consultation has just expired (the caller commits)."""
    if c.status != "processing":
        return False
    # Live listening (13.1b): the delay runs from the last chunk received, not from the start of the consultation.
    depuis = c.flux.mis_a_jour if c.flux is not None else c.created_at
    depuis = en_utc(depuis)
    if datetime.now(UTC) - depuis < timedelta(minutes=get_settings().audio_processing_timeout_minutes):
        return False
    c.status = "error"
    # Live listening (13.1c): nothing is erased; a cut never resumed → resume or finish; writing lost (worker stopped) →
    # start it again. Never "delete and start over".
    cle = ("serveur.analyse_expiree" if c.flux is None
           else "serveur.direct_relancer" if c.flux.termine else "serveur.direct_interrompu")
    c.warnings = [t(cle)]
    return True


def remplir_brouillon(c: Consultation, ex: Extraction, dossier: str | None, langue: str = "fr") -> None:
    """Copies the AI's result into the consultation (a draft to review) and computes the warnings shown in the margin, in
    the doctor's language (`langue`, step 11.9): they are stored as they are with the consultation. Drugs checked
    against the Israeli registry (steps 12.10 and 13.5a)."""
    c.transcription = ex.transcription
    c.compte_rendu = ex.compte_rendu.model_dump()
    c.ordonnance = ex.ordonnance.model_dump()
    c.langue_source = ex.langue_source

    jeton = langue_courante.set(langue)
    try:
        warnings = llm.check_grounding(ex)
        # Pharmacological check: the prescription compared with the record (allergies, history, long-term treatments).
        alerte = llm.pharmaco.audit_pharmacologique(c.ordonnance, dossier or "", langue)
    finally:
        langue_courante.reset(jeton)
    if alerte:
        warnings.insert(0, alerte)  # the vital warning is shown at the very top
    c.warnings = warnings

    c.model = llm.model_name(ex)[:MODEL_MAX_LEN]
    c.prompt_version = llm.PROMPT_VERSION
    c.status = "draft"
