import json
import os
import tempfile

import anthropic
import httpx2
import redis
from cryptography.fernet import Fernet

# Fixtures de l'espace patient (17.9) : `facteurs`, `invite`, `session` (tests/espace.py).
pytest_plugins = ["tests.espace"]

# The test environment must be set BEFORE the application is imported.
_tmp = tempfile.mkdtemp()
os.environ.update({
    "DATABASE_URL": f"sqlite:///{_tmp}/test.db",
    "SECRET_KEY": "x" * 48,
    "ENCRYPTION_KEY": Fernet.generate_key().decode(),
    "LLM_BACKEND": "anthropic",
    "ANTHROPIC_API_KEY": "fake",
    "ANTHROPIC_MODEL": "claude-opus-5-5",
    # No real service during the tests: Redis unreachable (the limiter is simulated where it is tested).
    "REDIS_URL": "redis://127.0.0.1:1/0",
    "RATE_LIMIT_ENABLED": "false",
    "ALLOW_REGISTRATION": "true",
    "DEMO_MODE": "false",
    # 14.3e2: mandatory two-factor authentication is off; only the tests of tests/test_2fa_obligatoire.py turn it on.
    "DOUBLE_AUTH_OBLIGATOIRE": "false",
    # Live notes (13.1d) off: only the tests of tests/test_notes_direct.py turn them on (fake Claude).
    "NOTES_DIRECT": "false",
    # Whisper (13.1f1e2): a single model, without detecting the language of a file; tests/test_deux_modeles.py installs both
    # (fake models).
    "WHISPER_MODEL_HEBREU": "",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import llm  # noqa: E402
from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.schemas import CompteRendu, Extraction, Extrait, Medicament, Ordonnance  # noqa: E402
from app.worker import celery_app  # noqa: E402

# Celery tasks run immediately in the test process, without a Redis broker.
celery_app.conf.task_always_eager = True
# Password hashing 1,000 times cheaper in the tests (18.5a: ~0.1 s per login); the application keeps its own
# (tests/test_api.py checks that it has not changed).
from app import security  # noqa: E402

security.SCRYPT_N = 2**4

TRANSCRIPTION = (
    "Bonjour docteur, je tousse depuis trois jours avec de la fièvre. "
    "Je pense à une bronchite virale. Je vous prescris du paracétamol 1 g trois fois par jour."
)

# Consent (step 7.9): the patient of the `patient` fixture writes their full name.
CONSENTEMENT = "Jean Dupont"
TEXTE = {"transcription": TRANSCRIPTION, "consentement": CONSENTEMENT}  # corps d'une consultation « texte »
AUDIO = {"consentement": CONSENTEMENT}  # champ de formulaire d'une consultation « audio »


def fake_extraction(text: str = TRANSCRIPTION, extra_med: str | None = None) -> Extraction:
    meds = [Medicament(nom="Paracétamol 1 g", posologie="3 fois par jour")]
    if extra_med:
        meds.append(Medicament(nom=extra_med, posologie="1 fois par jour"))
    return Extraction(
        transcription=text,
        compte_rendu=CompteRendu(motif_consultation="Toux et fièvre",
                                 symptomes=["Toux", "Fièvre"], diagnostic_presume="Bronchite virale"),
        ordonnance=Ordonnance(medicaments=meds, examens_a_realiser=[], recommandations_generales=""),
        extraits=[
            Extrait(champ="diagnostic", citation="Je pense à une bronchite virale"),
            Extrait(champ="medicament:Paracétamol", citation="Je vous prescris du paracétamol 1 g trois fois par jour"),
        ],
    )


class _RedisInjoignable:
    """Redis of the live listening lock (14.3g): unreachable at once (on Windows, a real refused connection costs ~2 s).
    The lock tests install a fake Redis that works."""

    def set(self, *a, **k):
        raise redis.ConnectionError("injoignable")

    eval = set  # noqa: A003 (mêmes noms que les méthodes de redis.Redis)


@pytest.fixture(autouse=True)
def verrou_sans_redis(monkeypatch):
    from app import flux
    monkeypatch.setattr(flux, "redis_client", _RedisInjoignable())


@pytest.fixture(scope="session")
def _schema():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


@pytest.fixture(autouse=True)
def fresh_db(_schema):
    """Each test starts from an empty database. The tables are created once for the whole suite then emptied before each
    test (18.5a: recreating them took ~0.4 s per test, 19 of the 25 minutes of the suite). Ids start again from 1
    (SQLite without AUTOINCREMENT: max + 1), as in a new database."""
    with engine.begin() as cx:
        for table in reversed(Base.metadata.sorted_tables):
            cx.execute(table.delete())
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def fake_llm(monkeypatch):
    """Replaces the transcription and the call to Claude with a fixed extraction."""
    state = {"extra_med": None}
    monkeypatch.setattr(llm.compte_rendu, "extract_from_text", lambda t, *_: fake_extraction(t, state["extra_med"]))
    monkeypatch.setattr(llm.compte_rendu, "extract_from_audio", lambda p, *_: fake_extraction(state.get("audio_text", TRANSCRIPTION)))
    return state


# Professional information required at sign-up (header of the PDFs, documents written by Jarvis).
# Israeli practice (step 13.4: the product is sold only in Israel) of a French-speaking doctor: interface, PDFs and e-mails
# in French, like the browser of the previews. Since 13.5b, sign-up no longer asks for a country: every new account is
# Israeli.
PROFIL = {"full_name": "Test Docteur", "adresse_cabinet": "12 rue Rothschild", "code_postal": "6688101",
          "ville": "Tel-Aviv", "telephone": "03-609-1234", "langue": "fr"}


def make_doctor(client: TestClient, email: str = "doc@example.com", profil: dict = PROFIL) -> dict:
    r = client.post("/api/auth/register", json={**profil, "email": email, "password": "motdepasse-solide"})
    assert r.status_code == 201, r.text
    r = client.post("/api/auth/login", data={"username": email, "password": "motdepasse-solide"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def auth(client):
    return make_doctor(client)


@pytest.fixture
def patient(client, auth):
    # French-speaking patient of an Israeli practice: +972 mobile, ת״ז.
    r = client.post("/api/patients", json={"nom": "Dupont", "prenom": "Jean", "telephone": "050-765-4321",
                                           "telephone_pays": "IL", "numero_identite": "039337423"}, headers=auth)
    return r.json()


# ---------- Fake Claude server: real anthropic SDK, no network, no cost ----------

THINK = {"type": "thinking", "thinking": "", "signature": "sig"}


def texte_systeme(requete: dict) -> str:
    """System prompt sent to Claude, as text: a string, or Jarvis's list of blocks (cached, 10.4 bis)."""
    sys_ = requete["body"]["system"]
    return sys_ if isinstance(sys_, str) else "\n".join(bloc["text"] for bloc in sys_)


def text_reply(text, stop="end_turn", model="claude-opus-5-5"):
    """Answer like those of recent models: a (empty) thinking block before the text."""
    return {"content": [THINK, {"type": "text", "text": text}], "stop_reason": stop, "model": model}


def _evenements(message: dict) -> bytes:
    """The same answer sent as a stream (SSE), like the API when the request carries `stream` (report, 13.1e)."""
    debut = {**message, "content": [], "stop_reason": None, "usage": {"input_tokens": 1, "output_tokens": 0}}
    evts = [("message_start", {"type": "message_start", "message": debut})]
    for i, bloc in enumerate(message["content"]):
        if bloc["type"] == "text":
            vide, deltas = {"type": "text", "text": ""}, [{"type": "text_delta", "text": bloc["text"]}]
        elif bloc["type"] == "thinking":
            vide = {"type": "thinking", "thinking": "", "signature": ""}
            deltas = [{"type": "signature_delta", "signature": bloc["signature"]}]
        else:
            vide, deltas = bloc, []
        evts.append(("content_block_start", {"type": "content_block_start", "index": i, "content_block": vide}))
        evts += [("content_block_delta", {"type": "content_block_delta", "index": i, "delta": d}) for d in deltas]
        evts.append(("content_block_stop", {"type": "content_block_stop", "index": i}))
    evts.append(("message_delta", {"type": "message_delta", "usage": {"output_tokens": 1},
                                   "delta": {"stop_reason": message["stop_reason"], "stop_sequence": None}}))
    evts.append(("message_stop", {"type": "message_stop"}))
    return "".join(f"event: {nom}\ndata: {json.dumps(d)}\n\n" for nom, d in evts).encode()


class FakeClaude:
    def __init__(self):
        self.replies = []  # answer dict, or (HTTP code, body), or exception to raise
        self.requests = []

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append({"body": json.loads(request.content), "beta": request.headers.get("anthropic-beta", "")})
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        if isinstance(r, tuple):
            return httpx2.Response(r[0], json=r[1])
        message = {
            "id": "msg_1", "type": "message", "role": "assistant", "model": r.get("model", "claude-opus-5-5"),
            "content": r["content"], "stop_reason": r["stop_reason"], "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }
        if json.loads(request.content).get("stream"):
            return httpx2.Response(200, headers={"content-type": "text/event-stream"}, content=_evenements(message))
        return httpx2.Response(200, json=message)

    @property
    def last(self):
        return self.requests[-1]


@pytest.fixture
def claude(monkeypatch):
    fake = FakeClaude()
    client = anthropic.Anthropic(api_key="fake", max_retries=0,
                                 http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(fake.handler)))
    monkeypatch.setattr(llm.client, "_client", lambda: client)
    return fake


def api_error(code, kind):
    return (code, {"type": "error", "error": {"type": kind, "message": "erreur simulée"}})
