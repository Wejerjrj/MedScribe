"""Step 19.4 (improvement no. 8 of the full trial 18.3): "Remove" is no longer next to "Edit the record".

On a phone, a finger could touch "Remove" while aiming at "Edit" (the confirmation already existed). The button is put
away in a "⋯" menu (<details> element: keyboard and screen reader without extra code), with a label that says what it
does: "Remove the record"."""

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
    """Seen in 19.4: `var(--card)` did not exist (transparent background, without any visible error). A variable is used
    only if the style sheet, the interface or `couleurs.py` (site hue) defines it."""
    import re
    from pathlib import Path

    static = Path(__file__).resolve().parent.parent / "app" / "static"
    css = "".join(f.read_text(encoding="utf-8") for f in static.glob("*.css"))
    code = "".join(f.read_text(encoding="utf-8") for f in [*static.glob("js/*.js"), *static.glob("*.js"),
                                                            static.parent / "couleurs.py"])
    definies = set(re.findall(r"(--[a-z0-9-]+)\s*:", css)) | set(re.findall(r"[\"'](--[a-z0-9-]+)[\"']", code))
    assert set(re.findall(r"var\((--[a-z0-9-]+)", css + code)) <= definies
