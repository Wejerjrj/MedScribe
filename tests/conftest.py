import json
import os
import tempfile

import anthropic
import httpx2
import redis
from cryptography.fernet import Fernet

# Fixtures de l'espace patient (17.9) : `facteurs`, `invite`, `session` (tests/espace.py).
pytest_plugins = ["tests.espace"]

# L'environnement de test doit être posé AVANT l'import de l'application.
_tmp = tempfile.mkdtemp()
os.environ.update({
    "DATABASE_URL": f"sqlite:///{_tmp}/test.db",
    "SECRET_KEY": "x" * 48,
    "ENCRYPTION_KEY": Fernet.generate_key().decode(),
    "LLM_BACKEND": "anthropic",
    "ANTHROPIC_API_KEY": "fake",
    "ANTHROPIC_MODEL": "claude-opus-5-5",
    # Aucun service réel pendant les tests : Redis injoignable (le limiteur est simulé là où on le teste).
    "REDIS_URL": "redis://127.0.0.1:1/0",
    "RATE_LIMIT_ENABLED": "false",
    "ALLOW_REGISTRATION": "true",
    "DEMO_MODE": "false",
    # 14.3e2 : la double authentification obligatoire est éteinte ; seuls les tests de tests/test_2fa_obligatoire.py l'allument.
    "DOUBLE_AUTH_OBLIGATOIRE": "false",
    # Notes en direct (13.1d) éteintes : seuls les tests de tests/test_notes_direct.py les allument (faux Claude).
    "NOTES_DIRECT": "false",
    # Whisper (13.1f1e2) : un seul modèle, sans détection de la langue d'un fichier ; tests/test_deux_modeles.py
    # installe les deux (faux modèles).
    "WHISPER_MODEL_HEBREU": "",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import llm  # noqa: E402
from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.schemas import CompteRendu, Extraction, Extrait, Medicament, Ordonnance  # noqa: E402
from app.worker import celery_app  # noqa: E402

# Les tâches Celery s'exécutent immédiatement dans le processus de test, sans broker Redis.
celery_app.conf.task_always_eager = True
# Hachage des mots de passe 1 000 fois moins coûteux dans les tests (18.5a : ~0,1 s par connexion) ; l'application garde
# le sien (tests/test_api.py vérifie qu'il n'a pas changé).
from app import security  # noqa: E402

security.SCRYPT_N = 2**4

TRANSCRIPTION = (
    "Bonjour docteur, je tousse depuis trois jours avec de la fièvre. "
    "Je pense à une bronchite virale. Je vous prescris du paracétamol 1 g trois fois par jour."
)

# Consentement (étape 7.9) : le patient de la fixture `patient` écrit son nom complet.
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
    """Redis du verrou de l'écoute en direct (14.3g) : injoignable tout de suite (sous Windows, une vraie connexion
    refusée coûte ~2 s). Les tests du verrou installent un faux Redis qui marche."""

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
    """Chaque test part d'une base vide. Les tables sont créées une fois pour toute la suite puis vidées avant chaque
    test (18.5a : les recréer prenait ~0,4 s par test, 19 des 25 minutes de la suite). Les numéros repartent de 1
    (SQLite sans AUTOINCREMENT : max + 1), comme dans une base neuve."""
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
    """Remplace la transcription et l'appel à Claude par une extraction fixe."""
    state = {"extra_med": None}
    monkeypatch.setattr(llm.compte_rendu, "extract_from_text", lambda t, *_: fake_extraction(t, state["extra_med"]))
    monkeypatch.setattr(llm.compte_rendu, "extract_from_audio", lambda p, *_: fake_extraction(state.get("audio_text", TRANSCRIPTION)))
    return state


# Informations professionnelles obligatoires à l'inscription (en-tête des PDF, documents rédigés par Jarvis).
# Cabinet israélien (étape 13.4 : le produit n'est vendu qu'en Israël) d'un médecin francophone : interface, PDF et
# e-mails en français, comme le navigateur des aperçus. Depuis 13.5b, l'inscription ne demande plus de pays : tout
# nouveau compte est israélien.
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
    # Patient francophone d'un cabinet israélien : portable +972, ת״ז.
    r = client.post("/api/patients", json={"nom": "Dupont", "prenom": "Jean", "telephone": "050-765-4321",
                                           "telephone_pays": "IL", "numero_identite": "039337423"}, headers=auth)
    return r.json()


# ---------- Faux serveur Claude : vrai SDK anthropic, aucun réseau, aucun coût ----------

THINK = {"type": "thinking", "thinking": "", "signature": "sig"}


def texte_systeme(requete: dict) -> str:
    """Prompt système envoyé à Claude, en texte : une chaîne, ou la liste de blocs de Jarvis (mise en cache, 10.4 bis)."""
    sys_ = requete["body"]["system"]
    return sys_ if isinstance(sys_, str) else "\n".join(bloc["text"] for bloc in sys_)


def text_reply(text, stop="end_turn", model="claude-opus-5-5"):
    """Réponse comme celles des modèles récents : un bloc de réflexion (vide) avant le texte."""
    return {"content": [THINK, {"type": "text", "text": text}], "stop_reason": stop, "model": model}


def _evenements(message: dict) -> bytes:
    """La même réponse envoyée en continu (SSE), comme l'API quand la requête porte `stream` (compte-rendu, 13.1e)."""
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
        self.replies = []  # dict de réponse, ou (code HTTP, corps), ou exception à lever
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
