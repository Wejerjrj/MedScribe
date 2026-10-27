"""Démo complète en local pour tester l'application comme un médecin (étapes 12.1, 12.15d et 13.3).

    python -m tools.demo            # lance la démo du cabinet israélien (http://localhost:8001), la remplit si vide
    python -m tools.demo --reset    # repart d'une démo neuve (efface demo.db)
    python -m tools.demo --riche    # + beaucoup de données partout (étape 18.2 : ~60 patients, agenda plein, e-mails…)

Ou double-clic sur « Lancer la démo.bat » / « Remettre la démo à zéro.bat ». Base SÉPARÉE (`demo.db`) : la vraie base
`medscribe.db` et le `.env` ne sont jamais utilisés pour les données. IA simulée (aucun appel payant), audio traité
directement (sans Redis ni worker). Compte : demo@medscribe.dev (affiché sur la page de connexion). Une ancienne demo.db
qui contient le cabinet de Paris (supprimé en 13.3) est recréée avec le cabinet israélien.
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


def environnement(base: Path = BASE) -> dict[str, str]:
    """Variables de la démo : elles l'emportent sur le .env (pydantic-settings lit l'environnement en premier)."""
    return {
        "DATABASE_URL": f"sqlite:///{Path(base).as_posix()}",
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
    parser.add_argument("--sans-navigateur", action="store_true", help="n'ouvre pas le navigateur (vérifications)")
    parser.add_argument("--riche", action="store_true", help="ajoute beaucoup de données partout (app/demo_volume.py)")
    # Un ancien serveur de démo tient encore le port 8001 et `demo.db` (verrouillée sous Windows) : en lancer une neuve
    # ailleurs, sans y toucher.
    parser.add_argument("--port", type=int, default=PORT, help=f"port du serveur (défaut : {PORT})")
    parser.add_argument("--base", type=Path, default=BASE, help="fichier de la base de démo (défaut : demo.db)")
    return parser.parse_args(args)


def cabinet_a_remplacer(base: Path) -> bool:
    """Vrai si `base` contient déjà le compte de démo, mais d'un ancien cabinet (Paris, supprimé en 13.3) :
    `demo_cabinet.remplir` ne remplit qu'une fois, la démo resterait donc l'ancienne. Reconnu à la ville du cabinet
    (pas au pays : la colonne a disparu en 13.5d). Lu avec sqlite3 (l'application n'est pas encore importée : elle
    lit sa configuration à l'import), en lecture seule, sur une base déjà migrée."""
    if not base.exists():
        return False
    from app.demo import DEMO_EMAIL
    from app.demo_cabinet_il import MEDECIN

    try:
        with closing(sqlite3.connect(f"file:{base.as_posix()}?mode=ro", uri=True)) as cx:
            ligne = cx.execute("SELECT ville FROM doctors WHERE email = ?", (DEMO_EMAIL,)).fetchone()
    except sqlite3.DatabaseError:  # base neuve ou pas encore migrée : elle sera remplie
        return False
    return ligne is not None and ligne[0] != MEDECIN["ville"]


def migrer() -> None:
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=RACINE, env=dict(os.environ),
                   check=True, capture_output=True)


def main() -> None:
    args = arguments()
    base = args.base.resolve()
    os.environ.update(environnement(base))  # avant d'importer l'application (elle lit sa configuration à l'import)
    if args.reset and base.exists():
        base.unlink()
        print("Démo remise à zéro.")
    migrer()  # d'abord : une très ancienne démo n'a pas encore toutes les colonnes
    if cabinet_a_remplacer(base):
        base.unlink()
        print("La démo contenait l'ancien cabinet de Paris : elle est recréée avec le cabinet israélien.")
        migrer()
    from app import demo_cabinet
    from app.database import SessionLocal

    with SessionLocal() as db:
        demo_cabinet.remplir(db)
        if args.riche:
            from app import demo_volume

            if demo_volume.remplir_volume(db):
                print("Démo riche ajoutée (patients, agenda, e-mails…).")
    url = f"http://localhost:{args.port}/"
    print(f"Démo prête : {url}  (compte demo@medscribe.dev, mot de passe affiché sur la page). Ctrl+C pour arrêter.")
    from app.demo_cabinet_il import ESPACE, PATIENTS

    tz = next(d["tz"] for d in PATIENTS if d["nom"] == ESPACE["nom"])
    print(f"Espace patient (démo) : {url}patient/{ESPACE['lien']}  (ת״ז {tz} ; le code s'affiche à l'écran)")
    if not args.sans_navigateur:
        threading.Thread(target=lambda: (time.sleep(2), webbrowser.open(url)), daemon=True).start()
    import uvicorn

    uvicorn.run("app.main:app", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
