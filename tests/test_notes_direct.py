"""Notes en direct pendant l'écoute de la consultation, côté serveur (étape 13.1d).

Faux WebM et faux Whisper de `test_ecoute_directe` (un Cluster = 1 s ; code k = le mot « parole<k> ») ; faux serveur
Claude (`claude`) : aucune requête réelle, aucun coût.
"""

import json

import pytest
from sqlalchemy import text

from app import llm, notes
from app.config import get_settings
from app.database import SessionLocal
from app.models import FluxAudio
from tests import test_ecoute_directe as ecoute
from tests.conftest import api_error, text_reply
from tests.test_ecoute_directe import cluster, envoyer, lire, transcription, webm

direct, whisper = ecoute.direct, ecoute.whisper  # fixtures de l'écoute en direct, reprises telles quelles


@pytest.fixture
def actives(monkeypatch):
    """Notes allumées, sans attendre entre deux appels (les autres tests de l'écoute en direct les ont éteintes)."""
    reglages = get_settings()
    monkeypatch.setattr(reglages, "notes_direct", True)
    monkeypatch.setattr(reglages, "notes_intervalle_s", 0)
    monkeypatch.setattr(reglages, "notes_model", "claude-haiku-5-5")
    return reglages


def points(*liste) -> dict:
    return text_reply(json.dumps({"points": [{"categorie": c, "texte": t, "citation": q} for c, t, q in liste]}))


def paquet(k: int) -> bytes:
    """Le mot k (1 s) puis 2 s de silence : tout se transcrit au tour suivant (le dernier Cluster attend)."""
    return cluster(k) + cluster(0) + cluster(0)


def corps(requete: dict) -> dict:
    return requete["body"]


def blocs(requete: dict) -> list[dict]:
    return corps(requete)["messages"][-1]["content"]


# ---------- Un appel, des points vérifiés ----------

def test_notes_are_written_from_the_transcription_and_given_to_the_browser(client, auth, direct, whisper, claude,
                                                                          actives):
    claude.replies.append(points(("symptome", "Toux depuis trois jours", "parole1")))
    cid = direct["id"]
    r = envoyer(client, auth, cid, 0, webm([1, 0, 0]))
    assert r.status_code == 202
    assert transcription(cid) == "parole1"
    attendu = [{"categorie": "symptome", "texte": "Toux depuis trois jours", "citation": "parole1"}]
    assert r.json()["notes"] == attendu  # réponse du paquet : le navigateur n'a rien d'autre à demander
    assert lire(client, auth, cid)["direct"]["notes"] == attendu  # aussi après une coupure (bandeau « Reprendre »)

    requete = claude.last
    assert corps(requete)["model"] == "claude-haiku-5-5"  # un réglage, jamais écrit en dur
    assert corps(requete)["output_config"]["format"]["type"] == "json_schema"
    assert corps(requete)["output_config"]["effort"] == actives.notes_effort
    assert "server-side-fallback" in requete["beta"]
    assert "tools" not in corps(requete) and len(corps(requete)["messages"]) == 1  # une seule requête, rien à rejouer
    contenu = blocs(requete)
    assert "parole1" in contenu[0]["text"]
    assert contenu[0]["cache_control"] == {"type": "ephemeral"}  # transcription en cache...
    assert "cache_control" not in contenu[-1]  # ... ce qui change (langue, points notés) vient après
    assert "French" in contenu[-1]["text"]


def test_a_point_whose_quote_was_never_said_is_dropped(client, auth, direct, whisper, claude, actives):
    claude.replies.append(points(("motif", "Douleur thoracique", "parole9"),  # jamais dit : inventé
                                 ("symptome", "Toux", "parole1"),
                                 ("symptome", "Toux", "parole1"),  # en double
                                 ("allergie", "Pénicilline", "")))  # sans citation
    cid = direct["id"]
    r = envoyer(client, auth, cid, 0, webm([1, 0, 0]))
    assert [n["texte"] for n in r.json()["notes"]] == ["Toux"]


def test_unknown_category_and_overlong_text_are_rejected_or_cut(client, auth, direct, whisper, claude, actives):
    claude.replies.append(points(("diagnostic_secret", "X", "parole1"), ("examen", "E" * 5000, "parole1")))
    r = envoyer(client, auth, direct["id"], 0, webm([1, 0, 0]))
    assert [(n["categorie"], len(n["texte"])) for n in r.json()["notes"]] == [("examen", notes.TEXTE_MAX)]


