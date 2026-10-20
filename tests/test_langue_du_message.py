"""Étape 13.7 (D2) : Jarvis et Zikaron répondent dans la langue du MESSAGE, « sans rapport avec la langue du compte ».
Mesure Haiku du 21/10 : la règle seule ne suffisait pas (message en russe → réponse en français, la langue de ses
règles et des outils). Le serveur reconnaît donc lui-même la langue de la réponse, comme le demande la règle : celle
du message ; sinon (un nom, des chiffres) celle de la conversation ; sinon celle du compte. Hébreu, arabe et russe se
reconnaissent à leurs lettres ; français, anglais, espagnol à leurs petits mots, seulement quand c'est net."""

from types import SimpleNamespace

import pytest

from app import llm
from app.langues import langue_de_reponse, langue_du_texte


@pytest.mark.parametrize("texte, attendu", [
    ("Добавь пациенту Yossi Cohen Acamol 500 мг три раза в день.", "ru"),  # noms latins au milieu du russe
    ("תוסיף ליוסי כהן אקמול 500 מ״ג שלוש פעמים ביום.", "he"),
    ("أضف للمريضة Michal Peretz أموكسيسيلين 1 غرام صباحاً ومساءً.", "ar"),
    ("Combien de bronchites ce patient a-t-il eues ces douze derniers mois ?", "fr"),
    ("Ajoute Acamol 500 mg à Yossi Cohen.", "fr"),
    ("Put Yossi Cohen on Acamol 500 mg three times a day.", "en"),
    ("Which consultations were on Thursday the 11th?", "en"),
    ("Pon Acamol a Zorglub Martínez.", "es"),
    ("¿Cuántas consultas hubo el jueves 11?", "es"),
])
def test_language_of_a_message(texte, attendu):
    assert langue_du_texte(texte) == attendu


@pytest.mark.parametrize("texte", ["500, 3", "Yossi Cohen", "ok", "Acamol", "", "   ", "06/10/2026 ?"])
def test_message_without_a_visible_language(texte):
    assert langue_du_texte(texte) is None


def test_latin_message_whose_language_is_unclear_is_not_guessed():
    """Assez de mots, mais rien de net entre français, anglais, espagnol : « latin », la règle laisse juger l'IA."""
    assert langue_du_texte("Zorglub Martínez Acamol Optalgin Nurofen") == "latin"


def message(role, contenu):
    return SimpleNamespace(role=role, content=contenu)


def test_reply_language_follows_the_message_then_the_conversation_then_the_account():
    russe = [message("user", "Добавь пациенту Yossi Cohen Acamol."), message("assistant", "Какую дозу?")]
    assert langue_de_reponse("Put Yossi Cohen on Acamol.", russe, "he") == "en"  # le message d'abord
    assert langue_de_reponse("500, 3", russe, "he") == "ru"  # puis la conversation (dernier message du médecin)
    assert langue_de_reponse("Yossi Cohen", [], "he") == "he"  # au premier message : le compte
    assert langue_de_reponse("Zorglub Martínez Acamol Optalgin Nurofen", [], "he") is None  # l'IA juge


def test_history_with_image_blocks_is_read():
    """Un message précédent peut être une liste de blocs (image jointe) : son texte compte, le reste est ignoré."""
    avec_image = [message("user", [{"type": "image", "source": {}}, {"type": "text", "text": "Что в этом анализе?"}])]
    assert langue_de_reponse("500", avec_image, "fr") == "ru"


@pytest.mark.parametrize("message_medecin, nom", [
    ("Сколько бронхитов было у этого пациента?", "russe"),
    ("Yossi Cohen", "hébreu"),
    ("Ajoute Acamol à יוסי כהן.", "français"),  # nom du patient en hébreu dans une phrase en français
])
def test_reply_language_is_written_in_the_last_block(message_medecin, nom):
    assert nom in llm.rappel_langue(message_medecin, [], "he")


def test_unclear_latin_message_leaves_the_choice_to_the_rule():
    rappel = llm.rappel_langue("Zorglub Martínez Acamol Optalgin", [], "he")
    assert "DERNIER message" in rappel and "hébreu" not in rappel


def test_jarvis_last_block_says_the_reply_language(client, auth, claude):
    from tests.test_jarvis import chat, tour_texte

    assert client.put("/api/auth/reglages", json={"langue": "he"}, headers=auth).status_code == 200
    claude.replies.append(tour_texte("OK"))
    chat(client, auth, "Сколько у меня пациентов?")
    dernier = claude.last["body"]["system"][-1]
    assert "cache_control" not in dernier and dernier["text"].endswith(llm.rappel_langue(
        "Сколько у меня пациентов?", [], "he")) and "russe" in dernier["text"]
