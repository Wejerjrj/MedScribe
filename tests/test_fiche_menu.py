"""Étape 19.4 (amélioration n° 8 de l'essai complet 18.3) : « Supprimer » n'est plus à côté de « Modifier le dossier ».

Sur téléphone, un doigt pouvait toucher « Supprimer » en visant « Modifier » (la confirmation existait déjà). Le bouton
est rangé dans un menu « ⋯ » (élément <details> : clavier et lecteur d'écran sans code en plus), avec un libellé qui dit
ce qu'il fait : « Supprimer le dossier »."""

from tests.interface import source_js
from tests.test_frontend import _fonction


def test_delete_is_inside_the_more_actions_menu():
    corps = _fonction(source_js(), "async function viewPatient(")
    actions = corps[corps.index('"row fiche-actions"'):corps.index("bandeauAllergies(p)")]
    menu = actions[actions.index('"plus-actions"'):]
    assert 'tr("patient.plus_actions")' in menu and 'tr("patient.supprimer_dossier")' in menu
    assert 'method: "DELETE"' in menu and 'confirm(tr("patient.supprimer_confirmation"))' in menu
    avant_menu = actions[:actions.index('"plus-actions"')]
    assert "DELETE" not in avant_menu and "btn danger" not in avant_menu


def test_every_css_variable_used_is_defined():
    """Vu en 19.4 : `var(--card)` n'existait pas (fond transparent, sans erreur visible). Une variable s'utilise
    seulement si la feuille de style, l'interface ou `couleurs.py` (teinte du site) la définit."""
    import re
    from pathlib import Path

    static = Path(__file__).resolve().parent.parent / "app" / "static"
    css = "".join(f.read_text(encoding="utf-8") for f in static.glob("*.css"))
    code = "".join(f.read_text(encoding="utf-8") for f in [*static.glob("js/*.js"), *static.glob("*.js"),
                                                            static.parent / "couleurs.py"])
    definies = set(re.findall(r"(--[a-z0-9-]+)\s*:", css)) | set(re.findall(r"[\"'](--[a-z0-9-]+)[\"']", code))
    assert set(re.findall(r"var\((--[a-z0-9-]+)", css + code)) <= definies
