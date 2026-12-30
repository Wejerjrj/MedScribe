"""Step 13.7 (D2): Jarvis and Zikaron answer in the language of the MESSAGE, "unrelated to the account's language". Haiku
measurement of 21/10: the rule alone was not enough (message in Russian → answer in French, the language of its rules
and tools). So the server itself recognises the language of the answer, as the rule asks: that of the message;
otherwise (a name, numbers) that of the conversation; otherwise the account's. Hebrew, Arabic and Russian are
recognised by their letters; French, English, Spanish by their small words, only when it is clear."""

from types import SimpleNamespace

import pytest

from app import llm
from app.langues import langue_de_reponse, langue_du_texte


@pytest.mark.parametrize("texte, attendu", [
    ("Добавь пациенту Yossi Cohen Acamol 500 мг три раза в день.", "ru"),  # Latin names in the middle of Russian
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
    """Enough words, but nothing clear between French, English, Spanish: "latin", the rule lets the AI decide."""
    assert langue_du_texte("Zorglub Martínez Acamol Optalgin Nurofen") == "latin"


def message(role, contenu):
    return SimpleNamespace(role=role, content=contenu)


def test_reply_language_follows_the_message_then_the_conversation_then_the_account():
    russe = [message("user", "Добавь пациенту Yossi Cohen Acamol."), message("assistant", "Какую дозу?")]
    assert langue_de_reponse("Put Yossi Cohen on Acamol.", russe, "he") == "en"  # the message first
    assert langue_de_reponse("500, 3", russe, "he") == "ru"  # then the conversation (the doctor's last message)
    assert langue_de_reponse("Yossi Cohen", [], "he") == "he"  # at the first message: the account
    assert langue_de_reponse("Zorglub Martínez Acamol Optalgin Nurofen", [], "he") is None  # the AI decides


def test_history_with_image_blocks_is_read():
    """An earlier message can be a list of blocks (attached image): its text counts, the rest is ignored."""
    avec_image = [message("user", [{"type": "image", "source": {}}, {"type": "text", "text": "Что в этом анализе?"}])]
    assert langue_de_reponse("500", avec_image, "fr") == "ru"


@pytest.mark.parametrize("message_medecin, nom", [
    ("Сколько бронхитов было у этого пациента?", "russe"),
    ("Yossi Cohen", "hébreu"),
    ("Ajoute Acamol à יוסי כהן.", "français"),  # patient's name in Hebrew in a French sentence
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
