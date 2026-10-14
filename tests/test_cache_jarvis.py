"""Étape 10.4 bis : cache de prompt de Jarvis.

Le cache de l'API est une correspondance de PRÉFIXE (outils → système → messages) : le moindre octet qui change avant
un marqueur l'annule. On vérifie donc la stabilité, pas seulement la présence des marqueurs :
- bloc 1 (outils + règles) identique pour tous les médecins et tous les patients ;
- bloc 2 (profil + préférences du médecin) identique d'un message à l'autre pour un même médecin ;
- ce qui change (patient affiché, date du jour) vient APRÈS, sans marqueur ;
- la conversation (allers-retours d'un même message) est mise en cache automatiquement.
"""

from tests.conftest import make_doctor
from tests.test_jarvis import tour_texte


def requete(client, auth, claude, **corps) -> dict:
    """Corps exact de la requête envoyée à Claude pour un message à Jarvis."""
    claude.replies.append(tour_texte("OK"))
    client.post("/api/copilot/chat", json={"message": "Bonjour", **corps}, headers=auth)
    return claude.last["body"]


def test_rules_doctor_block_and_conversation_are_cached(client, auth, claude):
    corps = requete(client, auth, claude)
    regles, medecin, *_ = corps["system"]
    assert regles["cache_control"] == {"type": "ephemeral"} and "RÈGLES" in regles["text"]
    assert medecin["cache_control"] == {"type": "ephemeral"} and "<informations_medecin>" in medecin["text"]
    assert corps["cache_control"] == {"type": "ephemeral"}  # fin de conversation (cache automatique)
    marqueurs = sum("cache_control" in bloc for bloc in corps["system"]) + 1
    assert marqueurs <= 4  # limite de l'API


def test_cached_prefix_is_identical_for_every_doctor_and_patient(client, auth, claude, patient):
    accueil = requete(client, auth, claude)
    fiche = requete(client, auth, claude, patient_id=patient["id"])
    autre_medecin = requete(client, make_doctor(client, "autre@example.com"), claude)
    assert accueil["tools"] == fiche["tools"] == autre_medecin["tools"]
    assert accueil["system"][0] == fiche["system"][0] == autre_medecin["system"][0]


def test_doctor_block_is_stable_between_messages(client, auth, claude, patient):
    assert requete(client, auth, claude)["system"][1] == requete(client, auth, claude, patient_id=patient["id"])["system"][1]


def test_changing_context_comes_after_the_cached_blocks(client, auth, claude, patient):
    corps = requete(client, auth, claude, patient_id=patient["id"])
    *caches, contexte = corps["system"]
    assert "cache_control" not in contexte
    assert "Jean Dupont" in contexte["text"] and "Date du jour" in contexte["text"]
    for bloc in caches:
        assert "Dupont" not in bloc["text"] and "Date du jour" not in bloc["text"]


def test_doctor_preferences_are_in_the_doctor_block(client, auth, claude):
    client.put("/api/auth/preferences", json={"preferences": "Style télégraphique."}, headers=auth)
    corps = requete(client, auth, claude)
    assert "Style télégraphique." in corps["system"][1]["text"]
    assert "Style télégraphique." not in corps["system"][0]["text"]
