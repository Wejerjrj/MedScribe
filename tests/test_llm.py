import json

import anthropic
import httpx2
import pytest

from app import llm
from app.config import get_settings
from tests.conftest import fake_extraction

# ---------- Vérification d'ancrage (citations et médicaments) ----------

def test_grounded_extraction_has_no_warnings():
    assert llm.check_grounding(fake_extraction()) == []


def test_accents_and_case_are_ignored():
    ex = fake_extraction("JE VOUS PRESCRIS DU PARACETAMOL. JE PENSE A UNE BRONCHITE VIRALE")
    ex.extraits[0].citation = "je pense à une bronchite virale"
    ex.extraits[1].citation = "je vous prescris du paracétamol"
    assert llm.check_grounding(ex) == []


def test_invented_quote_and_drug_are_flagged():
    ex = fake_extraction(extra_med="Amoxicilline")
    ex.extraits[0].citation = "Phrase que personne n'a dite"
    w = llm.check_grounding(ex)
    assert any("diagnostic" in x for x in w)
    assert any("Amoxicilline" in x for x in w)


def test_diagnosis_without_source_is_flagged():
    ex = fake_extraction()
    ex.extraits = [e for e in ex.extraits if e.champ != "diagnostic"]
    assert any("Diagnostic présumé sans citation" in x for x in llm.check_grounding(ex))


@pytest.mark.parametrize("absent", ["Non spécifié", "non specifie", "Not specified", ""])
def test_no_diagnosis_needs_no_citation(absent):
    ex = fake_extraction()
    ex.compte_rendu.diagnostic_presume = absent
    ex.extraits = [e for e in ex.extraits if e.champ != "diagnostic"]
    assert not any("Diagnostic" in x for x in llm.check_grounding(ex))


def test_partial_word_does_not_match():
    ex = fake_extraction("Je prescris du paracétamol.")
    ex.ordonnance.medicaments[0].nom = "Para"
    assert any("Para" in x for x in llm.check_grounding(ex))


# ---------- Analyse de la réponse ----------

def test_invalid_model_output_raises_llm_error():
    with pytest.raises(llm.LLMError):
        llm._parse('{"pas": "le bon schéma"}', "transcription")
    with pytest.raises(llm.LLMError):
        llm._parse("pas du json", "transcription")


def test_valid_model_output_parses():
    raw = fake_extraction().model_dump_json()
    assert llm._parse(raw, "transcription").compte_rendu.motif_consultation == "Toux et fièvre"


def test_too_long_field_is_truncated_not_rejected():
    data = json.loads(fake_extraction().model_dump_json())
    data["compte_rendu"]["motif_consultation"] = "x" * 2500
    assert len(llm._parse(json.dumps(data), "t").compte_rendu.motif_consultation) == 2000


def test_schema_sent_to_api_has_no_unsupported_constraints():
    schema = json.dumps(llm.EXTRACTION_SCHEMA)
    assert '"maxLength"' not in schema and '"maxItems"' not in schema
    assert llm.EXTRACTION_SCHEMA["additionalProperties"] is False


# ---------- Appels à Claude (vrai SDK, faux serveur : aucun réseau, aucun coût) ----------

THINK = {"type": "thinking", "thinking": "", "signature": "sig"}
PAYLOAD = {
    "compte_rendu": {"motif_consultation": "Toux", "historique_medical": "Non spécifié", "symptomes": ["toux"],
                     "diagnostic_presume": "Non spécifié"},
    "ordonnance": {"medicaments": [], "examens_a_realiser": [], "recommandations_generales": ""},
    "extraits": [{"champ": "motif", "citation": "je tousse"}],
}


def text_reply(text, stop="end_turn", model="claude-opus-5-5"):
    """Réponse comme celles des modèles récents : un bloc de réflexion (vide) avant le texte."""
    return {"content": [THINK, {"type": "text", "text": text}], "stop_reason": stop, "model": model}


class FakeClaude:
    def __init__(self):
        self.replies = []  # dict de réponse, ou (code HTTP, corps), ou exception à lever
        self.requests = []

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append({"body": json.loads(request.content), "beta": request.headers.get("anthropic-beta", "")})
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        if isinstance(r, tuple):
            return httpx2.Response(r[0], json=r[1])
        return httpx2.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": r.get("model", "claude-opus-5-5"),
            "content": r["content"], "stop_reason": r["stop_reason"], "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        })

    @property
    def last(self):
        return self.requests[-1]


@pytest.fixture
def claude(monkeypatch):
    fake = FakeClaude()
    client = anthropic.Anthropic(api_key="fake", max_retries=0,
                                 http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(fake.handler)))
    monkeypatch.setattr(llm, "_client", lambda: client)
    return fake


def test_extraction_request_and_response(claude):
    claude.replies.append(text_reply(json.dumps(PAYLOAD)))
    ex = llm.extract_from_text("Bonjour, je tousse depuis hier.")
    body = claude.last["body"]
    assert ex.compte_rendu.motif_consultation == "Toux" and llm.model_name(ex) == "claude-opus-5-5"
    assert body["model"] == get_settings().anthropic_model
    assert body["fallbacks"] == "default" and llm.FALLBACK_BETA in claude.last["beta"]
    assert body["output_config"]["effort"] == "high"
    assert body["output_config"]["format"] == {"type": "json_schema", "schema": llm.EXTRACTION_SCHEMA}
    assert "temperature" not in body


