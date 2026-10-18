"""Met à jour app/data/medicaments.txt depuis la Base de Données Publique des Médicaments (BDPM, ANSM).

Usage :
    python -m app.data.maj_bdpm                     # télécharge les fichiers officiels puis met à jour la liste
    python -m app.data.maj_bdpm --fichier CIS.txt --compo CIS_COMPO.txt   # à partir de fichiers déjà téléchargés

Seuls les médicaments dont l'autorisation de mise sur le marché est ACTIVE sont gardés : un médicament retiré,
abrogé ou suspendu (souvent pour raison de sécurité) déclenche ainsi une alerte s'il est prescrit.
Chaque nom est suivi de ses molécules (fichier des compositions, étape 12.10c) : elles servent à repérer la même
molécule deux fois sur une ordonnance (Doliprane + Dafalgan).
Les fichiers téléchargés sont contrôlés avant toute écriture : une page d'erreur ou un fichier tronqué ne doit jamais
remplacer la liste (sinon tous les médicaments seraient signalés comme inventés).
"""

import argparse
import re
import sys
import urllib.request
from collections import defaultdict
from datetime import date
from pathlib import Path

URL_BDPM = "https://base-donnees-publique.medicaments.gouv.fr/download/file/CIS_bdpm.txt"
URL_COMPO = "https://base-donnees-publique.medicaments.gouv.fr/download/file/CIS_COMPO_bdpm.txt"
CIBLE = Path(__file__).parent / "medicaments.txt"
NB_COLONNES = 12  # format CIS_bdpm.txt : code CIS, dénomination, forme, voies, statut AMM, ...
NB_COLONNES_COMPO = 8  # format CIS_COMPO_bdpm.txt : code CIS, élément, code substance, substance, dosage, ...
MINIMUM_NOMS = 5000  # la BDPM en compte ~13 000 : en dessous, le fichier est suspect
SEPARATEUR = " + "  # entre les molécules d'un médicament, dans la liste écrite

# Une même molécule s'écrit sous plusieurs formes dans la BDPM (« AMOXICILLINE TRIHYDRATÉE », « TRAMADOL (CHLORHYDRATE
# DE) », « CHLORHYDRATE DE TRAMADOL ») : on garde la molécule qui agit, pour que deux produits se comparent.
_SELS = ("CHLORHYDRATE", "DICHLORHYDRATE", "BROMHYDRATE", "LYSINATE", "MALÉATE", "HYDROGÉNOMALÉATE", "TARTRATE",
         "FUMARATE", "SUCCINATE", "MÉSILATE", "BÉSILATE", "EMBONATE", "ACÉTATE", "PHOSPHATE", "SULFATE")
_SEL_DEVANT = re.compile(rf"^(?:{'|'.join(_SELS)}) (?:DE |D')")
_FORME = re.compile(r"\b(?:ANHYDRE|BASE|(?:MONO|DI|TRI|HÉMI|SESQUI)?HYDRATÉE?|(?:MONO|DI)?SODIQUE|POTASSIQUE|"
                    r"CALCIQUE)\b")


class FichierInvalide(ValueError):
    pass


def _lignes(contenu: bytes, nb_colonnes: int, quoi: str):
    """Lignes découpées en colonnes, après contrôle du format (page HTML, nombre de colonnes)."""
    texte = contenu.decode("cp1252")  # encodage des fichiers officiels
    if texte.lstrip().lower().startswith(("<!doctype", "<html")):
        raise FichierInvalide(f"page HTML reçue au lieu du fichier {quoi} (adresse changée ou erreur du serveur)")
    for numero, ligne in enumerate(texte.splitlines(), start=1):
        if not ligne.strip():
            continue
        colonnes = ligne.split("\t")
        if len(colonnes) != nb_colonnes:
            raise FichierInvalide(f"{quoi}, ligne {numero} : {len(colonnes)} colonnes au lieu de {nb_colonnes}")
        yield colonnes


def _actifs(contenu: bytes) -> dict[str, str]:
    """Code CIS -> nom (dénomination avant la forme : « DOLIPRANE 1000 mg ») des médicaments à AMM active."""
    actifs = {}
    for colonnes in _lignes(contenu, NB_COLONNES, "BDPM"):
        nom = colonnes[1].split(",")[0].strip()
        if colonnes[4].strip() == "Autorisation active" and nom:
            actifs[colonnes[0].strip()] = nom
    return actifs


def extraire_noms(contenu: bytes) -> list[str]:
    """Noms des médicaments à AMM active, triés, sans doublon."""
    noms = set(_actifs(contenu).values())
    if len(noms) < MINIMUM_NOMS:
        raise FichierInvalide(f"seulement {len(noms)} médicaments (au moins {MINIMUM_NOMS} attendus)")
    return sorted(noms)


