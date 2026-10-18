"""Met à jour app/data/medicaments_il.txt depuis le registre officiel des médicaments du ministère de la Santé israélien.

Usage :
    python -m app.data.maj_israel                          # télécharge le registre puis met à jour la liste
    python -m app.data.maj_israel --fichier registre.json  # à partir d'une réponse déjà téléchargée

Source : le registre « תרופות » de https://registries.health.gov.il/Medicines (l'ancien site
israeldrugs.health.gov.il y renvoie). La liste complète vient du service que le site appelle pour son bouton
« télécharger cette liste » (`POST /api/Medicines/GetMedicines`, médicaments enregistrés, sans les annulés).

Sont gardés les médicaments à usage humain dont l'enregistrement n'est pas annulé (un médicament annulé reste
jusqu'à sa date d'annulation) : nom commercial en anglais (« ACAMOL ») ET en hébreu (« אקמול »), plus leurs
substances actives (« PARACETAMOL », « AMOXICILLIN ») pour reconnaître une prescription par molécule.
La réponse est contrôlée avant toute écriture : une page d'erreur ou une liste tronquée ne doit jamais remplacer la
liste (sinon tous les médicaments seraient signalés comme inventés).
"""

import argparse
import json
import sys
import urllib.request
from datetime import date
from pathlib import Path

URL_REGISTRE = "https://registries.health.gov.il/api/Medicines/GetMedicines"
CIBLE = Path(__file__).parent / "medicaments_il.txt"
MINIMUM_NOMS = 5000  # le registre donne ~4 900 médicaments humains, soit ~11 000 noms : en dessous, suspect
OUI = "כן"  # « oui » dans les champs du registre (veterinaryUse, canceled)
# Même demande que le bouton « télécharger cette liste » du site : tous les enregistrements actifs, en une page.
DEMANDE = {"sortBy": "tradeNameHeb", "sortDirection": "asc", "pageNumber": 0, "maxResult": 100000,
           "includeActive": True, "includeCanceled": False}


class FichierInvalide(ValueError):
    pass


def _annule(fiche: dict, aujourdhui: date) -> bool:
    if fiche.get("canceled") != OUI:
        return False
    try:
        return date.fromisoformat(str(fiche.get("cancelDate", ""))[:10]) <= aujourdhui
    except ValueError:
        return True  # annulé sans date lisible : prudence, il n'est plus dans la liste


def extraire_noms(contenu: bytes, aujourdhui: date | None = None) -> list[str]:
    """Noms commerciaux (anglais et hébreu) et substances actives des médicaments humains non annulés, triés."""
    aujourdhui = aujourdhui or date.today()
    texte = contenu.decode("utf-8", errors="replace").lstrip()
    if texte.lower().startswith(("<!doctype", "<html")):
        raise FichierInvalide("page HTML reçue au lieu de la liste (adresse changée ou erreur du serveur)")
    try:
        reponse = json.loads(texte)
    except json.JSONDecodeError as e:
        raise FichierInvalide(f"réponse qui n'est pas du JSON ({e})") from e
    if not isinstance(reponse, dict) or reponse.get("statusCode") != 200:
        statut = reponse.get("statusCode") if isinstance(reponse, dict) else "?"
        raise FichierInvalide(f"le registre a répondu par une erreur (statusCode {statut})")
    fiches = (reponse.get("returnObject") or {}).get("medicinesList")
    if not isinstance(fiches, list):
        raise FichierInvalide("champ returnObject.medicinesList absent : format du registre changé")
    noms = set()
    for fiche in fiches:
        if fiche.get("veterinaryUse") == OUI or _annule(fiche, aujourdhui):
            continue
        substances = [c.get("componentDesc") for c in fiche.get("components") or []]
        for nom in (fiche.get("tradeName"), fiche.get("tradeNameHeb"), *substances):
            nom = " ".join(str(nom or "").split())  # espaces en trop (« ACAMOL ® TEVA TABLETS  »)
            if nom:
                noms.add(nom)
    if len(noms) < MINIMUM_NOMS:
        raise FichierInvalide(f"seulement {len(noms)} noms (au moins {MINIMUM_NOMS} attendus)")
    return sorted(noms)


def ecrire(noms: list[str], cible: Path = CIBLE) -> None:
    entete = (f"# Source : registre des médicaments du ministère de la Santé israélien, {URL_REGISTRE}\n"
              f"# Médicaments à usage humain non annulés, mis à jour le {date.today():%d/%m/%Y} ({len(noms)} noms : "
              "nom commercial anglais et hébreu, substances actives).\n"
              "# Généré par : python -m app.data.maj_israel (ne pas modifier à la main)\n")
    temporaire = cible.with_suffix(".tmp")
    temporaire.write_text(entete + "\n".join(noms) + "\n", encoding="utf-8")
    temporaire.replace(cible)  # remplacement atomique : jamais de liste à moitié écrite


def telecharger() -> bytes:
    requete = urllib.request.Request(  # noqa: S310 (adresse officielle fixe)
        URL_REGISTRE, data=json.dumps(DEMANDE).encode(), method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json"})
    with urllib.request.urlopen(requete, timeout=300) as reponse:  # noqa: S310
        return reponse.read()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fichier", type=Path, help="réponse du registre déjà téléchargée (sinon téléchargement)")
    args = ap.parse_args(argv)
    contenu = args.fichier.read_bytes() if args.fichier else telecharger()
    try:
        noms = extraire_noms(contenu)
    except FichierInvalide as e:
        print(f"Liste du registre israélien refusée, liste inchangée : {e}", file=sys.stderr)
        return 1
    ecrire(noms)
    print(f"{len(noms)} noms écrits dans {CIBLE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
