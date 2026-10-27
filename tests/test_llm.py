import json
from types import SimpleNamespace

import httpx2
import pytest

from app import llm
from app.config import get_settings
from tests.conftest import THINK, api_error, fake_extraction, text_reply

# ---------- Vérification d'ancrage (citations et médicaments) ----------

def test_grounded_extraction_has_no_warnings():
    assert llm.check_grounding(fake_extraction()) == []


def test_accents_and_case_are_ignored():
    ex = fake_extraction("JE VOUS PRESCRIS DU PARACETAMOL. JE PENSE A UNE BRONCHITE VIRALE")
    ex.extraits[0].citation = "je pense à une bronchite virale"
    ex.extraits[1].citation = "je vous prescris du paracétamol"
    assert llm.check_grounding(ex) == []


def test_invented_quote_and_drug_are_flagged():
    ex = fake_extraction(extra_med="Moxypen")
    ex.extraits[0].citation = "Phrase que personne n'a dite"
    w = llm.check_grounding(ex)
    assert any("diagnostic" in x for x in w)
    assert any("Moxypen" in x for x in w)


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

PAYLOAD = {
    "compte_rendu": {"motif_consultation": "Toux", "symptomes": ["toux"],
                     "diagnostic_presume": "Non spécifié"},
    "ordonnance": {"medicaments": [], "examens_a_realiser": [], "recommandations_generales": ""},
    "extraits": [{"champ": "motif", "citation": "je tousse"}],
}


def test_extraction_request_and_response(claude):
    claude.replies.append(text_reply(json.dumps(PAYLOAD)))
    ex = llm.compte_rendu.extract_from_text("Bonjour, je tousse depuis hier.")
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
    assert llm.model_name(llm.compte_rendu.extract_from_text("Bonjour, je tousse depuis hier.")) == "claude-opus-4-8"


def test_truncated_answer_gives_clear_error(claude):
    claude.replies += [text_reply('{"compte_rendu": {"motif', stop="max_tokens")] * 2  # refaite une fois (13.1e)
    with pytest.raises(llm.LLMError) as e:
        llm.compte_rendu.extract_from_text("Bonjour, je tousse depuis hier.")
    assert e.value.status == 422 and "trop longue" in str(e.value)


def test_refusal_gives_clear_error(claude):
    claude.replies.append({"content": [], "stop_reason": "refusal"})
    with pytest.raises(llm.LLMError) as e:
        llm.compte_rendu.extract_from_text("Bonjour, je tousse depuis hier.")
    assert e.value.status == 422


@pytest.mark.parametrize("reply, status", [
    (api_error(429, "rate_limit_error"), 503),
    (api_error(529, "overloaded_error"), 503),
    (api_error(500, "api_error"), 503),
    (api_error(400, "invalid_request_error"), 502),
])
def test_api_errors_are_translated(claude, reply, status):
    claude.replies.append(reply)
    with pytest.raises(llm.LLMError) as e:
        llm.compte_rendu.extract_from_text("Bonjour, je tousse depuis hier.")
    assert e.value.status == status
    if status == 503:
        assert "surchargé" in str(e.value)


def test_connection_error_is_translated(claude):
    claude.replies.append(httpx2.ConnectError("réseau coupé"))
    with pytest.raises(llm.LLMError) as e:
        llm.compte_rendu.extract_from_text("Bonjour, je tousse depuis hier.")
    assert e.value.status == 502 and "injoignable" in str(e.value)


def test_missing_api_key(monkeypatch):
    monkeypatch.setattr(get_settings(), "anthropic_api_key", None)
    llm.client._client.cache_clear()
    with pytest.raises(llm.LLMError) as e:
        llm.compte_rendu.extract_from_text("Bonjour, je tousse depuis hier.")
    assert e.value.status == 500
    llm.client._client.cache_clear()


def test_stub_backend_needs_no_api(monkeypatch):
    monkeypatch.setattr(get_settings(), "llm_backend", "stub")
    assert llm.model_name(llm.compte_rendu.extract_from_text("Bonjour, je tousse depuis hier soir.")) == llm.STUB_MODEL


# ---------- Jarvis ----------

