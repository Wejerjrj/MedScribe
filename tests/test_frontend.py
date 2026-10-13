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


def test_no_html_injection_sinks_in_frontend():
    """Règle du projet : jamais d'insertion de HTML brut (risque d'injection de code via les données des patients).
    Tout passe par h() / textContent. On cherche les usages dans le code, pas les mentions dans les commentaires."""
    source = (STATIC / "app.js").read_text(encoding="utf-8")
    for dangereux in (".innerHTML", ".outerHTML", "insertAdjacentHTML", "document.write"):
        assert dangereux not in source, dangereux


def test_no_hardcoded_colors_in_javascript():
    """Les couleurs vivent dans style.css (variables, mode sombre) : une couleur écrite en dur dans app.js casse le
    mode sombre (c'était le cas du chat de Jarvis et du bandeau des allergies)."""
    source = (STATIC / "app.js").read_text(encoding="utf-8")
    assert re.findall(r"#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?\b", source) == []


def test_logout_removes_jarvis_conversation():
    """Poste partagé au cabinet : le médecin suivant ne doit pas lire la conversation (et les patients) du précédent."""
    source = (STATIC / "app.js").read_text(encoding="utf-8")
    debut = source.index("function logout(")
    corps = source[debut:source.index("\n}\n", debut)]
    assert 'getElementById("jarvis-widget")' in corps and ".remove()" in corps
