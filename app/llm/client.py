"""Calls to Claude: Anthropic client, fallback model, errors (LLMError), text of an answer, cache."""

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


# If one of Claude's safety filters refuses a medical request by mistake (false positive), the API replays it automatically
# on the fallback model recommended by Anthropic instead of blocking the practitioner.
FALLBACK_BETA = "server-side-fallback-2026-07-01"


@lru_cache
def _client() -> anthropic.Anthropic:
    key = get_settings().anthropic_api_key
    if not key:
        raise LLMError(traduire("serveur.ia_cle_manquante"), status=500)
    return anthropic.Anthropic(api_key=key)


def _ask_claude(model: str | None = None, en_continu: bool = False, **kwargs):
    """A call to Claude with the configured model (`model`: another setting, e.g. `notes_model` for the live notes).
    `en_continu`: answer received as a stream then assembled, required for a large `max_tokens` (otherwise the SDK refuses
    any request estimated at more than 10 minutes). The SDK already retries on its own (twice) on 429 and 5xx errors."""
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
    """Text of the answer. Recent models first return thinking blocks: read by block type."""
    return "".join(b.text for b in resp.content if b.type == "text").strip()


CACHE = {"type": "ephemeral"}  # 5 minutes