class EmptyQuery:
    def filter(self, *a):
        return self

    def all(self):
        return []


class FakeDB:
    def __init__(self):
        self.added = []

    def query(self, *a):
        return EmptyQuery()

    def add(self, obj):  # lignes du journal d'audit
        self.added.append(obj)

    def commit(self):
        pass


def test_jarvis_search_then_answer_keeps_tools_declared(claude):
    claude.replies.append({"content": [THINK, {"type": "tool_use", "id": "tu_1", "name": "rechercher_patient_par_nom",
                                               "input": {"recherche": "Adon"}}], "stop_reason": "tool_use"})
    claude.replies.append(text_reply("Aucun patient Adon. Voulez-vous le créer ?"))
    out = llm.executer_commande_copilot("Mets du doliprane à Adon", db=FakeDB(), doctor_id=1)
    second = claude.last["body"]
    assert out == {"status": "chat", "reply": "Aucun patient Adon. Voulez-vous le créer ?", "action": None}
    assert [t["name"] for t in second["tools"]] == [t["name"] for t in llm.JARVIS_TOOLS]  # outils toujours déclarés
    assert second["messages"][1]["content"][0]["type"] == "thinking"  # bloc de réflexion renvoyé tel quel
    assert second["messages"][2]["content"][0]["type"] == "tool_result"


def test_jarvis_api_error_is_reported_not_raised(claude):
    claude.replies.append(api_error(529, "overloaded_error"))
    out = llm.executer_commande_copilot("Bonjour Jarvis")
    assert out["status"] == "error" and "surchargé" in out["reply"]


# ---------- Audit pharmacologique ----------

def test_pharmaco_alert_containing_ras_inside_a_word_is_kept(claude):
    claude.replies.append(text_reply("Risque grave : allergie croisée (bras gonflé lors d'une prise précédente)."))
    alerte = llm.pharmaco.audit_pharmacologique({"medicaments": [{"nom": "Moxypen"}]}, "Allergie à la pénicilline")
    assert alerte and "ALERTE PHARMACOLOGIQUE" in alerte
    assert "temperature" not in claude.last["body"]


def test_pharmaco_ras_means_no_alert(claude):
    claude.replies.append(text_reply("RAS."))
    assert llm.pharmaco.audit_pharmacologique({"medicaments": [{"nom": "Acamol"}]}, "Asthme") is None


def test_pharmaco_is_told_a_renewal_is_not_a_duplicate(claude):
    """13.1f3d : patiente avec Concor au dossier, le médecin le renouvelle → Haiku alertait « duplication
    thérapeutique ». La règle dit qu'un renouvellement ou la poursuite d'un traitement de fond n'est pas un danger."""
    claude.replies.append(text_reply("RAS"))
    llm.pharmaco.audit_pharmacologique({"medicaments": [{"nom": "Concor", "posologie": "5 mg le matin, continuer"}]},
                              "Traitements de fond : Concor 5 mg le matin.")
    consigne = claude.last["body"]["messages"][0]["content"].lower()
    assert "renouvel" in consigne and "doublon" in consigne


def test_pharmaco_skipped_without_drugs_or_history(claude):
    assert llm.pharmaco.audit_pharmacologique({"medicaments": []}, "Asthme") is None
    assert llm.pharmaco.audit_pharmacologique({"medicaments": [{"nom": "Acamol"}]}, "RAS") is None
    assert claude.requests == []


def test_pharmaco_failure_never_blocks_the_consultation(claude):
    claude.replies.append(api_error(500, "api_error"))
    assert llm.pharmaco.audit_pharmacologique({"medicaments": [{"nom": "Acamol"}]}, "Asthme") is None


def test_extraction_reports_token_usage(claude):
    """Les tokens consommés remontent jusqu'à l'évaluation : c'est ce qui permet de chiffrer le coût par consultation."""
    claude.replies.append(text_reply(json.dumps(PAYLOAD)))
    assert llm.compte_rendu.extract_from_text("Bonjour, je tousse depuis hier.")._usage == {"input_tokens": 1, "output_tokens": 1}


