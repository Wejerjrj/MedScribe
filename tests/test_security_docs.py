"""Step 14.1: data map and risk analysis, in English AND in Hebrew (for the lawyer).

Both versions keep the same plan, the same table rows and the same questions; neither claims that
the product is "compliant" or "validated" (CLAUDE.md: never while it is not true)."""

import re
from pathlib import Path

import pytest

FOLDER = Path(__file__).parent.parent / "docs" / "security"
EN, HE = (FOLDER / f"data_map_{code}.md" for code in ("en", "he"))
FORBIDDEN_EN = ("compliant", "validated by a lawyer", "approved by a lawyer", "certified")
FORBIDDEN_HE = ("עומד בדרישות", "אושר על ידי עורך דין", "מוסמך")


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _plan(text: str) -> dict:
    return {"headings": re.findall(r"^## (\d+)\.", text, re.MULTILINE),
            "table_rows": len(re.findall(r"^\|", text, re.MULTILINE)),
            "questions": re.findall(r"^(\d+)\. ", text, re.MULTILINE),
            "risks": re.findall(r"^\| (R\d+) \|", text, re.MULTILINE)}


def test_english_and_hebrew_versions_have_the_same_plan():
    assert _plan(_text(EN)) == _plan(_text(HE))
    assert len(_plan(_text(EN))["headings"]) == 11 and len(_plan(_text(EN))["questions"]) == 12


def test_hebrew_version_is_written_in_hebrew_from_right_to_left():
    text = _text(HE)
    letters = [c for c in text if c.isalpha()]
    assert text.startswith('<div dir="rtl">') and sum("֐" <= c <= "׿" for c in letters) / len(letters) > 0.7


@pytest.mark.parametrize("path, forbidden", [(EN, FORBIDDEN_EN), (HE, FORBIDDEN_HE)])
def test_no_compliance_is_claimed(path, forbidden):
    text = _text(path).casefold()
    assert not [word for word in forbidden if word.casefold() in text]


REGULATORY = (FOLDER / "regulatory_documents_en.md", FOLDER / "regulatory_documents_he.md")


def test_regulatory_templates_have_the_same_plan_in_both_languages():
    """14.2: database definition, procedure, officer, inventory, incident; same lists, same inventory."""
    en, he = (_plan(_text(p)) for p in REGULATORY)
    assert en == he and en["headings"] == ["1", "2", "3", "4", "5"] and en["table_rows"] == 12


@pytest.mark.parametrize("path", REGULATORY)
def test_regulatory_templates_are_marked_as_drafts_for_the_lawyer(path):
    text = _text(path)
    assert ("Templates to be reviewed" in text) or ("טיוטות לבדיקה" in text)
    assert "[ ]" in text  # passages to fill in
    for word in (*FORBIDDEN_EN[:3], *FORBIDDEN_HE[:2]):
        assert word not in text


def test_the_known_gaps_are_written_down():
    """What is missing must be written in black and white: backups, names in clear text, browser audio, AI retention."""
    text = _text(EN)
    for words in ("encrypted copy of the database every night", "**in clear text** (used for search)",
                  "not settled today", "mandatory since 14.3e2", "not legal advice"):
        assert words in text, words
    assert "**not encrypted**" not in text  # audio sent in one piece still was, on disk, until 14.3f2


KEYS = (FOLDER / "keys_en.md", FOLDER / "keys_he.md")


def test_key_procedure_has_the_same_plan_in_both_languages():
    """14.3f: backup copy and rotation of the keys, in English and in Hebrew (same plan, same steps)."""
    en, he = (_plan(_text(p)) for p in KEYS)
    assert en == he and en["headings"] == ["1", "2", "3", "4", "5", "6"] and len(en["questions"]) >= 6


@pytest.mark.parametrize("path", KEYS)
def test_key_procedure_names_the_real_settings_and_command(path):
    text = _text(path)
    for word in ("ENCRYPTION_KEY", "ENCRYPTION_OLD_KEYS", "SECRET_KEY", "python -m app.rotation_cles --verifier"):
        assert word in text, word
    for word in (*FORBIDDEN_EN[:3], *FORBIDDEN_HE[:2]):
        assert word not in text


def test_hebrew_key_procedure_is_written_from_right_to_left():
    text = _text(KEYS[1])
    letters = [c for c in re.sub(r"`[^`]*`|```.*?```", "", text, flags=re.DOTALL) if c.isalpha()]
    assert text.startswith('<div dir="rtl">') and sum("֐" <= c <= "׿" for c in letters) / len(letters) > 0.7


def test_no_french_version_is_left():
    """23.1b: the lawyer documents exist in English and Hebrew only."""
    docs = Path(__file__).parent.parent / "docs"
    assert not (docs / "securite").exists()
    assert not list(docs.glob("security/*_fr.md")) and not list(docs.glob("clients/*_fr.md"))