# ---------- Les appels suivants : cache, points déjà notés ----------

def test_next_call_keeps_earlier_blocks_unchanged_and_lists_points_already_noted(client, auth, direct, whisper,
                                                                                claude, actives):
    claude.replies += [points(("symptome", "Toux", "parole1")), points(("medicament", "Paracétamol", "parole2"))]
    cid = direct["id"]
    envoyer(client, auth, cid, 0, webm([1, 0, 0]))
    r = envoyer(client, auth, cid, 1, paquet(2))
    assert transcription(cid) == "parole1 parole2"
    assert [n["texte"] for n in r.json()["notes"]] == ["Toux", "Paracétamol"]

    premier, second = (blocs(q) for q in claude.requests)
    # Le préfixe déjà envoyé revient À L'IDENTIQUE (sinon le cache casse) ; seul un bloc s'ajoute, en cache lui aussi.
    assert second[0] == {k: v for k, v in premier[0].items() if k != "cache_control"}
    assert "parole2" in second[1]["text"] and "parole1" not in second[1]["text"]
    assert second[1]["cache_control"] == {"type": "ephemeral"}
    assert sum("cache_control" in b for b in second) == 1
    assert "Toux" in second[-1]["text"]  # Claude sait ce qui est déjà noté : il ne renvoie que le nouveau
    assert "Toux" not in premier[-1]["text"]


def test_no_call_before_the_interval(client, auth, direct, whisper, claude, actives, monkeypatch):
    monkeypatch.setattr(actives, "notes_intervalle_s", 150)
    claude.replies.append(points(("symptome", "Toux", "parole1")))
    cid = direct["id"]
    envoyer(client, auth, cid, 0, webm([1, 0, 0]))
    envoyer(client, auth, cid, 1, paquet(2))
    assert len(claude.requests) == 1  # le second paquet arrive bien avant 150 s
    assert transcription(cid) == "parole1 parole2"  # la transcription, elle, n'attend jamais


def test_no_call_without_new_text(client, auth, direct, whisper, claude, actives):
    claude.replies.append(points(("symptome", "Toux", "parole1")))
    cid = direct["id"]
    envoyer(client, auth, cid, 0, webm([1, 0, 0]))
    envoyer(client, auth, cid, 1, cluster(0) + cluster(0) + cluster(0))  # silence
    assert len(claude.requests) == 1


# ---------- Un échec des notes ne touche jamais la transcription ----------

@pytest.mark.parametrize("reponse", [
    api_error(500, "api_error"),
    api_error(400, "invalid_request_error"),
    text_reply("", stop="refusal"),
    text_reply('{"points": [', stop="max_tokens"),
    text_reply("pas du JSON"),
])
def test_a_notes_failure_never_loses_the_transcription(client, auth, direct, whisper, claude, actives, reponse):
    claude.replies += [reponse, points(("symptome", "Toux", "parole1"))]
    cid = direct["id"]
    r = envoyer(client, auth, cid, 0, webm([1, 0, 0]))
    assert r.status_code == 202 and r.json()["notes"] == []
    assert transcription(cid) == "parole1"
    r = envoyer(client, auth, cid, 1, paquet(2))  # réessayé au tour suivant, transcription entière relue
    assert transcription(cid) == "parole1 parole2"
    assert [n["texte"] for n in r.json()["notes"]] == ["Toux"]
    assert "parole1" in blocs(claude.last)[0]["text"]


def test_notes_are_not_asked_when_off_or_after_the_end(client, auth, direct, whisper, claude, actives, monkeypatch):
    cid = direct["id"]
    monkeypatch.setattr(actives, "notes_direct", False)
    envoyer(client, auth, cid, 0, webm([1, 0, 2, 0, 0]))
    monkeypatch.setattr(actives, "notes_direct", True)
    client.post(f"/api/consultations/{cid}/direct/fin", headers=auth)  # la fin rédige le compte-rendu, pas de notes
    assert claude.requests == []
    assert lire(client, auth, cid)["direct"] is None  # brouillon prêt : notes effacées avec le flux
    with SessionLocal() as db:
        assert db.query(FluxAudio).count() == 0


