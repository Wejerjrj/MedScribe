"""Step 19.6 (improvement no. 6 of the full trial 18.3): a calm home screen when there are many tasks.

With 17 tasks, the list made the home screen much longer (seen on the rich demo). They are grouped "Overdue", "Today",
"Later", "Done today"; each group shows 5, the rest is folded ("See the N others", native <details> element). Nothing is
hidden without saying so: the title of each group gives its count."""

from tests.interface import source_js
from tests.test_frontend import _fonction


def test_tasks_are_grouped_and_folded_beyond_five():
    source = source_js()
    corps = _fonction(source, "function panneauTaches(")
    for cle in ("taches.groupe_retard", "taches.groupe_aujourdhui", "taches.groupe_plus_tard", "taches.groupe_faites"):
        assert f'"{cle}"' in corps, cle
    groupe = _fonction(source, "function groupeTaches(")
    assert "TACHES_VISIBLES" in groupe and '"details"' in groupe and 'tr("taches.voir_autres"' in groupe
    assert "const TACHES_VISIBLES = 5;" in source
