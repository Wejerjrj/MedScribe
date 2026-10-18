"""Étape 12.10b : citations en hébreu. En hébreu, « et », « le », « dans », « que »... sont des lettres collées au mot
suivant (ו, ה, ב, ל, מ, ש, כ). Le médecin dit « ונורופן » (« et Nurofen ») ; l'IA cite « נורופן ... » : la citation
est juste, mais le contrôle exigeait le mot entier → « Citation introuvable » et « Nurofen n'a pas été entendu »
(fausse alerte trouvée par l'éval du 18/10, 3 fois sur 3). Seules ces lettres, au début de la citation, sont
tolérées : un mot inventé ou modifié reste signalé."""

import pytest

from app import llm
from app.i18n import t
from app.schemas import CompteRendu, Extraction, Extrait, Medicament, Ordonnance

# Cas `israel-medecin-francophone` de evals/cases.json et réponse réelle de l'IA (evals/results.json du 18/10).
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
    """Alertes pour une seule citation (motif), sans médicament ni diagnostic à contrôler."""
    return llm.check_grounding(Extraction(
        transcription=transcription,
        compte_rendu=CompteRendu(motif_consultation="x", symptomes=[], diagnostic_presume="Non spécifié"),
        ordonnance=Ordonnance(medicaments=[], examens_a_realiser=[], recommandations_generales=""),
        extraits=[Extrait(champ="motif", citation=citation)]), "IL")


INTROUVABLE = t("serveur.alerte_citation_introuvable", champ="motif")


def test_real_eval_answer_has_no_false_alert():
    """La réponse réelle de l'IA à l'éval du 18/10 : citations justes, médicaments du registre → aucune alerte."""
    assert llm.check_grounding(extraction(), "IL") == []


def test_nurofen_is_heard_through_its_quotation():
    assert llm.medicament_entendu(extraction(), "Nurofen")


@pytest.mark.parametrize("dit, cite", [
    ("ונורופן מאתיים מיליגרם", "נורופן מאתיים מיליגרם"),        # ו : et
    ("ראיתי את הילד", "ילד"),                                  # ה : le, la
    ("כואב לי בגרון מאוד", "גרון מאוד"),                        # ב : dans
    ("תן לו לאקמול חצי שעה", "אקמול חצי שעה"),                  # ל : à, pour
    ("הוא חזר מהעבודה עייף", "העבודה עייף"),                    # מ : de
    ("הוא אמר שכואב לו", "כואב לו"),                            # ש : que
    ("חם כשמש", "שמש"),                                         # כ : comme
    ("ניקח גם והאקמול בערב", "אקמול בערב"),                     # וה : et le
    ("יש לו כאב שבגרון", "גרון"),                               # שב : qui dans
    ("וכשהחום עולה הוא בוכה", "חום עולה"),                      # וכשה : et quand le
    ("ונוּרוֹפֵן מאתיים", "נורופן מאתיים"),                      # avec voyelles (niqqud)
])
def test_hebrew_prefix_letters_glued_to_the_first_word_are_accepted(dit, cite):
    assert citation_seule(dit, cite) == []


@pytest.mark.parametrize("dit, cite", [
    ("נורופן מאתיים מיליגרם", "ונורופן מאתיים מיליגרם"),  # l'inverse : la citation ajoute une lettre
    ("ונורופן מאתיים מיליגרם", "אקמול מאתיים מיליגרם"),   # mot inventé
    ("תנורופן מאתיים", "נורופן מאתיים"),                    # ת n'est pas une lettre de liaison
    ("אקמולנורופן מאתיים", "נורופן מאתיים"),                # collé à un vrai mot, pas à des lettres de liaison
    ("ונשכבה מאתיים", "שכבה מאתיים"),                       # le mot est « נשכבה », pas « ו » + « נ » + ...
    ("נורופן ואקמול", "נורופן אקמול"),                     # seule la lettre du PREMIER mot est tolérée
    ("ונורופן מאתיים", "נורופן מאה"),                       # suite modifiée
    ("ונורופנים מאתיים", "נורופן מאתיים"),                  # fin du mot différente
    ("ונורופן", "ן"),                                        # bout de mot d'une lettre
    ("והו לא", "ו לא"),
])
def test_anything_else_is_still_flagged(dit, cite):
    assert citation_seule(dit, cite) == [INTROUVABLE]


def test_french_citations_are_unchanged():
    """En français, « et Doliprane » s'écrit en deux mots : rien ne change (pas de lettre collée tolérée)."""
    assert citation_seule("je donne du Doliprane", "Doliprane") == []
    assert citation_seule("je donne vdoliprane", "doliprane") == [INTROUVABLE]