def test_unknown_but_spoken_drug_is_not_called_an_invention():
    """Nom réellement prononcé mais absent de la base : « vérifiez le nom », jamais « invention »."""
    ex = fake_extraction("Prenez des pastilles pour la gorge si vous êtes gêné.")
    ex.ordonnance.medicaments[0].nom = "Pastilles pour la gorge"
    w = [x for x in llm.check_grounding(ex) if "Pastilles" in x]
    assert len(w) == 1 and "vérifiez le nom" in w[0] and "invention" not in w[0]


def test_unknown_and_unspoken_drug_is_flagged_as_invention():
    ex = fake_extraction()
    ex.ordonnance.medicaments[0].nom = "Paracetamolix 500 mg"
    w = [x for x in llm.check_grounding(ex) if "Paracetamolix" in x]
    assert len(w) == 1 and w[0].startswith("ALERTE IA") and "invention probable" in w[0]


def test_prompt_sends_unnamed_advice_to_recommendations():
    assert "recommandations_generales" in llm.build_system_prompt() and "pastilles" in llm.build_system_prompt()


# ---------- Transcription Whisper (cœur de la fonction principale) : faux modèle, rien n'est téléchargé ----------

class FakeWhisper:
    def __init__(self, morceaux=(), erreur=None):
        self.morceaux, self.erreur, self.appels = morceaux, erreur, []

    def transcribe(self, path, **kwargs):
        self.appels.append(kwargs)
        if self.erreur:
            raise self.erreur
        return [SimpleNamespace(text=t) for t in self.morceaux], SimpleNamespace(language="fr")


@pytest.fixture
def whisper(monkeypatch):
    def installer(modele):
        monkeypatch.setattr(llm.transcription, "_get_whisper", lambda *_: modele)
        return modele
    return installer


def test_audio_is_transcribed_then_summarised(whisper, monkeypatch):
    whisper(FakeWhisper([" Bonjour docteur, ", "je tousse depuis trois jours. "]))
    textes = []
    monkeypatch.setattr(llm.compte_rendu, "extract_from_text", lambda t, *_: textes.append(t) or fake_extraction(t))
    ex = llm.compte_rendu.extract_from_audio("consultation.webm")
    assert textes == ["Bonjour docteur, je tousse depuis trois jours."] and ex.transcription == textes[0]


def test_silent_audio_gives_clear_error(whisper):
    whisper(FakeWhisper(["euh"]))
    with pytest.raises(llm.LLMError) as e:
        llm.compte_rendu.extract_from_audio("silence.webm")
    assert e.value.status == 422 and "parole" in str(e.value)


def test_unreadable_audio_gives_clear_error(whisper):
    whisper(FakeWhisper(erreur=RuntimeError("Invalid data found when processing input")))
    with pytest.raises(llm.LLMError) as e:
        llm.compte_rendu.extract_from_audio("corrompu.webm")
    assert e.value.status == 422 and "illisible" in str(e.value)


def test_whisper_load_failure_gives_503(monkeypatch):
    def echec(*_):
        raise OSError("modèle introuvable")

    monkeypatch.setattr(llm.transcription, "_get_whisper", echec)
    with pytest.raises(llm.LLMError) as e:
        llm.compte_rendu.extract_from_audio("a.webm")
    assert e.value.status == 503


def test_whisper_settings_are_passed(whisper, monkeypatch):
    modele = whisper(FakeWhisper(["Bonjour docteur, j'ai mal à la tête."]))
    monkeypatch.setattr(get_settings(), "whisper_language", "he")
    monkeypatch.setattr(llm.compte_rendu, "extract_from_text", lambda texte, *_: fake_extraction(texte))
    llm.compte_rendu.extract_from_audio("a.webm")
    appel = modele.appels[0]
    assert appel["language"] == "he" and appel["initial_prompt"] == llm.VOCABULAIRE_WHISPER["he"] and appel["vad_filter"]


def test_stub_backend_transcribes_nothing(whisper, monkeypatch):
    modele = whisper(FakeWhisper(["ne doit pas servir"]))
    monkeypatch.setattr(get_settings(), "llm_backend", "stub")
    assert llm.model_name(llm.compte_rendu.extract_from_audio("a.webm")) == llm.STUB_MODEL and modele.appels == []
