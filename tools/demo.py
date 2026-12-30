"""Full local demo to try the application as a doctor (steps 12.1, 12.15d and 13.3).

    python -m tools.demo            # starts the Israeli practice demo (http://localhost:8001), fills it if empty
    python -m tools.demo --reset    # starts again from a new demo (erases demo.db)
    python -m tools.demo --riche    # + lots of data everywhere (step 18.2: ~60 patients, full calendar, e-mails…)

Or double-click "Lancer la démo.bat" / "Remettre la démo à zéro.bat". SEPARATE database (`demo.db`): the real database
`medscribe.db` and the `.env` are never used for data. Simulated AI (no paid call), audio processed directly (without Redis
or a worker). Account: demo@medscribe.dev (shown on the login page). An old demo.db that contains the earlier French practice
(removed in 13.3) is recreated with the Israeli practice.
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
    """Demo variables: they win over the .env (pydantic-settings reads the environment first)."""
    return {
        "DATABASE_URL": f"sqlite:///{Path(base).as_posix()}",
        "DEMO_MODE": "true",
        "LLM_BACKEND": "stub",
        "ANTHROPIC_API_KEY": "",  # even if the key is in the .env: never a call to the real AI here
        "AUDIO_TRAITEMENT_LOCAL": "true",
        "REDIS_URL": "redis://127.0.0.1:1/0",  # no Redis: limiter in degraded mode (lets everything through)
        "RATE_LIMIT_ENABLED": "false",
    }


CLES = ("SECRET_KEY", "ENCRYPTION_KEY")


def _cles_du_fichier_env(fichier_env: Path) -> set[str]:
    """Names of the keys that the .env file gives a non-empty value."""
    if not fichier_env.exists():
        return set()
    trouvees = set()
    for ligne in fichier_env.read_text(encoding="utf-8").splitlines():
        nom, egal, valeur = ligne.strip().partition("=")
        if egal and nom.strip() in CLES and valeur.strip().strip("\"'"):
            trouvees.add(nom.strip())
    return trouvees


def cles_de_demo(base: Path = BASE, fichier_env: Path = RACINE / ".env") -> dict[str, str]:
    """Keys for a clone that has no .env (for example an interviewer trying the project).

    The application refuses to start without SECRET_KEY and ENCRYPTION_KEY. When neither the environment nor the
    .env gives them, the demo makes random ones ONCE and keeps them in `demo.keys` next to its base (never committed:
    `*.keys` in .gitignore), so the encrypted demo base stays readable at the next launch. When the .env has them
    (the owner's computer), nothing changes."""
    deja = {nom for nom in CLES if os.environ.get(nom)} | _cles_du_fichier_env(fichier_env)
    if deja >= set(CLES):
        return {}
    import json
    import secrets

    from cryptography.fernet import Fernet

    fichier = Path(base).with_suffix(".keys")
    if fichier.exists():
        return json.loads(fichier.read_text(encoding="utf-8"))
    cles = {"SECRET_KEY": secrets.token_urlsafe(48), "ENCRYPTION_KEY": Fernet.generate_key().decode()}
    fichier.write_text(json.dumps(cles), encoding="utf-8")
    return cles


def arguments(args: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reset", action="store_true", help="efface demo.db et recrée la démo")
    parser.add_argument("--sans-navigateur", action="store_true", help="n'ouvre pas le navigateur (vérifications)")
    parser.add_argument("--riche", action="store_true", help="ajoute beaucoup de données partout (app/demo_volume.py)")
    # An old demo server still holds port 8001 and `demo.db` (locked on Windows): start a new one elsewhere, without touching
    # it.
    parser.add_argument("--port", type=int, default=PORT, help=f"port du serveur (défaut : {PORT})")
    parser.add_argument("--base", type=Path, default=BASE, help="fichier de la base de démo (défaut : demo.db)")
    from app.langues import LANGUES

    parser.add_argument("--langue", choices=LANGUES, default="he",
                        help="interface language of the demo account (default: he; 'en' for English)")
    return parser.parse_args(args)


def choisir_langue(db, langue: str) -> None:
    """Sets the interface language of the demo account (the clinic's data stays as it is)."""
    from app.demo import DEMO_EMAIL
    from app.models import Doctor

    db.query(Doctor).filter_by(email=DEMO_EMAIL).update({"langue": langue})
    db.commit()


def cabinet_a_remplacer(base: Path) -> bool:
    """True if `base` already contains the demo account, but from an old practice (the French one, removed in 13.3):
    `demo_cabinet.remplir` fills only once, so the demo would stay the old one. Recognised by the practice's city (not
    by the country: the column disappeared in 13.5d). Read with sqlite3 (the application is not imported yet: it reads
    its configuration on import), read-only, on a database already migrated."""
    if not base.exists():
        return False
    from app.demo import DEMO_EMAIL
    from app.demo_cabinet_il import MEDECIN

    try:
        with closing(sqlite3.connect(f"file:{base.as_posix()}?mode=ro", uri=True)) as cx:
            ligne = cx.execute("SELECT ville FROM doctors WHERE email = ?", (DEMO_EMAIL,)).fetchone()
    except sqlite3.DatabaseError:  # new database or not migrated yet: it will be filled
        return False
    return ligne is not None and ligne[0] != MEDECIN["ville"]


def migrer() -> None:
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=RACINE, env=dict(os.environ),
                   check=True, capture_output=True)


def main() -> None:
    args = arguments()
    base = args.base.resolve()
    os.environ.update(environnement(base))  # before importing the application (it reads its configuration on import)
    if args.reset and base.exists():
        base.unlink()
        base.with_suffix(".keys").unlink(missing_ok=True)  # a new demo base can get new keys
        print("Démo remise à zéro.")
    os.environ.update(cles_de_demo(base))  # a clone without .env (interviewer): the demo's own keys
    migrer()  # first: a very old demo does not have all the columns yet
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
        choisir_langue(db, args.langue)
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
