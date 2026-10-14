"""Traductions côté serveur (étape 11.8g) : les MÊMES dictionnaires que l'interface (static/langues/<code>.json), une
seule source pour tous les textes. Langue d'une requête : l'en-tête Accept-Language, que l'interface envoie avec la
langue affichée (celle du compte une fois connecté) ; français par défaut (appel sans interface, tests, tâches de fond).

Une erreur montrée au médecin passe par ErreurApi : message traduit + code stable (la clé du dictionnaire), que
l'interface reconnaît quelle que soit la langue (ex. « code de double authentification requis »)."""

import json
import re
from contextvars import ContextVar
from pathlib import Path

from fastapi import HTTPException

from app.langues import LANGUE_DEFAUT, LANGUES

DOSSIER = Path(__file__).parent / "static" / "langues"
# Langue de la requête en cours (posée par le middleware de main.py, lue partout sans la passer de fonction en fonction).
langue_courante: ContextVar[str] = ContextVar("langue_courante", default=LANGUE_DEFAUT)
_cache: dict[str, tuple[float, dict]] = {}


def dictionnaire(code: str) -> dict:
    """Relu si le fichier a changé (comme l'interface, qui le relit à chaque page)."""
    chemin = DOSSIER / f"{code}.json"
    modifie = chemin.stat().st_mtime
    if code not in _cache or _cache[code][0] != modifie:
        _cache[code] = (modifie, json.loads(chemin.read_text(encoding="utf-8")))
    return _cache[code][1]


def langue_demandee(entete: str | None) -> str:
    """« he », « en-GB,en;q=0.9 »... → première langue de l'application trouvée, sinon le français."""
    for morceau in (entete or "").split(","):
        code = morceau.split(";")[0].strip()[:2].lower()
        if code in LANGUES:
            return code
    return LANGUE_DEFAUT


def t(cle: str, langue: str | None = None, **variables) -> str:
    """Texte de `cle` dans la langue demandée (celle de la requête par défaut) ; « {nom} » remplacé par variables["nom"].
    Clé absente d'une langue : le français (un test garantit pourtant qu'elles y sont toutes)."""
    texte = dictionnaire(langue or langue_courante.get()).get(cle) or dictionnaire(LANGUE_DEFAUT)[cle]
    if isinstance(texte, dict):  # forme au pluriel : la forme générale suffit aux messages du serveur
        texte = texte["other"]
    return re.sub(r"\{(\w+)\}", lambda m: str(variables[m.group(1)]) if m.group(1) in variables else m.group(0), texte)


class ErreurApi(HTTPException):
    """Erreur pour le médecin : `detail` traduit dans la langue de la requête, `code` = la clé (réponse JSON :
    {"detail": ..., "code": ...}, voir main.py)."""

    def __init__(self, status: int, cle: str, headers: dict | None = None, **variables):
        super().__init__(status, t(cle, **variables), headers=headers)
        self.code = cle
