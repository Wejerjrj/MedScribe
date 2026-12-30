"""The Docker image installs only `requirements.txt` (not `requirements-dev.txt`): every package imported by `app/` must
be there. `httpx` (app/ses.py, app/push.py) was not: the image's API did not start (seen at the 1st real Docker trial,
on 28/10). Covers only direct imports: a dependency that a package forgets to declare (`requests` of faster-whisper)
only shows in the image (`docker compose up --build`)."""

import ast
import re
import sys
from importlib.metadata import packages_distributions
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
# Imported directly but always installed by a package of requirements.txt (seen in the image): not to pin separately, at the
# risk of contradicting the version that package requires.
VIENT_AVEC = {"numpy": "faster-whisper (ctranslate2)", "starlette": "fastapi"}


def normaliser(nom: str) -> str:
    return re.sub(r"[-_.]+", "-", nom).lower()


def paquets_requis() -> set[str]:
    lignes = (RACINE / "requirements.txt").read_text(encoding="utf-8").splitlines()
    return {normaliser(re.split(r"[=<>\[ ;#]", ligne.strip(), maxsplit=1)[0])
            for ligne in lignes if ligne.strip() and not ligne.lstrip().startswith("#")}


def modules_importes() -> dict[str, str]:
    """Module de premier niveau → un fichier de `app/` qui l'importe."""
    vus: dict[str, str] = {}
    for fichier in (RACINE / "app").rglob("*.py"):
        for noeud in ast.walk(ast.parse(fichier.read_text(encoding="utf-8"))):
            if isinstance(noeud, ast.Import):
                noms = [a.name for a in noeud.names]
            elif isinstance(noeud, ast.ImportFrom) and noeud.level == 0 and noeud.module:
                noms = [noeud.module]
            else:
                continue
            for nom in noms:
                vus.setdefault(nom.split(".")[0], str(fichier.relative_to(RACINE)))
    return vus


def test_every_package_imported_by_the_app_is_in_requirements_txt():
    requis = paquets_requis()
    distributions = packages_distributions()
    manquants = []
    for module, fichier in sorted(modules_importes().items()):
        if module == "app" or module in sys.stdlib_module_names or module in VIENT_AVEC:
            continue
        noms = {normaliser(d) for d in distributions.get(module, [])}
        assert noms, f"{module} (importé par {fichier}) : paquet inconnu de cet environnement"
        if not noms & requis:
            manquants.append(f"{module} ({fichier}) → à ajouter à requirements.txt : {sorted(noms)}")
    assert not manquants, "\n".join(manquants)
