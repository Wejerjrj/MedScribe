"""Encrypted backups of the database (step 14.4c).

Everything MedScribe keeps (patients, consultations, record files, log) is in the database: a copy of the database is a copy
of everything. It is encrypted like the waiting audio (`crypto.FichierChiffre`, AES-GCM, file key encrypted by
`ENCRYPTION_KEY`): without the server's key, the copy says nothing, not even a patient name (the name and date of birth are
in clear text IN the database, see 14.1). The key is kept separately, see `docs/security/keys_en.md`.

Every night (`BACKUP_DIR` set): copy, then `controler` reopens the copy in a temporary database and reads back encrypted
data. The `BACKUP_KEEP` most recent are kept. The folder must be on another disk / another server than the database (hosting
provider, 14.5).

SQLite: consistent copy through SQLite's backup API. PostgreSQL: `pg_dump -Fc` / `pg_restore` (the password goes through the
environment, never through the arguments). Command line:
`python -m app.sauvegarde sauvegarder | controler FICHIER | restaurer FICHIER CIBLE`."""

import os
import sqlite3
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import Session

from app import crypto
from app.config import get_settings
from app.database import engine
from app.models import Doctor, Patient

MOTIF = "medscribe-*.sauvegarde"


def _ecrire_chiffre(chemin: Path, contenu: bytes) -> None:
    f = crypto.FichierChiffre(open(chemin, "wb"))  # noqa: SIM115 (fermé par close())
    f.write(contenu)
    f.close()


def _env_pg(url: URL) -> dict:
    return {**os.environ, "PGPASSWORD": url.password or ""}


def _args_pg(url: URL) -> list[str]:
    a = ["-h", url.host or "localhost", "-p", str(url.port or 5432)]
    return a + (["-U", url.username] if url.username else [])


def _copie_sqlite(url: URL) -> bytes:
    with tempfile.TemporaryDirectory() as d:
        copie = Path(d) / "copie.db"
        source = sqlite3.connect(url.database)
        dest = sqlite3.connect(copie)
        try:
            source.backup(dest)
        finally:
            dest.close()
            source.close()
        return copie.read_bytes()


def sauvegarder(dossier: str | Path, conserver: int | None = None, url: URL | None = None) -> Path:
    """Writes `medscribe-YYYYMMDD-HHMMSS.sauvegarde` into `dossier`, erases the oldest beyond `conserver`."""
    url = url or engine.url
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    if url.get_backend_name() == "sqlite":
        contenu = _copie_sqlite(url)
    else:
        r = subprocess.run(["pg_dump", "-Fc", *_args_pg(url), url.database], capture_output=True, env=_env_pg(url),
                           check=True)
        contenu = r.stdout
    chemin = dossier / f"medscribe-{datetime.now(UTC):%Y%m%d-%H%M%S}.sauvegarde"
    _ecrire_chiffre(chemin, contenu)
    garder = conserver if conserver is not None else get_settings().backup_keep
    for ancienne in sorted(dossier.glob(MOTIF))[:-garder] if garder > 0 else []:
        ancienne.unlink()
    return chemin


def restaurer(sauvegarde: str | Path, cible: str | Path, url: URL | None = None) -> None:
    """SQLite: writes the database into the file `cible` (which must not exist: a database is never overwritten).
    PostgreSQL: `cible` = address of a NEW, empty database."""
    url = url or engine.url
    contenu = crypto.lire_chiffre(sauvegarde)
    if url.get_backend_name() == "sqlite":
        with open(cible, "xb") as f:
            f.write(contenu)
        return
    destination = make_url(str(cible))
    subprocess.run(["pg_restore", *_args_pg(destination), "-d", destination.database, "--no-owner"],
                   input=contenu, capture_output=True, env=_env_pg(destination), check=True)


def controler(sauvegarde: str | Path) -> dict:
    """Proves the copy reads back: decrypted, reopened in a temporary database, intact, and a piece of encrypted data
    reads back in it with the server's key. Returns the number of doctors and patients. Raises an error otherwise."""
    if engine.url.get_backend_name() != "sqlite":
        contenu = crypto.lire_chiffre(sauvegarde)  # PostgreSQL: the content of a dump is read with pg_restore --list
        r = subprocess.run(["pg_restore", "--list"], input=contenu, capture_output=True, check=True)
        return {"medecins": None, "patients": None, "elements": len(r.stdout.splitlines())}
    with tempfile.TemporaryDirectory() as d:
        base = Path(d) / "relue.db"
        restaurer(sauvegarde, base)
        moteur = create_engine(f"sqlite:///{base}")
        try:
            with moteur.connect() as c:
                if c.exec_driver_sql("pragma integrity_check").scalar() != "ok":
                    raise RuntimeError("copie corrompue (integrity_check)")
            with Session(moteur) as db:
                medecins = db.scalar(select(func.count()).select_from(Doctor))
                patients = db.scalar(select(func.count()).select_from(Patient))
                premier = db.scalars(select(Patient).limit(1)).first()
                if premier is not None:
                    _ = premier.nom, premier.numero_identite  # reading (decryption): raises if the key is wrong
        finally:
            moteur.dispose()
    return {"medecins": medecins, "patients": patients}


def main(argv: list[str]) -> int:
    commande = argv[0] if argv else ""
    if commande == "sauvegarder":
        dossier = get_settings().backup_dir
        if not dossier:
            print("BACKUP_DIR est vide : dites où écrire la sauvegarde.")
            return 1
        f = sauvegarder(dossier)
        print(f"Sauvegarde écrite : {f} ; relecture : {controler(f)}")
        return 0
    if commande == "controler" and len(argv) == 2:
        print(controler(argv[1]))
        return 0
    if commande == "restaurer" and len(argv) == 3:
        restaurer(argv[1], argv[2])
        print("Restaurée.")
        return 0
    print(__doc__.split("Command line:")[1].strip())
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
