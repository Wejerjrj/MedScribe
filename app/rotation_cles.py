"""Step 14.3f: re-encrypt the whole database with the current key, to be able to remove an old key.

Full procedure (backup copy, order of restarts): docs/security/keys_en.md. In short:
1. ENCRYPTION_KEY = the new key, ENCRYPTION_OLD_KEYS = the old one; restart the API AND the worker;
2. `python -m app.rotation_cles`: every value still encrypted with an old key is re-encrypted;
3. `python -m app.rotation_cles --verifier` answers "can be removed": take the old key out, restart.

Safe while doctors are working: a value is replaced only if it has not changed since it was read (otherwise the application
has just rewritten it, so with the current key); one batch at a time, each in its own transaction (a cut in the middle leaves
a readable database: running it again is enough). Tokens are re-encrypted as they are (`MultiFernet.rotate`), without going
back through the text or the JSON. A value that no key reads is never touched. The fingerprints of e-mail addresses (patients
16.5b, senders 16.5c) derive from the key: they are recomputed with the current key (the search tries all known keys in the
meantime, nothing is lost during the rotation).
"""

import argparse
from dataclasses import dataclass

from cryptography.fernet import InvalidToken
from sqlalchemy import Column, Connection, Engine, Table, select, type_coerce, update

import app.models  # noqa: F401  (toutes les tables déclarées dans Base.metadata)
from app import crypto
from app.crypto import EncryptedBytes, EncryptedJSON, EncryptedText
from app.database import Base
from app.database import engine as engine_app
from app.models import Courriel, DemandeRendezVous, Patient

LOT = 200
LOT_BINAIRE = 5  # record files and audio: up to ~20 MB per value


@dataclass
class Bilan:
    a_jour: int = 0  # already encrypted with the current key
    rechiffrees: int = 0
    ancienne_cle: int = 0  # still encrypted with an old key (counted by --verifier)
    illisibles: int = 0  # no known key reads them: never touched
    modifiees: int = 0  # rewritten by the application during the rotation: left as they are

    @property
    def ok(self) -> bool:
        """Everything reads with the current key alone: the old keys can be removed."""
        return self.ancienne_cle == 0 and self.illisibles == 0 and self.modifiees == 0


def colonnes_chiffrees() -> list[tuple[Table, Column]]:
    return [(table, colonne) for table in Base.metadata.sorted_tables for colonne in table.columns
            if isinstance(colonne.type, (EncryptedText, EncryptedBytes, EncryptedJSON))]


def _brute(colonne: Column):
    """The column as it is stored (encrypted token): neither decrypted when read nor encrypted when written."""
    return type_coerce(colonne, colonne.type.impl)


def _remplacer(conn: Connection, table: Table, colonne: Column, ident, ancien, nouveau) -> bool:
    """Replaces the token `ancien` with `nouveau`, only if it is still there (otherwise: False, nothing is written)."""
    (cle,) = table.primary_key.columns
    resultat = conn.execute(update(table).where(cle == ident, _brute(colonne) == ancien)
                            .values({colonne.name: type_coerce(nouveau, colonne.type.impl)}))
    return resultat.rowcount == 1


def rechiffrer(engine: Engine | None = None, verifier: bool = False, lot: int | None = None) -> Bilan:
    """Re-encrypts with the current key everything an old key encrypted; `verifier`: count only."""
    engine = engine or engine_app
    actuelle, toutes = crypto.cles()
    bilan = Bilan()
    for table, colonne in colonnes_chiffrees():
        (cle,) = table.primary_key.columns  # a single primary key column per table (otherwise: an error here)
        binaire = isinstance(colonne.type, EncryptedBytes)
        taille = lot or (LOT_BINAIRE if binaire else LOT)
        dernier = None
        while True:
            requete = select(cle, _brute(colonne)).where(colonne.is_not(None)).order_by(cle).limit(taille)
            if dernier is not None:
                requete = requete.where(cle > dernier)
            with engine.begin() as conn:
                lignes = conn.execute(requete).all()
                for ident, valeur in lignes:
                    jeton = bytes(valeur) if binaire else valeur.encode()
                    try:
                        actuelle.decrypt(jeton)
                        bilan.a_jour += 1
                        continue
                    except InvalidToken:
                        pass
                    try:
                        nouveau = toutes.rotate(jeton)
                    except InvalidToken:
                        bilan.illisibles += 1
                        continue
                    if verifier:
                        bilan.ancienne_cle += 1
                    elif _remplacer(conn, table, colonne, ident, valeur, nouveau if binaire else nouveau.decode()):
                        bilan.rechiffrees += 1
                    else:
                        bilan.modifiees += 1
            if len(lignes) < taille:
                break
            dernier = lignes[-1][0]
    _empreintes(engine, verifier, bilan)
    return bilan


