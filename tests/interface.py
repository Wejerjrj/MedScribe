"""Sources de l'interface du médecin pour les tests (étape 18.5b) : les scripts de `app/static/js/`, dans l'ordre où
`index.html` les charge. Mis bout à bout, ils forment le programme que le navigateur exécute (mêmes variables
partagées) : un test qui cherche une fonction ou une clé de traduction la trouve quel que soit son fichier."""

import re
from functools import cache
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "app" / "static"


def scripts() -> list[Path]:
    """Les scripts chargés par la page du médecin, dans l'ordre de chargement."""
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    return [STATIC / src.removeprefix("/static/") for src in re.findall(r'<script src="([^"]+)"></script>', html)]


@cache
def source_js() -> str:
    return "\n".join(chemin.read_text(encoding="utf-8") for chemin in scripts())
