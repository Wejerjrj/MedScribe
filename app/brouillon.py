"""Remplissage d'une consultation avec le résultat de l'IA : commun à la route texte et au worker audio.

Un seul endroit, pour que les deux chemins produisent exactement le même brouillon et les mêmes alertes.
"""

from datetime import UTC, datetime, timedelta

from app import llm
from app.config import get_settings
from app.i18n import langue_courante, t
from app.models import Consultation
from app.schemas import Extraction

MODEL_MAX_LEN = 60  # taille de la colonne consultations.model


def expirer_si_bloquee(c: Consultation) -> bool:
    """Analyse audio « en cours » depuis trop longtemps (worker arrêté, tâche perdue) : on la passe en erreur pour que
    le médecin ne l'attende pas indéfiniment. Une analyse récente n'est jamais touchée : le worker, processus séparé,
    la traite peut-être encore. Renvoie True si la consultation vient d'expirer (le commit est fait par l'appelant)."""
    if c.status != "processing":
        return False
    # Écoute en direct (13.1b) : le délai court depuis le dernier paquet reçu, pas depuis le début de la consultation.
    depuis = c.flux.mis_a_jour if c.flux is not None else c.created_at
    depuis = depuis if depuis.tzinfo else depuis.replace(tzinfo=UTC)  # SQLite rend des dates naïves
    if datetime.now(UTC) - depuis < timedelta(minutes=get_settings().audio_processing_timeout_minutes):
        return False
    c.status = "error"
    # Écoute en direct (13.1c) : rien n'est effacé ; coupure jamais reprise → reprendre ou terminer ; rédaction
    # perdue (worker arrêté) → la relancer. Jamais « supprimez et recommencez ».
    cle = ("serveur.analyse_expiree" if c.flux is None
           else "serveur.direct_relancer" if c.flux.termine else "serveur.direct_interrompu")
    c.warnings = [t(cle)]
    return True


def remplir_brouillon(c: Consultation, ex: Extraction, dossier: str | None, langue: str = "fr",
                      pays: str = "FR") -> None:
    """Copie le résultat de l'IA dans la consultation (brouillon à relire) et calcule les alertes affichées en marge,
    dans la langue du médecin (`langue`, étape 11.9) : elles sont enregistrées telles quelles avec la consultation.
    Médicaments vérifiés dans la base officielle du pays du cabinet (`pays`, étape 12.10)."""
    c.transcription = ex.transcription
    c.compte_rendu = ex.compte_rendu.model_dump()
    c.ordonnance = ex.ordonnance.model_dump()
    c.langue_source = ex.langue_source

    jeton = langue_courante.set(langue)
    try:
        warnings = llm.check_grounding(ex, pays)
        # Audit pharmacologique : la prescription comparée au dossier (allergies, antécédents, traitements de fond).
        alerte = llm.audit_pharmacologique(c.ordonnance, dossier or "", langue)
    finally:
        langue_courante.reset(jeton)
    if alerte:
        warnings.insert(0, alerte)  # l'alerte vitale s'affiche tout en haut
    c.warnings = warnings

    c.model = llm.model_name(ex)[:MODEL_MAX_LEN]
    c.prompt_version = llm.PROMPT_VERSION
    c.status = "draft"