def test_model_used_is_the_one_that_answered(claude):
    """Si le repli a servi, c'est le modèle de repli qui doit être enregistré dans la consultation."""
    claude.replies.append(text_reply(json.dumps(PAYLOAD), model="claude-opus-4-8"))
    assert llm.model_name(llm.extract_from_text("Bonjour, je tousse depuis hier.")) == "claude-opus-4-8"


def test_truncated_answer_gives_clear_error(claude):
    claude.replies.append(text_reply('{"compte_rendu": {"motif', stop="max_tokens"))
    with pytest.raises(llm.LLMError) as e:
        llm.extract_from_text("Bonjour, je tousse depuis hier.")
    assert e.value.status == 422 and "trop longue" in str(e.value)


def test_refusal_gives_clear_error(claude):
    claude.replies.append({"content": [], "stop_reason": "refusal"})
    with pytest.raises(llm.LLMError) as e:
        llm.extract_from_text("Bonjour, je tousse depuis hier.")
    assert e.value.status == 422


def api_error(code, kind):
    return (code, {"type": "error", "error": {"type": kind, "message": "erreur simulée"}})


@pytest.mark.parametrize("reply, status", [
    (api_error(429, "rate_limit_error"), 503),
    (api_error(529, "overloaded_error"), 503),
    (api_error(500, "api_error"), 503),
    (api_error(400, "invalid_request_error"), 502),
])
def test_api_errors_are_translated(claude, reply, status):
    claude.replies.append(reply)
    with pytest.raises(llm.LLMError) as e:
        llm.extract_from_text("Bonjour, je tousse depuis hier.")
    assert e.value.status == status
    if status == 503:
        assert "surchargé" in str(e.value)


def test_connection_error_is_translated(claude):
    claude.replies.append(httpx2.ConnectError("réseau coupé"))
    with pytest.raises(llm.LLMError) as e:
        llm.extract_from_text("Bonjour, je tousse depuis hier.")
    assert e.value.status == 502 and "injoignable" in str(e.value)


def test_missing_api_key(monkeypatch):
    monkeypatch.setattr(get_settings(), "anthropic_api_key", None)
    llm._client.cache_clear()
    with pytest.raises(llm.LLMError) as e:
        llm.extract_from_text("Bonjour, je tousse depuis hier.")
    assert e.value.status == 500
    llm._client.cache_clear()


def test_stub_backend_needs_no_api(monkeypatch):
    monkeypatch.setattr(get_settings(), "llm_backend", "stub")
    assert llm.model_name(llm.extract_from_text("Bonjour, je tousse depuis hier soir.")) == llm.STUB_MODEL


# ---------- Jarvis ----------

class EmptyQuery:
    def filter(self, *a):
        return self

    def all(self):
        return []


class FakeDB:
    def query(self, *a):
        return EmptyQuery()


def test_jarvis_search_then_answer_keeps_tools_declared(claude):
    claude.replies.append({"content": [THINK, {"type": "tool_use", "id": "tu_1", "name": "rechercher_patient_par_nom",
                                               "input": {"recherche": "Adon"}}], "stop_reason": "tool_use"})
    claude.replies.append(text_reply("Aucun patient Adon. Voulez-vous le créer ?"))
    out = llm.executer_commande_copilot("Mets du doliprane à Adon", db=FakeDB(), doctor_id=1)
    second = claude.last["body"]
    assert out == {"status": "chat", "reply": "Aucun patient Adon. Voulez-vous le créer ?", "action": None}
    assert second["tools"] and second["tool_choice"] == {"type": "auto", "disable_parallel_tool_use": True}
    assert second["messages"][1]["content"][0]["type"] == "thinking"  # bloc de réflexion renvoyé tel quel
    assert second["messages"][2]["content"][0]["type"] == "tool_result"


def test_jarvis_api_error_is_reported_not_raised(claude):
    claude.replies.append(api_error(529, "overloaded_error"))
    out = llm.executer_commande_copilot("Bonjour Jarvis")
    assert out["status"] == "error" and "surchargé" in out["reply"]


# ---------- Audit pharmacologique ----------

def test_pharmaco_alert_containing_ras_inside_a_word_is_kept(claude):
    claude.replies.append(text_reply("Risque grave : allergie croisée (bras gonflé lors d'une prise précédente)."))
    alerte = llm.audit_pharmacologique({"medicaments": [{"nom": "Amoxicilline"}]}, "Allergie à la pénicilline")
    assert alerte and "ALERTE PHARMACOLOGIQUE" in alerte
    assert "temperature" not in claude.last["body"]


def test_pharmaco_ras_means_no_alert(claude):
    claude.replies.append(text_reply("RAS."))
    assert llm.audit_pharmacologique({"medicaments": [{"nom": "Doliprane"}]}, "Asthme") is None


def test_pharmaco_skipped_without_drugs_or_history(claude):
    assert llm.audit_pharmacologique({"medicaments": []}, "Asthme") is None
    assert llm.audit_pharmacologique({"medicaments": [{"nom": "Doliprane"}]}, "RAS") is None
    assert claude.requests == []


def test_pharmaco_failure_never_blocks_the_consultation(claude):
    claude.replies.append(api_error(500, "api_error"))
    assert llm.audit_pharmacologique({"medicaments": [{"nom": "Doliprane"}]}, "Asthme") is None


def test_extraction_reports_token_usage(claude):
    """Les tokens consommés remontent jusqu'à l'évaluation : c'est ce qui permet de chiffrer le coût par consultation."""
    claude.replies.append(text_reply(json.dumps(PAYLOAD)))
    assert llm.extract_from_text("Bonjour, je tousse depuis hier.")._usage == {"input_tokens": 1, "output_tokens": 1}
