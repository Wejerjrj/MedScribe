"""Remplissage d'une consultation avec le résultat de l'IA : commun à la route texte et au worker audio.

Un seul endroit, pour que les deux chemins produisent exactement le même brouillon et les mêmes alertes.
"""

from app import llm
from app.models import Consultation
from app.schemas import Extraction

MODEL_MAX_LEN = 60  # taille de la colonne consultations.model


def remplir_brouillon(c: Consultation, ex: Extraction, antecedents: str | None) -> None:
    """Copie le résultat de l'IA dans la consultation (brouillon à relire) et calcule les alertes affichées en marge."""
    c.transcription = ex.transcription
    c.compte_rendu = ex.compte_rendu.model_dump()
    c.ordonnance = ex.ordonnance.model_dump()

    warnings = llm.check_grounding(ex)
    # Audit pharmacologique : la prescription comparée aux antécédents et allergies du patient.
    alerte = llm.audit_pharmacologique(c.ordonnance, antecedents or "")
    if alerte:
        warnings.insert(0, alerte)  # l'alerte vitale s'affiche tout en haut
    c.warnings = warnings

    c.model = llm.model_name(ex)[:MODEL_MAX_LEN]
    c.prompt_version = llm.PROMPT_VERSION
    c.status = "draft"
