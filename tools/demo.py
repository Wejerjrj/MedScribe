"""Démo complète en local pour tester l'application comme un médecin (étapes 12.1 et 12.15d).

    python -m tools.demo            # lance la démo du cabinet israélien (http://localhost:8001), la remplit si vide
    python -m tools.demo --reset    # repart d'une démo neuve (efface demo.db)
    python -m tools.demo --pays FR  # le cabinet français (Paris) à la place

Ou double-clic sur « Lancer la démo.bat » / « Remettre la démo à zéro.bat ». Base SÉPARÉE (`demo.db`) : la vraie base
`medscribe.db` et le `.env` ne sont jamais utilisés pour les données. IA simulée (aucun appel payant), audio traité
directement (sans Redis ni worker). Compte : demo@medscribe.dev (affiché sur la page de connexion). Une demo.db qui
contient le cabinet d'un autre pays (celle d'avant 12.15d : Paris) est recréée avec le cabinet demandé.
"""

import argparse
import os
import sqlite3
import subprocess
import sys
import threading
import time
import webbrowser
from contextlib import closing
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
BASE = RACINE / "demo.db"
PORT = 8001
PAYS = ("IL", "FR")  # le premier est celui de la démo (choix du propriétaire, 12.15c) ; voir demo_cabinet.CABINETS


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


def arguments(args: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reset", action="store_true", help="efface demo.db et recrée la démo")
    parser.add_argument("--pays", choices=PAYS, default=PAYS[0], help="cabinet de la démo (Israël par défaut)")
    parser.add_argument("--sans-navigateur", action="store_true", help="n'ouvre pas le navigateur (vérifications)")
    return parser.parse_args(args)


def cabinet_a_remplacer(base: Path, pays: str) -> bool:
    """Vrai si `base` contient déjà le compte de démo, mais pour un autre pays : `demo_cabinet.remplir` ne remplit
    qu'une fois, la démo resterait donc celle de l'autre pays. Lu avec sqlite3 (l'application n'est pas encore
    importée : elle lit sa configuration à l'import), en lecture seule, sur une base déjà migrée."""
    if not base.exists():
        return False
    from app.demo import DEMO_EMAIL

    try:
        with closing(sqlite3.connect(f"file:{base.as_posix()}?mode=ro", uri=True)) as cx:
            ligne = cx.execute("SELECT pays FROM doctors WHERE email = ?", (DEMO_EMAIL,)).fetchone()
    except sqlite3.DatabaseError:  # base neuve ou pas encore migrée : elle sera remplie
        return False
    return ligne is not None and ligne[0] != pays


def migrer() -> None:
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=RACINE, env=dict(os.environ),
                   check=True, capture_output=True)


def main() -> None:
    args = arguments()
    os.environ.update(environnement())  # avant d'importer l'application (elle lit sa configuration à l'import)
    if args.reset and BASE.exists():
        BASE.unlink()
        print("Démo remise à zéro.")
    migrer()  # d'abord : une démo d'avant 12.8 n'a pas encore la colonne `pays` (la migration y met « FR »)
    if cabinet_a_remplacer(BASE, args.pays):
        BASE.unlink()
        print(f"La démo contenait le cabinet d'un autre pays : elle est recréée (cabinet {args.pays}).")
        migrer()
    from app import demo_cabinet
    from app.database import SessionLocal

    with SessionLocal() as db:
        demo_cabinet.remplir(db, args.pays)
    url = f"http://localhost:{PORT}/"
    print(f"Démo prête : {url}  (compte demo@medscribe.dev, mot de passe affiché sur la page). Ctrl+C pour arrêter.")
    if not args.sans_navigateur:
        threading.Thread(target=lambda: (time.sleep(2), webbrowser.open(url)), daemon=True).start()
    import uvicorn

    uvicorn.run("app.main:app", port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
