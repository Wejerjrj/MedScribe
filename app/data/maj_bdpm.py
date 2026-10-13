"""Met à jour app/data/medicaments.txt depuis la Base de Données Publique des Médicaments (BDPM, ANSM).

Usage :
    python -m app.data.maj_bdpm                     # télécharge le fichier officiel puis met à jour la liste
    python -m app.data.maj_bdpm --fichier CIS.txt   # à partir d'un fichier CIS_bdpm.txt déjà téléchargé

Seuls les médicaments dont l'autorisation de mise sur le marché est ACTIVE sont gardés : un médicament retiré,
abrogé ou suspendu (souvent pour raison de sécurité) déclenche ainsi une alerte s'il est prescrit.
Le fichier téléchargé est contrôlé avant toute écriture : une page d'erreur ou un fichier tronqué ne doit jamais
remplacer la liste (sinon tous les médicaments seraient signalés comme inventés).
"""

import argparse
import sys
import urllib.request
from datetime import date
from pathlib import Path

URL_BDPM = "https://base-donnees-publique.medicaments.gouv.fr/download/file/CIS_bdpm.txt"
CIBLE = Path(__file__).parent / "medicaments.txt"
NB_COLONNES = 12  # format CIS_bdpm.txt : code CIS, dénomination, forme, voies, statut AMM, ...
MINIMUM_NOMS = 5000  # la BDPM en compte ~13 000 : en dessous, le fichier est suspect


class FichierInvalide(ValueError):
    pass


def extraire_noms(contenu: bytes) -> list[str]:
    """Noms (dénomination avant la forme : « DOLIPRANE 1000 mg ») des médicaments à AMM active, triés, sans doublon."""
    texte = contenu.decode("cp1252")  # encodage du fichier officiel
    if texte.lstrip().lower().startswith(("<!doctype", "<html")):
        raise FichierInvalide("page HTML reçue au lieu du fichier BDPM (adresse changée ou erreur du serveur)")
    noms = set()
    for numero, ligne in enumerate(texte.splitlines(), start=1):
        if not ligne.strip():
            continue
        colonnes = ligne.split("\t")
        if len(colonnes) != NB_COLONNES:
            raise FichierInvalide(f"ligne {numero} : {len(colonnes)} colonnes au lieu de {NB_COLONNES}")
        if colonnes[4].strip() != "Autorisation active":
            continue
        nom = colonnes[1].split(",")[0].strip()
        if nom:
            noms.add(nom)
    if len(noms) < MINIMUM_NOMS:
        raise FichierInvalide(f"seulement {len(noms)} médicaments (au moins {MINIMUM_NOMS} attendus)")
    return sorted(noms)


def ecrire(noms: list[str], cible: Path = CIBLE) -> None:
    entete = (f"# Source : BDPM (ANSM), {URL_BDPM}\n"
              f"# Médicaments à AMM active, mis à jour le {date.today():%d/%m/%Y} ({len(noms)} noms).\n"
              "# Généré par : python -m app.data.maj_bdpm (ne pas modifier à la main)\n")
    temporaire = cible.with_suffix(".tmp")
    temporaire.write_text(entete + "\n".join(noms) + "\n", encoding="utf-8")
    temporaire.replace(cible)  # remplacement atomique : jamais de liste à moitié écrite


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fichier", type=Path, help="CIS_bdpm.txt déjà téléchargé (sinon téléchargement)")
    args = ap.parse_args(argv)
    if args.fichier:
        contenu = args.fichier.read_bytes()
    else:
        with urllib.request.urlopen(URL_BDPM, timeout=60) as reponse:  # noqa: S310 (adresse officielle fixe)
            contenu = reponse.read()
    try:
        noms = extraire_noms(contenu)
    except FichierInvalide as e:
        print(f"Fichier BDPM refusé, liste inchangée : {e}", file=sys.stderr)
        return 1
    ecrire(noms)
    print(f"{len(noms)} médicaments écrits dans {CIBLE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
