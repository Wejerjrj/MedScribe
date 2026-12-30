"""Step 20.1: screen touch-ups asked for by the owner on 28/10/2026 (with screenshots).

1. "My account": no more sentence under "My professional profile".     2. File: "תעודת זהות", without "מספר".
3. "Manual" tab: no more big empty space under the button (empty messages without height).
4. Messages: no more "simulation mode" banner.      5. The reading pane only exists for an open message.
6. Settings: no more subtitle.    7. The colour saves itself (like the theme), without a preview block or buttons.
8. Settings: no more small help sentence under the block titles."""

import json
import re
from pathlib import Path

from tests.interface import source_js
from tests.test_frontend import _fonction

STATIC = Path(__file__).resolve().parent.parent / "app" / "static"
SOURCE = source_js()
RETIREES = ["compte.profil_aide", "reglages.sous_titre", "messagerie.simulation", "messagerie.simulation_envoi",
            "messagerie.aide", "prise_rdv.aide", "reglages.archives_aide", "donnees.aide", "donnees.import_aide",
            "donnees.cabinet_aide", "couleur.aide"]


def test_removed_sentences_are_gone_from_the_screens_and_the_dictionaries():
    for cle in RETIREES:
        assert f'"{cle}"' not in SOURCE, cle
    for f in STATIC.glob("langues/*.json"):
        restes = [c for c in RETIREES if c in json.loads(f.read_text(encoding="utf-8"))]
        assert not restes, (f.name, restes)


def test_identity_number_is_written_without_the_word_number_in_hebrew():
    assert json.loads((STATIC / "langues" / "he.json").read_text(encoding="utf-8"))["dossier.tz"] == "תעודת זהות"


def test_an_empty_message_takes_no_room():
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    assert re.search(r"\.msg:empty\s*\{[^}]*min-height:\s*0[^}]*margin:\s*0", css)


def test_the_reading_pane_exists_only_for_an_open_message():
    corps = _fonction(SOURCE, "async function viewMessagerie(")
    assert "ouvert === null ? null : volet" in corps


def test_the_colour_is_saved_by_itself_without_preview_or_buttons():
    corps = _fonction(SOURCE, "function panneauCouleur(")
    assert "apercu-couleur" not in corps and 'tr("commun.enregistrer")' not in corps and 'tr("commun.annuler")' not in corps
    assert "setTimeout(enregistrer" in corps and '"/auth/reglages"' in corps and 'tr("couleur.origine")' in corps
