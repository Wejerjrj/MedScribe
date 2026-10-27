"""Étape 19.6 (amélioration n° 6 de l'essai complet 18.3) : un accueil calme quand il y a beaucoup de tâches.

Avec 17 tâches, la liste allongeait beaucoup l'accueil (vu sur la démo riche). Elles sont groupées « En retard »,
« Aujourd'hui », « Plus tard », « Faites aujourd'hui » ; chaque groupe en montre 5, le reste est replié (« Voir les N
autres », élément <details> natif). Rien n'est caché sans le dire : le titre de chaque groupe donne son nombre."""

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
