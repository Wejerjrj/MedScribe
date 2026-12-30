"""Server-side translations (step 11.8g): the SAME dictionaries as the interface (static/langues/<code>.json), one single
source for every text. Language of a request: the Accept-Language header, which the interface sends with the displayed
language (the account's once logged in); French by default (calls without an interface, tests, background tasks).

An error shown to the doctor goes through ErreurApi: translated message + stable code (the dictionary key), which the
interface recognises whatever the language (e.g. "two-factor authentication code required")."""

import json
import re
from contextvars import ContextVar
from pathlib import Path

from fastapi import HTTPException

from app.langues import LANGUE_DEFAUT, LANGUES

DOSSIER = Path(__file__).parent / "static" / "langues"
# Language of the current request (set by the middleware in main.py, read everywhere without passing it from function to
# function).
langue_courante: ContextVar[str] = ContextVar("langue_courante", default=LANGUE_DEFAUT)
_cache: dict[str, tuple[float, dict]] = {}


def dictionnaire(code: str) -> dict:
    """Read again if the file has changed (like the interface, which reads it again at every page)."""
    chemin = DOSSIER / f"{code}.json"
    modifie = chemin.stat().st_mtime
    if code not in _cache or _cache[code][0] != modifie:
        _cache[code] = (modifie, json.loads(chemin.read_text(encoding="utf-8")))
    return _cache[code][1]


def langue_demandee(entete: str | None) -> str:
    """"he", "en-GB,en;q=0.9"... → the first application language found, otherwise French."""
    for morceau in (entete or "").split(","):
        code = morceau.split(";")[0].strip()[:2].lower()
        if code in LANGUES:
            return code
    return LANGUE_DEFAUT


def t(cle: str, langue: str | None = None, **variables) -> str:
    """Text of `cle` in the requested language (the request's by default); "{nom}" replaced by variables["nom"].
    Key missing from a language: French (a test makes sure they are all there anyway)."""
    texte = dictionnaire(langue or langue_courante.get()).get(cle) or dictionnaire(LANGUE_DEFAUT)[cle]
    if isinstance(texte, dict):  # plural form: the general form is enough for the server's messages
        texte = texte["other"]
    return re.sub(r"\{(\w+)\}", lambda m: str(variables[m.group(1)]) if m.group(1) in variables else m.group(0), texte)


class ErreurApi(HTTPException):
    """Error for the doctor: `detail` translated into the request's language, `code` = the key (JSON answer: {"detail":
    ..., "code": ...}, see main.py)."""

    def __init__(self, status: int, cle: str, headers: dict | None = None, **variables):
        super().__init__(status, t(cle, **variables), headers=headers)
        self.code = cle
