"""Démo complète en local pour tester l'application comme un médecin (étape 12.1).

    python -m tools.demo            # lance la démo (http://localhost:8001), la remplit si elle est vide
    python -m tools.demo --reset    # repart d'une démo neuve (efface demo.db)

Ou double-clic sur « Lancer la démo.bat » / « Remettre la démo à zéro.bat ». Base SÉPARÉE (`demo.db`) : la vraie base
`medscribe.db` et le `.env` ne sont jamais utilisés pour les données. IA simulée (aucun appel payant), audio traité
directement (sans Redis ni worker). Compte : demo@medscribe.dev (affiché sur la page de connexion).
"""

import argparse
import os
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
BASE = RACINE / "demo.db"
PORT = 8001


def environnement() -> dict[str, str]:
    """Variables de la démo : elles l'emportent sur le .env (pydantic-settings lit l'environnement en premier)."""
    return {
        "DATABASE_URL": f"sqlite:///{BASE.as_posix()}",
        "DEMO_MODE": "true",
        "LLM_BACKEND": "stub",
        "ANTHROPIC_API_KEY": "",  # même si la clé est dans le .env : jamais d'appel à la vraie IA ici
        "AUDIO_TRAITEMENT_LOCAL": "true",
        "REDIS_URL": "redis://127.0.0.1:1/0",  # pas de Redis : limiteur en mode dégradé (laisse passer)
        "RATE_LIMIT_ENABLED": "false",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reset", action="store_true", help="efface demo.db et recrée la démo")
    parser.add_argument("--sans-navigateur", action="store_true", help="n'ouvre pas le navigateur (vérifications)")
    args = parser.parse_args()
    env = {**os.environ, **environnement()}
    if args.reset and BASE.exists():
        BASE.unlink()
        print("Démo remise à zéro.")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=RACINE, env=env, check=True,
                   capture_output=True)
    os.environ.update(environnement())  # avant d'importer l'application (elle lit sa configuration à l'import)
    from app import demo_cabinet
    from app.database import SessionLocal

    with SessionLocal() as db:
        demo_cabinet.remplir(db)
    url = f"http://localhost:{PORT}/"
    print(f"Démo prête : {url}  (compte demo@medscribe.dev, mot de passe affiché sur la page). Ctrl+C pour arrêter.")
    if not args.sans_navigateur:
        threading.Thread(target=lambda: (time.sleep(2), webbrowser.open(url)), daemon=True).start()
    import uvicorn

    uvicorn.run("app.main:app", port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
