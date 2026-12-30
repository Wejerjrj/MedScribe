"""End of a consultation with live listening, up to 1 h (step 13.1e): the report and the prescription are written from the
COMPLETE transcript, in one request that has room to finish (streaming, 64,000 tokens thinking included: the SDK
refuses more than ~21,000 without streaming); a cut answer is redone once with less thinking; the 1 h transcript
(45,000 to 95,000 characters) goes through everywhere, correction included (12.5)."""

import json
import re
import time

import numpy as np
import pytest

from app import flux, llm, schemas
from app.schemas import Extrait
from tests.conftest import CONSENTEMENT, fake_extraction, text_reply
from tests.interface import source_js
from tests.test_ecoute_directe import EN_TETE, cluster, decoder_factice, envoyer, lire, runs

SOURCE = source_js()


def phrase(i: int) -> str:
    return f"המטופל אמר במשפט מספר {i} שהכאב בברך התחיל לפני שבוע ומתחזק בערב אחרי הליכה ארוכה"


PHRASES = 1100  # ~1 h of speech: ~90,000 characters, above the old limits (50,000 and 60,000)
UNE_HEURE = " ".join(phrase(i) for i in range(PHRASES))


def reponse(citations: list[str], **compte_rendu) -> dict:
    return text_reply(json.dumps({
        "compte_rendu": {"motif_consultation": "Douleur du genou", "symptomes": ["douleur"],
                         "diagnostic_presume": "Non spécifié", **compte_rendu},
        "ordonnance": {"medicaments": [], "examens_a_realiser": [], "recommandations_generales": ""},
        "extraits": [{"champ": "motif", "citation": c} for c in citations],
    }))


def coupee() -> dict:
    return text_reply('{"compte_rendu": {"motif', stop="max_tokens")


# ---------- The report request ----------

def test_report_request_is_streamed_with_room_for_one_hour(claude):
    claude.replies.append(reponse(["je tousse"]))
    llm.compte_rendu.extract_from_text("Bonjour, je tousse depuis hier.")
    body = claude.last["body"]
    # Without streaming, the SDK refuses any cap above ~21,000 tokens (10 minutes estimated).
    assert body["stream"] is True and body["max_tokens"] == llm.EXTRACTION_MAX_TOKENS >= 64000
    assert body["output_config"]["effort"] == "high" and body["fallbacks"] == "default"


def test_one_hour_transcript_is_sent_whole(claude):
    claude.replies.append(reponse([phrase(0), phrase(PHRASES - 1)]))
    ex = llm.compte_rendu.extract_from_text(UNE_HEURE)
    assert claude.last["body"]["messages"][0]["content"] == f"Transcription:\n{UNE_HEURE}"  # nothing cut
    assert ex.transcription == UNE_HEURE and llm.check_grounding(ex) == []


def test_cut_answer_is_redone_once_with_less_thinking(claude):
    """Thinking counts in the cap: redone with medium effort, the same writing fits (only once)."""
    claude.replies += [coupee(), reponse(["je tousse"])]
    ex = llm.compte_rendu.extract_from_text("Bonjour, je tousse depuis hier.")
    assert ex.compte_rendu.motif_consultation == "Douleur du genou"
    assert [r["body"]["output_config"]["effort"] for r in claude.requests] == ["high", "medium"]
    assert ex._usage == {"input_tokens": 2, "output_tokens": 2}  # both calls are counted (real cost)


def test_answer_cut_twice_gives_a_clear_error(claude):
    claude.replies += [coupee(), coupee()]
    with pytest.raises(llm.LLMError) as e:
        llm.compte_rendu.extract_from_text("Bonjour, je tousse depuis hier.")
    assert e.value.status == 422 and "trop longue" in str(e.value) and len(claude.requests) == 2


