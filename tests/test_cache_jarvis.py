"""Step 10.4 bis: Jarvis's prompt cache.

The API cache is a PREFIX match (tools → system → messages): the smallest byte that changes before a marker cancels it. So
stability is checked, not only the presence of the markers:
- block 1 (tools + rules) identical for all doctors and all patients;
- block 2 (the doctor's profile + preferences) identical from one message to the next for the same doctor;
- what changes (patient shown, today's date) comes AFTER, without a marker;
- the conversation (round trips of a single message) is cached automatically.
"""

from tests.conftest import make_doctor
from tests.test_jarvis import tour_texte


def requete(client, auth, claude, **corps) -> dict:
    """Exact body of the request sent to Claude for a message to Jarvis."""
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