def test_demo_shows_fixed_notes_without_any_ai_call(client, auth, direct, claude, actives, monkeypatch):
    """IA simulée (démo, étape 13.1d2) : un point de démonstration par paquet, deux au plus, appuyés sur le texte de
    la démo (vérifiés comme les vrais), dans la langue du médecin ; aucun appel à Claude."""
    monkeypatch.setattr(actives, "llm_backend", "stub")
    cid = direct["id"]
    premier = envoyer(client, auth, cid, 0, webm([1, 0, 0])).json()["notes"]
    envoyer(client, auth, cid, 1, paquet(2))
    dernier = envoyer(client, auth, cid, 2, paquet(3)).json()["notes"]
    assert [n["categorie"] for n in premier] == ["motif"]
    assert [n["categorie"] for n in dernier] == ["motif", "symptome"]
    for n in dernier:
        assert n["texte"] and not n["texte"].startswith("serveur.")  # traduit, pas la clé
        assert llm._citation_trouvee(llm._norm(n["citation"]), f" {llm._norm(llm.TEXTE_DEMO_CONSULTATION)} ")
    assert claude.requests == []
    with SessionLocal() as db:
        assert notes.mettre_a_jour(db, None, "fr") is False


# ---------- Données ----------

def test_notes_are_encrypted_at_rest(client, auth, direct, whisper, claude, actives):
    claude.replies.append(points(("symptome", "Toux sèche nocturne", "parole1")))
    envoyer(client, auth, direct["id"], 0, webm([1, 0, 0]))
    with SessionLocal() as db:
        brut = db.execute(text("SELECT notes FROM flux_audio")).scalar()
    assert brut and "Toux" not in str(brut)


def test_rules_are_the_same_for_every_doctor():
    """Règles fixes (cache commun à tous les médecins) : langue et points notés vont dans le message, jamais ici."""
    assert "{" not in notes.NOTES_REGLES
    systeme = notes.requete(["parole1"], [], "he")["system"]
    assert systeme == notes.requete(["autre"], [{"texte": "x"}], "ru")["system"]
    assert systeme[0]["text"] == notes.NOTES_REGLES


def test_points_are_grouped_by_topic_so_one_hour_fits(monkeypatch):
    """13.1f2c : Haiku notait très finement (7 points sur les escaliers) et atteignait les 100 points vers 40 min,
    puis plus rien pour le médecin. Règles : un point par sujet, regroupé ; la place restante est dite à chaque
    appel, APRÈS le cache (elle change) ; le plafond tient une heure (~22 appels, ~5 points chacun)."""
    assert notes.NOTES_MAX >= 150
    regles = notes.NOTES_REGLES.lower()
    assert "one point per topic" in regles and "group" in regles
    deja = [{"categorie": "symptome", "texte": f"point {k}"} for k in range(40)]
    contenu = notes.requete(["parole1"], deja, "fr")["messages"][0]["content"]
    assert f"POINTS YOU CAN STILL ADD: {notes.NOTES_MAX - 40}" in contenu[-1]["text"]
    assert "cache_control" not in contenu[-1] and "cache_control" in contenu[-2]


def test_notes_have_room_to_think_on_a_long_consultation():
    """13.1f3b : sur l'heure en hébreu, Haiku a été coupé deux fois à 8 000 jetons (réflexion comprise, points plus
    longs depuis 13.1f2c) : 5 min sans notes nouvelles. Seuls les jetons utilisés sont payés ; sans envoi en continu,
    le SDK refuse plus de ~21 000."""
    assert 16000 <= notes.requete(["parole1"], [], "fr")["max_tokens"] <= 21000


def test_model_override_reaches_the_api(claude):
    claude.replies.append(text_reply("ok"))
    llm.client._ask_claude(model="claude-haiku-5-5", max_tokens=10, messages=[{"role": "user", "content": "x"}])
    assert corps(claude.last)["model"] == "claude-haiku-5-5"
    claude.replies.append(text_reply("ok"))
    llm.client._ask_claude(max_tokens=10, messages=[{"role": "user", "content": "x"}])
    assert corps(claude.last)["model"] == get_settings().anthropic_model