# (table, column of the encrypted address, column of its fingerprint): app/crypto.py, `empreinte_email`.
EMPREINTES = (("patients", "email", "email_empreinte"), ("courriels", "expediteur", "expediteur_empreinte"),
              ("courriels", "destinataire", "destinataire_empreinte"),
              ("demandes_rdv", "telephone", "telephone_empreinte"))  # 16.7c
_TABLES = {"patients": Patient.__table__, "courriels": Courriel.__table__,
           "demandes_rdv": DemandeRendezVous.__table__}


def _empreintes(engine: Engine, verifier: bool, bilan: Bilan) -> None:
    """Fingerprint of each address recomputed with the current key. An address changed in the meantime by the application
    is left alone: its new fingerprint is already that of the current key."""
    _, toutes = crypto.cles()
    for nom, col_adresse, col_empreinte in EMPREINTES:
        table = _TABLES[nom]
        adresse, empreinte_col = table.c[col_adresse], table.c[col_empreinte]
        dernier = None
        while True:
            requete = (select(table.c.id, table.c.doctor_id, _brute(adresse), empreinte_col)
                       .where(adresse.is_not(None)).order_by(table.c.id).limit(LOT))
            if dernier is not None:
                requete = requete.where(table.c.id > dernier)
            with engine.begin() as conn:
                lignes = conn.execute(requete).all()
                for ident, doctor_id, jeton, empreinte in lignes:
                    try:
                        valeur = toutes.decrypt(jeton.encode()).decode()
                    except InvalidToken:
                        continue  # already counted among the unreadable values
                    juste = crypto.empreinte_email(doctor_id, valeur)
                    if empreinte == juste:
                        bilan.a_jour += 1
                    elif verifier:
                        bilan.ancienne_cle += 1
                    elif conn.execute(update(table).where(table.c.id == ident, _brute(adresse) == jeton)
                                      .values({col_empreinte: juste})).rowcount == 1:
                        bilan.rechiffrees += 1
            if len(lignes) < LOT:
                break
            dernier = lignes[-1][0]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.rotation_cles",
                                     description="Rechiffre la base avec la clé actuelle (ENCRYPTION_KEY).")
    parser.add_argument("--verifier", action="store_true", help="compter seulement, sans rien modifier")
    args = parser.parse_args(argv)
    bilan = rechiffrer(verifier=args.verifier)
    print(f"Valeurs déjà chiffrées avec la clé actuelle : {bilan.a_jour}.")
    if not args.verifier:
        print(f"Valeurs rechiffrées avec la clé actuelle : {bilan.rechiffrees}.")
    if bilan.ancienne_cle:
        print(f"Encore chiffrées avec une ancienne clé : {bilan.ancienne_cle}. Lancer `python -m app.rotation_cles` "
              "(sans --verifier) ; ne retirer aucune ancienne clé avant.")
    if bilan.modifiees:
        print(f"Modifiées par l'application pendant la rotation : {bilan.modifiees}. Relancer "
              "`python -m app.rotation_cles --verifier`.")
    if bilan.illisibles:
        print(f"ILLISIBLES avec toutes les clés connues : {bilan.illisibles}. Ne retirer AUCUNE clé ; retrouver "
              "la clé qui les a chiffrées dans la copie de secours (docs/security/keys_en.md).")
    if bilan.ok:
        print("Tout se lit avec la clé actuelle : l'ancienne clé peut être retirée de ENCRYPTION_OLD_KEYS (la garder "
              "dans la copie de secours tant qu'il existe des sauvegardes faites avant la rotation).")
    return 0 if bilan.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
