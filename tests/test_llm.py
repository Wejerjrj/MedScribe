import pytest

from app import llm
from tests.conftest import fake_extraction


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
    assert any("Citation introuvable (diagnostic)" in x or "diagnostic" in x for x in w)
    assert any("Amoxicilline" in x for x in w)


def test_diagnosis_without_source_is_flagged():
    ex = fake_extraction()
    ex.extraits = [e for e in ex.extraits if e.champ != "diagnostic"]
    assert any("Diagnostic présumé sans citation" in x for x in llm.check_grounding(ex))


def test_partial_word_does_not_match():
    ex = fake_extraction("Je prescris du paracétamol.")
    ex.ordonnance.medicaments[0].nom = "Para"
    assert any("Para" in x for x in llm.check_grounding(ex))


def test_invalid_model_output_raises_llm_error():
    with pytest.raises(llm.LLMError):
        llm._parse('{"pas": "le bon schéma"}')
    with pytest.raises(llm.LLMError):
        llm._parse("pas du json")


def test_valid_model_output_parses():
    raw = fake_extraction().model_dump_json()
    assert llm._parse(raw).compte_rendu.motif_consultation == "Toux et fièvre"


# ---------- Robustesse face à Gemini ----------
import shutil  # noqa: E402
import subprocess  # noqa: E402
from types import SimpleNamespace  # noqa: E402

from app.config import get_settings  # noqa: E402


class FakeAPIError(Exception):
    def __init__(self, code):
        super().__init__(f"erreur {code}")
        self.code = code


def fake_client(behaviour):
    """behaviour(model, call_index) -> texte ou lève une exception."""
    calls = []

    def generate_content(model, **kw):
        calls.append(model)
        return SimpleNamespace(text=behaviour(model, len(calls)))

    return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)), calls


@pytest.fixture
def no_sleep(monkeypatch):
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)


def test_retry_then_success_on_503(monkeypatch, no_sleep):
    def behaviour(model, n):
        if n < 3:
            raise FakeAPIError(503)
        return "{}"

    client, calls = fake_client(behaviour)
    monkeypatch.setattr(llm, "_get_client", lambda: client)
    text, model = llm._generate(["x"])
    assert text == "{}" and len(calls) == 3


def test_fallback_model_used_when_primary_overloaded(monkeypatch, no_sleep):
    monkeypatch.setattr(get_settings(), "gemini_fallback_model", "modele-secours")

    def behaviour(model, n):
        if model != "modele-secours":
            raise FakeAPIError(503)
        return "{}"

    client, calls = fake_client(behaviour)
    monkeypatch.setattr(llm, "_get_client", lambda: client)
    _, model = llm._generate(["x"])
    assert model == "modele-secours" and calls.count("modele-secours") == 1
    monkeypatch.setattr(get_settings(), "gemini_fallback_model", "")


def test_persistent_overload_gives_503_with_clear_message(monkeypatch, no_sleep):
    client, calls = fake_client(lambda m, n: (_ for _ in ()).throw(FakeAPIError(503)))
    monkeypatch.setattr(llm, "_get_client", lambda: client)
    with pytest.raises(llm.LLMError) as e:
        llm._generate(["x"])
    assert e.value.status == 503 and "surchargé" in str(e.value) and len(calls) == llm.RETRIES


def test_client_error_is_not_retried(monkeypatch, no_sleep):
    client, calls = fake_client(lambda m, n: (_ for _ in ()).throw(FakeAPIError(400)))
    monkeypatch.setattr(llm, "_get_client", lambda: client)
    with pytest.raises(llm.LLMError) as e:
        llm._generate(["x"])
    assert len(calls) == 1 and e.value.status == 502


def test_wait_active_polls_until_active(no_sleep):
    states = iter(["PROCESSING", "PROCESSING", "ACTIVE"])
    mk = lambda: SimpleNamespace(name="files/1", state=SimpleNamespace(name=next(states)))  # noqa: E731
    client = SimpleNamespace(files=SimpleNamespace(get=lambda name: mk()))
    f = llm._wait_active(client, SimpleNamespace(name="files/1", state=SimpleNamespace(name="PROCESSING")))
    assert f.state.name == "ACTIVE"


def test_wait_active_raises_on_failed_file(no_sleep):
    client = SimpleNamespace(files=SimpleNamespace(get=lambda name: None))
    with pytest.raises(llm.LLMError) as e:
        llm._wait_active(client, SimpleNamespace(name="files/1", state=SimpleNamespace(name="FAILED")))
    assert e.value.status == 422


def test_wait_active_times_out(no_sleep):
    same = SimpleNamespace(name="files/1", state=SimpleNamespace(name="PROCESSING"))
    client = SimpleNamespace(files=SimpleNamespace(get=lambda name: same))
    with pytest.raises(llm.LLMError) as e:
        llm._wait_active(client, same, timeout_s=3)
    assert e.value.status == 504


def test_audio_sent_without_conversion_when_ffmpeg_missing(monkeypatch):
    monkeypatch.setattr(llm.shutil, "which", lambda _: None)
    assert llm._to_mp3("/tmp/a.webm") == "/tmp/a.webm"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg non installé")
def test_conversion_to_mp3_and_corrupt_file(tmp_path):
    wav = tmp_path / "a.wav"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1", str(wav)], capture_output=True, check=True)
    out = llm._to_mp3(str(wav))
    assert out.endswith(".mp3") and open(out, "rb").read(3) in (b"ID3", b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")
    bad = tmp_path / "bad.webm"
    bad.write_bytes(b"ceci n'est pas de l'audio")
    with pytest.raises(llm.LLMError) as e:
        llm._to_mp3(str(bad))
    assert e.value.status == 422
