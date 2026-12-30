"""Étape 14.3f : rechiffrer toute la base avec la clé actuelle, pour pouvoir retirer une ancienne clé.

Procédure complète (copie de secours, ordre des redémarrages) : docs/security/keys_en.md. En bref :
1. ENCRYPTION_KEY = la nouvelle clé, ENCRYPTION_OLD_KEYS = l'ancienne ; redémarrer l'API ET le worker ;
2. `python -m app.rotation_cles` : chaque valeur encore chiffrée avec une ancienne clé est rechiffrée ;
3. `python -m app.rotation_cles --verifier` répond « peut être retirée » : enlever l'ancienne clé, redémarrer.

Sans danger pendant que les médecins travaillent : une valeur n'est remplacée que si elle n'a pas changé depuis sa
lecture (sinon l'application vient de la réécrire, donc avec la clé actuelle) ; un lot à la fois, chacun dans sa
transaction (une coupure au milieu laisse une base lisible : relancer suffit). Les jetons sont rechiffrés tels quels
(`MultiFernet.rotate`), sans repasser par le texte ou le JSON. Une valeur qu'aucune clé ne lit n'est jamais touchée.
Les empreintes des adresses e-mail (patients 16.5b, expéditeurs 16.5c) dérivent de la clé : elles sont recalculées avec
la clé actuelle (la recherche essaie toutes les clés connues entre-temps, rien ne se perd pendant la rotation).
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
LOT_BINAIRE = 5  # fichiers du dossier et audio : jusqu'à ~20 Mo par valeur


@dataclass
class Bilan:
    a_jour: int = 0  # déjà chiffrées avec la clé actuelle
    rechiffrees: int = 0
    ancienne_cle: int = 0  # encore chiffrées avec une ancienne clé (comptées par --verifier)
    illisibles: int = 0  # aucune clé connue ne les lit : jamais touchées
    modifiees: int = 0  # réécrites par l'application pendant la rotation : laissées telles quelles

    @property
    def ok(self) -> bool:
        """Tout se lit avec la seule clé actuelle : les anciennes clés peuvent être retirées."""
        return self.ancienne_cle == 0 and self.illisibles == 0 and self.modifiees == 0


def colonnes_chiffrees() -> list[tuple[Table, Column]]:
    return [(table, colonne) for table in Base.metadata.sorted_tables for colonne in table.columns
            if isinstance(colonne.type, (EncryptedText, EncryptedBytes, EncryptedJSON))]


def _brute(colonne: Column):
    """La colonne telle qu'elle est stockée (jeton chiffré) : ni déchiffrée à la lecture, ni chiffrée à l'écriture."""
    return type_coerce(colonne, colonne.type.impl)


def _remplacer(conn: Connection, table: Table, colonne: Column, ident, ancien, nouveau) -> bool:
    """Remplace le jeton `ancien` par `nouveau`, seulement s'il est toujours là (sinon : False, rien n'est écrit)."""
    (cle,) = table.primary_key.columns
    resultat = conn.execute(update(table).where(cle == ident, _brute(colonne) == ancien)
                            .values({colonne.name: type_coerce(nouveau, colonne.type.impl)}))
    return resultat.rowcount == 1


def rechiffrer(engine: Engine | None = None, verifier: bool = False, lot: int | None = None) -> Bilan:
    """Rechiffre avec la clé actuelle tout ce qu'une ancienne clé a chiffré ; `verifier` : compter seulement."""
    engine = engine or engine_app
    actuelle, toutes = crypto.cles()
    bilan = Bilan()
    for table, colonne in colonnes_chiffrees():
        (cle,) = table.primary_key.columns  # une seule colonne de clé primaire par table (sinon : erreur ici)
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


# (table, colonne de l'adresse chiffrée, colonne de son empreinte) : app/crypto.py, `empreinte_email`.
EMPREINTES = (("patients", "email", "email_empreinte"), ("courriels", "expediteur", "expediteur_empreinte"),
              ("courriels", "destinataire", "destinataire_empreinte"),
              ("demandes_rdv", "telephone", "telephone_empreinte"))  # 16.7c
_TABLES = {"patients": Patient.__table__, "courriels": Courriel.__table__,
           "demandes_rdv": DemandeRendezVous.__table__}


def _empreintes(engine: Engine, verifier: bool, bilan: Bilan) -> None:
    """Empreinte de chaque adresse recalculée avec la clé actuelle. Une adresse modifiée entre-temps par l'application
    est laissée : sa nouvelle empreinte est déjà celle de la clé actuelle."""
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
                        continue  # déjà comptée parmi les valeurs illisibles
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
