"""Scripts Python écrits dans des chaînes des outils (`tools/apercu_ui.py` les lance dans un autre processus) : ni ruff
ni les tests ne les importent. Vu en 18.5d : une fonction déplacée cassait en silence 8 écrans de l'aperçu."""

import ast
import importlib
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent


def imports_introuvables(source: str) -> list[str]:
    """Chaque `from app... import nom` d'un script embarqué doit exister."""
    manquants = []
    for noeud in ast.walk(ast.parse(source)):
        if not (isinstance(noeud, ast.Constant) and isinstance(noeud.value, str) and "from app" in noeud.value):
            continue
        try:
            script = ast.parse(noeud.value)
        except SyntaxError:
            continue  # texte qui cite du code sans en être
        for imp in ast.walk(script):
            if isinstance(imp, ast.ImportFrom) and (imp.module or "").split(".")[0] == "app":
                module = importlib.import_module(imp.module)
                manquants += [f"{imp.module}.{a.name}" for a in imp.names if not _existe(module, a.name)]
    return manquants


def _existe(module, nom: str) -> bool:
    """Un nom du module, ou un sous-module (`from app import llm`)."""
    if hasattr(module, nom):
        return True
    try:
        importlib.import_module(f"{module.__name__}.{nom}")
        return True
    except ImportError:
        return False


def test_the_scripts_run_by_the_tools_import_only_existing_names():
    for outil in ("tools/apercu_ui.py", "tools/demo.py", "tools/video.py"):
        assert imports_introuvables((RACINE / outil).read_text(encoding="utf-8")) == [], outil


def test_a_moved_function_is_caught():
    assert imports_introuvables('S = """\nfrom app.liens import empreinte\n"""') == ["app.liens.empreinte"]
