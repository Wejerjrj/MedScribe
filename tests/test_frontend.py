"""L'interface (app/static/app.js) doit au moins être du JavaScript valide : une erreur de syntaxe = page blanche."""

import re
from pathlib import Path

import esprima

STATIC = Path(__file__).parent.parent / "app" / "static"


def test_app_js_is_valid_javascript():
    source = (STATIC / "app.js").read_text(encoding="utf-8")
    # esprima 4 s'arrête à ES2017 : « catch { » sans variable (ES2019, accepté par tous les navigateurs actuels)
    # est réécrit pour l'analyse uniquement.
    esprima.parseScript(re.sub(r"catch\s*\{", "catch (_e) {", source))


def test_no_inner_html_in_frontend():
    """Règle du projet : jamais d'innerHTML (risque d'injection de code via les données des patients)."""
    assert "innerHTML" not in (STATIC / "app.js").read_text(encoding="utf-8").replace("Aucun innerHTML", "")
