"""Étape 14.1 : carte des données et analyse des risques, en français ET en hébreu (pour l'avocat).

Les deux versions gardent le même plan, les mêmes lignes de tableaux et les mêmes questions ; aucune n'affirme que
le produit est « conforme » ou « validé » (CLAUDE.md : jamais tant que ce n'est pas vrai)."""

import re
from pathlib import Path

import pytest

DOSSIER = Path(__file__).parent.parent / "docs" / "securite"
FR, HE = (DOSSIER / f"carte_des_donnees_{code}.md" for code in ("fr", "he"))


def _texte(chemin: Path) -> str:
    return chemin.read_text(encoding="utf-8")


def _plan(texte: str) -> dict:
    return {"titres": re.findall(r"^## (\d+)\.", texte, re.MULTILINE),
            "lignes_de_tableau": len(re.findall(r"^\|", texte, re.MULTILINE)),
            "questions": re.findall(r"^(\d+)\. ", texte, re.MULTILINE),
            "risques": re.findall(r"^\| (R\d+) \|", texte, re.MULTILINE)}


def test_french_and_hebrew_versions_have_the_same_plan():
    assert _plan(_texte(FR)) == _plan(_texte(HE))
    assert len(_plan(_texte(FR))["titres"]) == 11 and len(_plan(_texte(FR))["questions"]) == 12


def test_hebrew_version_is_written_in_hebrew_from_right_to_left():
    texte = _texte(HE)
    lettres = [c for c in texte if c.isalpha()]
    assert texte.startswith('<div dir="rtl">') and sum("֐" <= c <= "׿" for c in lettres) / len(lettres) > 0.7


@pytest.mark.parametrize("chemin, interdits", [
    (FR, ("conforme", "validé par un avocat", "certifié")),
    (HE, ("עומד בדרישות", "אושר על ידי עורך דין", "מוסמך")),
])
def test_no_compliance_is_claimed(chemin, interdits):
    texte = _texte(chemin).casefold()
    assert not [mot for mot in interdits if mot.casefold() in texte]


REGLEMENTAIRES = (DOSSIER / "documents_reglementaires_fr.md", DOSSIER / "documents_reglementaires_he.md")


def test_regulatory_templates_have_the_same_plan_in_both_languages():
    """14.2 : définition de la base, procédure, responsable, inventaire, incident ; mêmes listes, même inventaire."""
    fr, he = (_plan(_texte(c)) for c in REGLEMENTAIRES)
    assert fr == he and fr["titres"] == ["1", "2", "3", "4", "5"] and fr["lignes_de_tableau"] == 12


@pytest.mark.parametrize("chemin", REGLEMENTAIRES)
def test_regulatory_templates_are_marked_as_drafts_for_the_lawyer(chemin):
    texte = _texte(chemin)
    assert ("Modèles à faire relire" in texte) or ("טיוטות לבדיקה" in texte)
    assert "[ ]" in texte  # passages à remplir
    for mot in ("conforme", "validé par un avocat", "עומד בדרישות", "אושר על ידי עורך דין"):
        assert mot not in texte


def test_the_known_gaps_are_written_down():
    """Ce qui manque doit se lire noir sur blanc : sauvegardes, noms en clair, audio du navigateur, rétention de l'IA."""
    texte = _texte(FR)
    for mot in ("copie chiffrée de la base chaque nuit", "**en clair** (sert à la recherche)", "non réglés aujourd'hui",
                "obligatoire depuis 14.3e2", "pas un avis juridique"):
        assert mot in texte, mot
    assert "**non chiffré**" not in texte  # l'audio envoyé d'un bloc l'était encore sur le disque jusqu'à 14.3f2


CLES = (DOSSIER / "cles_fr.md", DOSSIER / "cles_he.md")


def test_key_procedure_has_the_same_plan_in_both_languages():
    """14.3f : copie de secours et rotation des clés, en français et en hébreu (même plan, mêmes étapes)."""
    fr, he = (_plan(_texte(c)) for c in CLES)
    assert fr == he and fr["titres"] == ["1", "2", "3", "4", "5", "6"] and len(fr["questions"]) >= 6


@pytest.mark.parametrize("chemin", CLES)
def test_key_procedure_names_the_real_settings_and_command(chemin):
    texte = _texte(chemin)
    for mot in ("ENCRYPTION_KEY", "ENCRYPTION_OLD_KEYS", "SECRET_KEY", "python -m app.rotation_cles --verifier"):
        assert mot in texte, mot
    for mot in ("conforme", "validé par un avocat", "עומד בדרישות", "אושר על ידי עורך דין"):
        assert mot not in texte


def test_hebrew_key_procedure_is_written_from_right_to_left():
    texte = _texte(CLES[1])
    lettres = [c for c in re.sub(r"`[^`]*`|```.*?```", "", texte, flags=re.DOTALL) if c.isalpha()]
    assert texte.startswith('<div dir="rtl">') and sum("֐" <= c <= "׿" for c in lettres) / len(lettres) > 0.7
