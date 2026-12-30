"""Hygiene of the source files (found at step 11.10a): a "\\b" written through a tool can become a real control character
(backspace, invisible on screen). A regular expression in a test from 11.8e contained one: for French, English and
Spanish, that test no longer checked anything without anyone seeing it."""

from pathlib import Path

import pytest

RACINE = Path(__file__).parent.parent
FICHIERS = sorted(p for dossier in ("app", "tests", "tools", "migrations", "evals") for p in (RACINE / dossier).rglob("*")
                  if p.suffix in (".py", ".js", ".css", ".json", ".html") and p.is_file())
PERMIS = {"\n", "\r", "\t"}


def test_sources_are_found():
    assert len(FICHIERS) > 50


@pytest.mark.parametrize("chemin", FICHIERS, ids=lambda p: p.relative_to(RACINE).as_posix())
def test_no_invisible_control_character(chemin):
    texte = chemin.read_text(encoding="utf-8")
    lignes = [n for n, ligne in enumerate(texte.splitlines(), 1) if any(ord(c) < 32 and c not in PERMIS for c in ligne)]
    assert not lignes, f"caractère de contrôle aux lignes {lignes}"
