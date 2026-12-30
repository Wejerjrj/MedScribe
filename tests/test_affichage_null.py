""""null" written on screen (found in step 11.10: window of a document without a conclusion, then the "New patient" page
for a long time). Cause: a missing element ("x && h(...)", "cond ? h(...) : null") passed directly to the browser's
append() / replaceChildren(), which then writes the text "null". h() of app.js ignores null."""

import re

from tests.interface import source_js

SOURCE = source_js()
APPELS = re.compile(r"\.(append|replaceChildren|prepend|before|after)\(")


def _fin(source: str, debut: int) -> int:
    profondeur, i = 1, debut
    while profondeur:
        profondeur += {"(": 1, "[": 1, "{": 1, ")": -1, "]": -1, "}": -1}.get(source[i], 0)
        i += 1
    return i - 1


def _arguments(texte: str) -> list[str]:
    """First-level arguments (what is inside a nested h(...) does not count: h() already filters null)."""
    niveau, courant, morceaux = 0, "", []
    for c in texte:
        niveau += {"(": 1, "[": 1, "{": 1, ")": -1, "]": -1, "}": -1}.get(c, 0)
        if c == "," and niveau == 0:
            morceaux.append(courant)
            courant = ""
        elif niveau > 0 and c not in "([{":
            continue  # nested content: ignored
        else:
            courant += c
    return [*morceaux, courant]


def appels_dangereux(source: str) -> list[str]:
    trouves = []
    for m in APPELS.finditer(source):
        args = source[m.end():_fin(source, m.end())]
        for arg in _arguments(args):
            if "&&" in arg or re.search(r"[:?]\s*null\b", arg):
                trouves.append(f"ligne {source.count(chr(10), 0, m.start()) + 1} : {arg.strip()[:80]}")
    return trouves


def test_detector_catches_the_two_bugs_found():
    assert appels_dangereux('main.append(patient && h("button", {}, "Retour"), h("h1"));')
    assert appels_dangereux('dialog.append(h("h2"), a.conclusion ? h("p", {}, a.conclusion) : null);')
    assert not appels_dangereux('main.append(h("div", {}, x && h("p"), y ? h("p") : null));')  # inside h(): harmless


def test_no_native_append_receives_a_missing_element():
    assert appels_dangereux(SOURCE) == []