def molecule(substance: str) -> str:
    """« TRAMADOL (CHLORHYDRATE DE) », « CHLORHYDRATE DE TRAMADOL » -> « TRAMADOL » ; « AMOXICILLINE ANHYDRE » ->
    « AMOXICILLINE » ; « ACÉTYLSALICYLIQUE (ACIDE) » -> « ACIDE ACÉTYLSALICYLIQUE »."""
    s = re.sub(r"\([^()]* (?:DE|D')\)", " ", substance)  # sel entre parenthèses : « (CHLORHYDRATE DE) »
    s = re.sub(r"^(.*\S)\s*\((ACIDE|ALCOOL)\)\s*$", r"\2 \1", s.strip())  # nom à l'envers
    s = _SEL_DEVANT.sub("", s.strip())
    s = " ".join(_FORME.sub(" ", s).split())
    return s or " ".join(substance.split())


def extraire_compositions(contenu: bytes, contenu_compo: bytes) -> dict[str, list[str]]:
    """Nom -> molécules (triées) des médicaments à AMM active. Pour chaque composant, la fraction thérapeutique
    (FT : la molécule qui agit) si la BDPM la donne, sinon la substance active (SA). Un même nom sous plusieurs formes
    ne garde que les molécules communes à toutes : jamais une molécule qu'un des produits ne contient pas."""
    actifs = _actifs(contenu)
    composants = defaultdict(lambda: defaultdict(lambda: {"SA": set(), "FT": set()}))  # CIS -> liaison -> nature
    for colonnes in _lignes(contenu_compo, NB_COLONNES_COMPO, "des compositions"):
        cis, nature = colonnes[0].strip(), colonnes[6].strip()
        if cis in actifs and nature in ("SA", "FT") and colonnes[3].strip():
            composants[cis][colonnes[7].strip()][nature].add(molecule(colonnes[3]))
    compositions: dict[str, set[str]] = {}
    for cis, liaisons in composants.items():
        molecules = set().union(*(c["FT"] or c["SA"] for c in liaisons.values()))
        nom = actifs[cis]
        compositions[nom] = compositions[nom] & molecules if nom in compositions else molecules
    resultat = {nom: sorted(m) for nom, m in sorted(compositions.items()) if m}
    if len(resultat) < MINIMUM_NOMS:
        raise FichierInvalide(f"composition connue pour seulement {len(resultat)} médicaments "
                              f"(au moins {MINIMUM_NOMS} attendus)")
    return resultat


def ecrire(noms: list[str], cible: Path = CIBLE, compositions: dict[str, list[str]] | None = None) -> None:
    """Une ligne par nom, suivi de ses molécules après une tabulation quand elles sont connues."""
    compositions = compositions or {}
    entete = (f"# Source : BDPM (ANSM), {URL_BDPM} et {URL_COMPO.rsplit('/', 1)[-1]}\n"
              f"# Médicaments à AMM active, mis à jour le {date.today():%d/%m/%Y} ({len(noms)} noms, suivis de leurs "
              "molécules).\n"
              "# Généré par : python -m app.data.maj_bdpm (ne pas modifier à la main)\n")
    lignes = [f"{nom}\t{SEPARATEUR.join(compositions[nom])}" if compositions.get(nom) else nom for nom in noms]
    temporaire = cible.with_suffix(".tmp")
    temporaire.write_text(entete + "\n".join(lignes) + "\n", encoding="utf-8")
    temporaire.replace(cible)  # remplacement atomique : jamais de liste à moitié écrite


def _telecharger(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as reponse:  # noqa: S310 (adresse officielle fixe)
        return reponse.read()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fichier", type=Path, help="CIS_bdpm.txt déjà téléchargé (sinon téléchargement)")
    ap.add_argument("--compo", type=Path, help="CIS_COMPO_bdpm.txt déjà téléchargé (sinon téléchargement)")
    args = ap.parse_args(argv)
    contenu = args.fichier.read_bytes() if args.fichier else _telecharger(URL_BDPM)
    try:
        noms = extraire_noms(contenu)
        compo = args.compo.read_bytes() if args.compo else _telecharger(URL_COMPO)
        compositions = extraire_compositions(contenu, compo)
    except FichierInvalide as e:
        print(f"Fichier BDPM refusé, liste inchangée : {e}", file=sys.stderr)
        return 1
    ecrire(noms, CIBLE, compositions)
    print(f"{len(noms)} médicaments écrits dans {CIBLE} ({len(compositions)} avec leurs molécules)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
