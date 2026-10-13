"""Remplissage d'une consultation avec le résultat de l'IA : commun à la route texte et au worker audio.

Un seul endroit, pour que les deux chemins produisent exactement le même brouillon et les mêmes alertes.
"""

from datetime import UTC, datetime, timedelta

from app import llm
from app.config import get_settings
from app.models import Consultation
from app.schemas import Extraction

MODEL_MAX_LEN = 60  # taille de la colonne consultations.model


def expirer_si_bloquee(c: Consultation) -> bool:
    """Analyse audio « en cours » depuis trop longtemps (worker arrêté, tâche perdue) : on la passe en erreur pour que
    le médecin ne l'attende pas indéfiniment. Une analyse récente n'est jamais touchée : le worker, processus séparé,
    la traite peut-être encore. Renvoie True si la consultation vient d'expirer (le commit est fait par l'appelant)."""
    if c.status != "processing":
        return False
    cree = c.created_at if c.created_at.tzinfo else c.created_at.replace(tzinfo=UTC)  # SQLite rend des dates naïves
    if datetime.now(UTC) - cree < timedelta(minutes=get_settings().audio_processing_timeout_minutes):
        return False
    c.status = "error"
    c.warnings = ["L'analyse audio n'a pas abouti dans le délai prévu : supprimez cette consultation et recommencez."]
    return True


def remplir_brouillon(c: Consultation, ex: Extraction, dossier: str | None) -> None:
    """Copie le résultat de l'IA dans la consultation (brouillon à relire) et calcule les alertes affichées en marge."""
    c.transcription = ex.transcription
    c.compte_rendu = ex.compte_rendu.model_dump()
    c.ordonnance = ex.ordonnance.model_dump()

    warnings = llm.check_grounding(ex)
    # Audit pharmacologique : la prescription comparée au dossier (allergies, antécédents, traitements de fond).
    alerte = llm.audit_pharmacologique(c.ordonnance, dossier or "")
    if alerte:
        warnings.insert(0, alerte)  # l'alerte vitale s'affiche tout en haut
    c.warnings = warnings

    c.model = llm.model_name(ex)[:MODEL_MAX_LEN]
    c.prompt_version = llm.PROMPT_VERSION
    c.status = "draft"
