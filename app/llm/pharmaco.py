"""Pharmacological check: the prescription compared with the patient's record."""

import json
import logging

from app.config import get_settings
from app.i18n import t as traduire
from app.langues import LANGUE_DEFAUT, NOMS_POUR_JARVIS
from app.llm import client
from app.llm.client import LLMError, _text

log = logging.getLogger("medscribe.llm")


def audit_pharmacologique(ordonnance_json: dict, dossier: str, langue: str = LANGUE_DEFAUT) -> str | None:
    """Compares the prescription with the patient's record (allergies, history, long-term treatments: `dossier_medical`)."""
    medicaments = ordonnance_json.get("medicaments", [])
    if not medicaments or not dossier or dossier.strip().lower() in ["aucun", "ras", "non spécifié"]:
        return None
    if get_settings().llm_backend == "stub":
        return None

    prompt = (
        "Tu es un pharmacologue expert. Compare ces médicaments prescrits : "
        f"{json.dumps(medicaments)} "
        f"avec le dossier de ce patient (allergies, antécédents, traitements de fond) : [{dossier}]. "
        "Détecte UNIQUEMENT les interactions mortelles (y compris avec les traitements de fond), allergies, ou "
        "contre-indications majeures. "
        # Step 13.1f3d: Haiku warned of a "therapeutic duplication" when the doctor renewed the Concor of the record.
        "Renouveler ou poursuivre un traitement de fond déjà au dossier (même médicament, même dose, ou dose ajustée "
        "par le médecin) n'est ni un doublon ni un danger : ne le signale pas. Un médicament que le médecin arrête "
        "n'est pas non plus un danger. "
        f"S'il y a un danger grave, explique-le en une phrase courte, en {NOMS_POUR_JARVIS.get(langue, 'français')}. "
        "S'il n'y a aucun danger majeur, réponds STRICTEMENT 'RAS'."
    )
    
    try:
        resp = client._ask_claude(
            max_tokens=16000,  # thinking counts in this ceiling: 256 would cut the answer
            output_config={"effort": "high"},  # patient safety
            messages=[{"role": "user", "content": prompt}],
        )
        resultat = _text(resp)
        # Exact comparison: a "RAS" inside a word ("bras", "trastuzumab"...) must not hide a warning.
        if resultat and resultat.strip(" .!").upper() != "RAS":
            return traduire("serveur.alerte_pharmaco", langue, texte=resultat)
    except LLMError as e:
        log.error("Audit pharmacologique impossible : %s", e)

    return None