def test_grounding_of_one_hour_is_fast():
    """The quotes are searched for in the whole transcript: a few milliseconds, even for 1 h."""
    ex = fake_extraction(UNE_HEURE)
    ex.extraits = [Extrait(champ=f"symptome{i}", citation=phrase(i * 27)) for i in range(40)]
    ex.compte_rendu.diagnostic_presume = "Non spécifié"
    ex.ordonnance.medicaments = []
    debut = time.perf_counter()
    assert llm.check_grounding(ex) == []
    assert time.perf_counter() - debut < 1


# ---------- End to end: 1 h of live listening, then "Finish" ----------

@pytest.fixture
def heure_en_direct(monkeypatch):
    """Fake Whisper that "hears" the 1 h consultation in order: a block of sentences per speech received."""
    blocs = [" ".join(phrase(i) for i in range(k, min(k + 100, PHRASES))) for k in range(0, PHRASES, 100)]
    restants = list(blocs)
    monkeypatch.setattr(flux, "_decoder", decoder_factice)
    monkeypatch.setattr(flux, "_paroles", lambda audio: [(a, b) for a, b, _ in runs(np.where(audio != 0, 1.0, 0.0))])
    monkeypatch.setattr(llm.transcription, "transcrire_audio", lambda audio, langue=None, mots=False: llm.Transcription(
        " ".join(restants.pop(0) for _ in runs(np.round(audio, 4))), "he", 0.99))
    monkeypatch.setattr(llm.transcription, "langues_probables", lambda audio: {"he": 1.0})
    return len(blocs)


def test_one_hour_live_consultation_gives_a_full_draft(client, auth, patient, claude, heure_en_direct):
    r = client.post(f"/api/patients/{patient['id']}/consultations/direct", json={"consentement": CONSENTEMENT},
                    headers=auth)
    cid = r.json()["id"]
    for numero in range(heure_en_direct):  # un paquet (une parole puis un silence) par bloc de ~5 min
        envoyer(client, auth, cid, numero, (EN_TETE if numero == 0 else b"") + cluster(1) + cluster(0))
    claude.replies.append(reponse([phrase(0), phrase(PHRASES // 2), phrase(PHRASES - 1)]))
    r = client.post(f"/api/consultations/{cid}/direct/fin", json={"segment": 0, "paquets": heure_en_direct},
                    headers=auth)
    assert r.status_code == 202, r.text
    c = lire(client, auth, cid)
    assert c["status"] == "draft", c["warnings"]
    assert c["transcription"] == UNE_HEURE and c["warnings"] == []  # everything heard, nothing missing, quotes found
    [requete] = claude.requests  # live notes off in the tests: a single request, the report
    assert requete["body"]["messages"][0]["content"] == f"Transcription:\n{UNE_HEURE}"
    # The correction of a 1 h consultation (12.5) keeps its whole transcript.
    c = client.post(f"/api/consultations/{cid}/validate", headers=auth).json()
    corrigee = UNE_HEURE.replace(phrase(5), phrase(5) + " בלי חום")
    r = client.post(f"/api/consultations/{cid}/modification", headers=auth, json={
        "compte_rendu": c["compte_rendu"], "ordonnance": c["ordonnance"], "transcription": corrigee})
    assert r.status_code == 200, r.text
    assert r.json()["transcription"] == corrigee


# ---------- Limites de longueur ----------

@pytest.mark.parametrize("modele", [schemas.TextIn, schemas.ConsultationUpdate, schemas.ModificationIn])
def test_every_transcript_field_accepts_one_hour(modele):
    [limite] = [m.max_length for m in modele.model_fields["transcription"].metadata if hasattr(m, "max_length")]
    assert limite == schemas.TRANSCRIPTION_MAX >= 100_000 > len(UNE_HEURE)


def test_correction_box_has_the_same_limit_as_the_server():
    [limite] = re.findall(r'id: "c-transcription", rows: 6, maxLength: ([\w.]+)', SOURCE)
    assert limite == str(schemas.TRANSCRIPTION_MAX)
