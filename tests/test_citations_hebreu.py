"""Step 12.10b: quotes in Hebrew. In Hebrew, "and", "the", "in", "that"... are letters joined to the next word (ו, ה, ב,
ל, מ, ש, כ). The doctor says "ונורופן" ("and Nurofen"); the AI quotes "נורופן ...": the quote is right, but the check
required the whole word → "Quote not found" and "Nurofen was not heard" (false alarm found by the eval of 18/10, 3
times out of 3). Only these letters, at the start of the quote, are tolerated: an invented or changed word is still
flagged."""

import pytest

from app import llm
from app.i18n import t
from app.schemas import CompteRendu, Extraction, Extrait, Medicament, Ordonnance

# Case `israel-medecin-francophone` of evals/cases.json and the AI's real answer (evals/results.json of 18/10).
TRANSCRIPTION = ("שלום דוקטור. כואב לי מאוד בגרון כבר שלושה ימים ויש לי חום של שלושים ושמונה וחצי. קשה לי לבלוע. "
                 "בואי נראה. השקדים נפוחים ויש עליהם מוגלה, זו דלקת גרון חיידקית. אני רושם לך מוקסיפן חמש מאות "
                 "מיליגרם שלוש פעמים ביום לעשרה ימים, ונורופן מאתיים מיליגרם אם כואב, עד שלוש פעמים ביום.")
EXTRAITS = [
    {"champ": "motif", "citation": "כואב לי מאוד בגרון כבר שלושה ימים ויש לי חום של שלושים ושמונה וחצי"},
    {"champ": "diagnostic", "citation": "זו דלקת גרון חיידקית"},
    {"champ": "medicament:Moxypen", "citation": "מוקסיפן חמש מאות מיליגרם שלוש פעמים ביום לעשרה ימים"},
    {"champ": "medicament:Nurofen", "citation": "נורופן מאתיים מיליגרם אם כואב, עד שלוש פעמים ביום"},
]


def extraction(transcription=TRANSCRIPTION, extraits=EXTRAITS, medicaments=("Moxypen", "Nurofen")) -> Extraction:
    return Extraction(
        transcription=transcription,
        compte_rendu=CompteRendu(motif_consultation="Mal de gorge.", symptomes=["mal de gorge"],
                                 diagnostic_presume="Angine bactérienne"),
        ordonnance=Ordonnance(medicaments=[Medicament(nom=m, posologie="200 mg") for m in medicaments],
                              examens_a_realiser=[], recommandations_generales=""),
        extraits=[Extrait(**e) for e in extraits])


def citation_seule(transcription: str, citation: str) -> list[str]:
    """Warnings for a single quote (reason), without a drug or diagnosis to check."""
    return llm.check_grounding(Extraction(
        transcription=transcription,
        compte_rendu=CompteRendu(motif_consultation="x", symptomes=[], diagnostic_presume="Non spécifié"),
        ordonnance=Ordonnance(medicaments=[], examens_a_realiser=[], recommandations_generales=""),
        extraits=[Extrait(champ="motif", citation=citation)]))


INTROUVABLE = t("serveur.alerte_citation_introuvable", champ="motif")


def test_real_eval_answer_has_no_false_alert():
    """The AI's real answer at the eval of 18/10: right quotes, registry drugs → no warning."""
    assert llm.check_grounding(extraction()) == []


def test_nurofen_is_heard_through_its_quotation():
    assert llm.medicament_entendu(extraction(), "Nurofen")


@pytest.mark.parametrize("dit, cite", [
    ("ונורופן מאתיים מיליגרם", "נורופן מאתיים מיליגרם"),        # ו : et
    ("ראיתי את הילד", "ילד"),                                  # ה: the
    ("כואב לי בגרון מאוד", "גרון מאוד"),                        # ב : dans
    ("תן לו לאקמול חצי שעה", "אקמול חצי שעה"),                  # ל: to, for
    ("הוא חזר מהעבודה עייף", "העבודה עייף"),                    # מ : de
    ("הוא אמר שכואב לו", "כואב לו"),                            # ש : que
    ("חם כשמש", "שמש"),                                         # כ : comme
    ("ניקח גם והאקמול בערב", "אקמול בערב"),                     # וה: and the
    ("יש לו כאב שבגרון", "גרון"),                               # שב: that in
    ("וכשהחום עולה הוא בוכה", "חום עולה"),                      # וכשה: and when the
    ("ונוּרוֹפֵן מאתיים", "נורופן מאתיים"),                      # avec voyelles (niqqud)
])
def test_hebrew_prefix_letters_glued_to_the_first_word_are_accepted(dit, cite):
    assert citation_seule(dit, cite) == []


@pytest.mark.parametrize("dit, cite", [
    ("נורופן מאתיים מיליגרם", "ונורופן מאתיים מיליגרם"),  # the reverse: the quote adds a letter
    ("ונורופן מאתיים מיליגרם", "אקמול מאתיים מיליגרם"),   # invented word
    ("תנורופן מאתיים", "נורופן מאתיים"),                    # ת is not a prefix letter
    ("אקמולנורופן מאתיים", "נורופן מאתיים"),                # joined to a real word, not to prefix letters
    ("ונשכבה מאתיים", "שכבה מאתיים"),                       # the word is "נשכבה", not "ו" + "נ" + ...
    ("נורופן ואקמול", "נורופן אקמול"),                     # only the letter of the FIRST word is tolerated
    ("ונורופן מאתיים", "נורופן מאה"),                       # changed sequence
    ("ונורופנים מאתיים", "נורופן מאתיים"),                  # different end of the word
    ("ונורופן", "ן"),                                        # bout de mot d'une lettre
    ("והו לא", "ו לא"),
])
def test_anything_else_is_still_flagged(dit, cite):
    assert citation_seule(dit, cite) == [INTROUVABLE]


def test_french_citations_are_unchanged():
    """In French, "et Doliprane" is written as two words: nothing changes (no joined letter tolerated)."""
    assert citation_seule("je donne du Doliprane", "Doliprane") == []
    assert citation_seule("je donne vdoliprane", "doliprane") == [INTROUVABLE]
