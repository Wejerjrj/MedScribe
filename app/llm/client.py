"""Appels à Claude : client Anthropic, modèle de repli, erreurs (LLMError), texte d'une réponse, cache."""

import logging
from functools import lru_cache

import anthropic

from app.config import get_settings
from app.i18n import t as traduire

log = logging.getLogger("medscribe.llm")


class LLMError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


# Si un filtre de sécurité de Claude refuse par erreur une demande médicale (faux positif), l'API la rejoue
# automatiquement sur le modèle de repli recommandé par Anthropic au lieu de bloquer le praticien.
FALLBACK_BETA = "server-side-fallback-2026-07-01"


@lru_cache
def _client() -> anthropic.Anthropic:
    key = get_settings().anthropic_api_key
    if not key:
        raise LLMError(traduire("serveur.ia_cle_manquante"), status=500)
    return anthropic.Anthropic(api_key=key)


def _ask_claude(model: str | None = None, en_continu: bool = False, **kwargs):
    """Un appel à Claude avec le modèle configuré (`model` : un autre réglage, ex. `notes_model` des notes en direct).
    `en_continu` : réponse reçue en continu puis assemblée, obligatoire pour un grand `max_tokens` (le SDK refuse
    sinon toute requête estimée à plus de 10 minutes). Le SDK réessaie déjà seul (2 fois) sur 429 et erreurs 5xx."""
    params = {"model": model or get_settings().anthropic_model, "betas": [FALLBACK_BETA], "fallbacks": "default",
              **kwargs}
    try:
        if en_continu:
            with _client().beta.messages.stream(**params) as flux_reponse:
                resp = flux_reponse.get_final_message()
        else:
            resp = _client().beta.messages.create(**params)
    except anthropic.RateLimitError as e:
        raise LLMError(traduire("serveur.ia_surchargee"), status=503) from e
    except anthropic.APIStatusError as e:
        log.error("Erreur API Anthropic %s (request-id %s)", e.status_code, e.request_id)
        if e.status_code >= 500:
            raise LLMError(traduire("serveur.ia_surchargee"), status=503) from e
        raise LLMError(traduire("serveur.ia_rejet"), status=502) from e
    except anthropic.APIConnectionError as e:
        raise LLMError(traduire("serveur.ia_injoignable"), status=502) from e
    if resp.stop_reason == "refusal":
        raise LLMError(traduire("serveur.ia_refus"), status=422)
    return resp


def _text(resp) -> str:
    """Texte de la réponse. Les modèles récents renvoient d'abord des blocs de réflexion : lecture par type de bloc."""
    return "".join(b.text for b in resp.content if b.type == "text").strip()


CACHE = {"type": "ephemeral"}  # 5 minutes
