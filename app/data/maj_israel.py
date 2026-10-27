"""Met à jour app/data/medicaments_il.txt depuis le registre officiel des médicaments du ministère de la Santé israélien.

Usage :
    python -m app.data.maj_israel                          # télécharge le registre puis met à jour la liste
    python -m app.data.maj_israel --fichier registre.json  # à partir d'une réponse déjà téléchargée

Source : le registre « תרופות » de https://registries.health.gov.il/Medicines (l'ancien site
israeldrugs.health.gov.il y renvoie). La liste complète vient du service que le site appelle pour son bouton
« télécharger cette liste » (`POST /api/Medicines/GetMedicines`, médicaments enregistrés, sans les annulés).

Sont gardés les médicaments à usage humain dont l'enregistrement n'est pas annulé (un médicament annulé reste
jusqu'à sa date d'annulation) : nom commercial en anglais (« ACAMOL ») ET en hébreu (« אקמול »), plus leurs
substances actives (« PARACETAMOL », « AMOXICILLIN ») pour reconnaître une prescription par molécule. Chaque nom est
suivi de ses substances (étape 12.10c) : elles servent à repérer la même molécule deux fois sur une ordonnance.
La réponse est contrôlée avant toute écriture : une page d'erreur ou une liste tronquée ne doit jamais remplacer la
liste (sinon tous les médicaments seraient signalés comme inventés).
"""

import argparse
import json
import logging
import re
import sys
import urllib.request
from datetime import date, datetime
from pathlib import Path

from app.config import FUSEAU

log = logging.getLogger("medscribe.maj_israel")

URL_REGISTRE = "https://registries.health.gov.il/api/Medicines/GetMedicines"
CIBLE = Path(__file__).parent / "medicaments_il.txt"
CIBLE_MARQUES = Path(__file__).parent / "medicaments_il_marques.txt"  # marque hébraïque → latine (13.1f3b)
SEPARATEUR = " + "  # entre les substances d'un médicament, dans la liste écrite (comme la liste française)
MINIMUM_NOMS = 5000  # le registre donne ~4 900 médicaments humains, soit ~11 000 noms : en dessous, suspect
# Étape 13.8a : une liste assez longue mais sans ces médicaments (registre changé, filtre faux) est refusée aussi :
# sinon chaque Acamol prescrit serait signalé comme inventé. Premier mot d'un nom de la liste (marque ou molécule).
ESSENTIELS = ("ACAMOL", "OPTALGIN", "NUROFEN", "MOXYPEN", "AUGMENTIN", "ELTROXIN", "GLUCOMIN", "VENTOLIN", "CONCOR",
              "PARACETAMOL", "AMOXICILLIN", "IBUPROFEN", "METFORMIN", "אקמול")
OUI = "כן"  # « oui » dans les champs du registre (veterinaryUse, canceled)
# Même demande que le bouton « télécharger cette liste » du site : tous les enregistrements actifs, en une page.
DEMANDE = {"sortBy": "tradeNameHeb", "sortDirection": "asc", "pageNumber": 0, "maxResult": 100000,
           "includeActive": True, "includeCanceled": False}
# Étape 13.8b : marques RETIRÉES du registre (« Prozac » annulé en 2024), seulement reconnues (comme « Doliprane ») :
# Jarvis propose leur molécule. Même service, fiches annulées comprises (~9 500 fiches humaines annulées le 21/10).
CIBLE_RETIRES = Path(__file__).parent / "medicaments_il_retires.txt"
DEMANDE_AVEC_ANNULES = {**DEMANDE, "includeCanceled": True}
MINIMUM_RETIRES = 5000  # noms (anglais et hébreu) : ~17 000 le 21/10


class FichierInvalide(ValueError):
    pass



def _aujourdhui() -> date:
    """Date du jour en Israël (les dates d'annulation du registre sont israéliennes ; le serveur est en UTC)."""
    return datetime.now(FUSEAU).date()

def _annule(fiche: dict, aujourdhui: date) -> bool:
    if fiche.get("canceled") != OUI:
        return False
    try:
        return date.fromisoformat(str(fiche.get("cancelDate", ""))[:10]) <= aujourdhui
    except ValueError:
        return True  # annulé sans date lisible : prudence, il n'est plus dans la liste


def _propre(texte) -> str:
    return " ".join(str(texte or "").split())  # espaces en trop (« ACAMOL ® TEVA TABLETS  »)


def extraire_compositions(contenu: bytes, aujourdhui: date | None = None) -> dict[str, list[str]]:
    """Nom -> substances actives (triées), étape 12.10c : noms commerciaux anglais et hébreu, et chaque substance pour
    elle-même. Un même nom porté par plusieurs fiches ne garde que les substances communes à toutes."""
    compositions: dict[str, set[str]] = {}
    for fiche in _fiches_gardees(contenu, aujourdhui or _aujourdhui()):
        substances = {s for c in fiche.get("components") or [] if (s := _propre(c.get("componentDesc")))}
        if not substances:
            continue
        for nom in {_propre(fiche.get("tradeName")), _propre(fiche.get("tradeNameHeb"))} - {""}:
            compositions[nom] = compositions[nom] & substances if nom in compositions else set(substances)
        for substance in substances:
            compositions[substance] = {substance}
    return {nom: sorted(s) for nom, s in sorted(compositions.items()) if s}


# Lettres latines par lesquelles peut commencer la transcription d'une marque qui commence par cette lettre hébraïque.
PREMIERES_LETTRES = {"א": "AEIOUY", "ע": "AEIOUY", "ב": "BV", "ג": "GJ", "ד": "D", "ה": "HAEIOU", "ו": "VWOU",
                     "ז": "ZJ", "ח": "HCK", "ט": "T", "י": "YIJE", "כ": "KCH", "ל": "L", "מ": "M", "נ": "N", "ס": "SCX",
                     "פ": "PF", "צ": "TZCS", "ק": "KQC", "ר": "R", "ש": "SC", "ת": "T"}


def _premier_mot(nom: str, lettres: str) -> str:
    """Marque = premier mot du nom (« PROMNIX 0.4 » → « PROMNIX », « פרומניקס 0.4 » → « פרומניקס »), sans ® ni
    ponctuation ; vide s'il n'est pas fait de ces lettres (au moins 3)."""
    mot = (_propre(nom).replace("®", " ").split() or [""])[0]
    return mot if re.fullmatch(f"[{lettres}]{{3,}}", mot) else ""


def extraire_marques(contenu: bytes, aujourdhui: date | None = None) -> dict[str, str]:
    """Marque hébraïque → la même marque en lettres latines, lue sur chaque fiche du registre (étape 13.1f3b :
    « פרומניקס » était écrit « Promenix » au lieu de PROMNIX). Une marque hébraïque portée par deux marques latines
    différentes est ambiguë : jamais devinée."""
    paires: dict[str, set[str]] = {}
    for fiche in _fiches_gardees(contenu, aujourdhui or _aujourdhui()):
        hebreu = _premier_mot(fiche.get("tradeNameHeb"), "א-ת'\"׳״")
        latin = _premier_mot(fiche.get("tradeName"), "A-Za-z")
        # Même son au début, sinon les mots ne sont pas dans le même ordre (« חמצן רפואי » / « MEDICAL OXYGEN »).
        if hebreu and latin and latin[0].upper() in PREMIERES_LETTRES.get(hebreu[0], ""):
            paires.setdefault(hebreu, set()).add(latin.title())
    return {h: latins.pop() for h, latins in sorted(paires.items()) if len(latins) == 1}


def extraire_noms(contenu: bytes, aujourdhui: date | None = None) -> list[str]:
    """Noms commerciaux (anglais et hébreu) et substances actives des médicaments humains non annulés, triés."""
    noms = set()
    for fiche in _fiches_gardees(contenu, aujourdhui or _aujourdhui()):
        substances = [c.get("componentDesc") for c in fiche.get("components") or []]
        for nom in (fiche.get("tradeName"), fiche.get("tradeNameHeb"), *substances):
            if nom := _propre(nom):
                noms.add(nom)
    if len(noms) < MINIMUM_NOMS:
        raise FichierInvalide(f"seulement {len(noms)} noms (au moins {MINIMUM_NOMS} attendus)")
    if absents := essentiels_absents(noms):
        raise FichierInvalide(f"médicaments essentiels absents : {', '.join(absents)}")
    return sorted(noms)


def extraire_retires(contenu: bytes, actifs: set[str], aujourdhui: date | None = None) -> dict[str, list[str]]:
    """Étape 13.8b : nom -> substances des médicaments humains ANNULÉS (date passée) dont le nom n'est plus dans la
    liste en vente (`actifs`). Réponse contrôlée comme l'autre : trop courte = refusée, l'ancienne liste reste."""
    jour = aujourdhui or _aujourdhui()
    retires: dict[str, set[str]] = {}
    for fiche in _toutes_les_fiches(contenu):
        if fiche.get("veterinaryUse") == OUI or not _annule(fiche, jour):
            continue
        substances = {s for c in fiche.get("components") or [] if (s := _propre(c.get("componentDesc")))}
        for nom in {_propre(fiche.get("tradeName")), _propre(fiche.get("tradeNameHeb"))} - {""} - actifs:
            retires[nom] = retires[nom] & substances if nom in retires else set(substances)
    if len(retires) < MINIMUM_RETIRES:
        raise FichierInvalide(f"seulement {len(retires)} marques retirées (au moins {MINIMUM_RETIRES} attendues)")
    return {nom: sorted(s) for nom, s in sorted(retires.items())}


def essentiels_absents(noms) -> list[str]:
    """ESSENTIELS qui ne commencent aucun nom de la liste (lignes du fichier écrit acceptées : en-tête, tabulation)."""
    premiers = {(ligne.split("\t")[0].split() or [""])[0].upper() for ligne in noms if not ligne.startswith("#")}
    return [e for e in ESSENTIELS if e not in premiers]


def _fiches_gardees(contenu: bytes, aujourdhui: date) -> list[dict]:
    """Fiches des médicaments humains non annulés, après contrôle de la réponse du registre."""
    return [f for f in _toutes_les_fiches(contenu) if f.get("veterinaryUse") != OUI and not _annule(f, aujourdhui)]


def _toutes_les_fiches(contenu: bytes) -> list[dict]:
    """Toutes les fiches de la réponse du registre, après contrôle de la réponse."""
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
    return fiches


def ecrire(noms: list[str], cible: Path = CIBLE, compositions: dict[str, list[str]] | None = None,
           quoi: str = "Médicaments à usage humain non annulés") -> None:
    """Une ligne par nom, suivi de ses substances actives après une tabulation quand elles sont connues."""
    compositions = compositions or {}
    entete = (f"# Source : registre des médicaments du ministère de la Santé israélien, {URL_REGISTRE}\n"
              f"# {quoi}, mis à jour le {_aujourdhui():%d/%m/%Y} ({len(noms)} noms : "
              "nom commercial anglais et hébreu, substances actives ; chacun suivi de ses substances).\n"
              "# Généré par : python -m app.data.maj_israel (ne pas modifier à la main)\n")
    lignes = [f"{nom}\t{SEPARATEUR.join(compositions[nom])}" if compositions.get(nom) else nom for nom in noms]
    temporaire = cible.with_suffix(".tmp")
    # newline : même fichier sous Windows et sous Linux (13.8a ; sinon lire_marques gardait le retour chariot)
    temporaire.write_text(entete + "\n".join(lignes) + "\n", encoding="utf-8", newline="\n")
    temporaire.replace(cible)  # remplacement atomique : jamais de liste à moitié écrite


def ecrire_marques(marques: dict[str, str], cible: Path = CIBLE_MARQUES) -> None:
    """Une ligne par marque : le nom hébreu, une tabulation, le même nom en lettres latines."""
    entete = (f"# Source : registre des médicaments du ministère de la Santé israélien, {URL_REGISTRE}\n"
              f"# Marque hébraïque -> la même marque en lettres latines (nom anglais de la même fiche), mise à jour "
              f"le {_aujourdhui():%d/%m/%Y} ({len(marques)} marques ; ambiguës retirées).\n"
              "# Généré par : python -m app.data.maj_israel (ne pas modifier à la main)\n")
    temporaire = cible.with_suffix(".tmp")
    temporaire.write_text(entete + "".join(f"{h}\t{latin}\n" for h, latin in marques.items()), encoding="utf-8",
                          newline="\n")
    temporaire.replace(cible)


def telecharger(demande: dict = DEMANDE) -> bytes:
    requete = urllib.request.Request(
        URL_REGISTRE, data=json.dumps(demande).encode(), method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json"})
    with urllib.request.urlopen(requete, timeout=300) as reponse:
        return reponse.read()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--fichier", type=Path, help="réponse du registre déjà téléchargée (sinon téléchargement)")
    ap.add_argument("--fichier-annules", type=Path,
                    help="réponse fiches annulées comprises (13.8b) ; avec --fichier seul, marques retirées inchangées")
    args = ap.parse_args(argv)
    contenu = args.fichier.read_bytes() if args.fichier else telecharger()
    avec_annules = args.fichier_annules.read_bytes() if args.fichier_annules else (
        None if args.fichier else telecharger(DEMANDE_AVEC_ANNULES))
    try:
        ecrire_tout(contenu, avec_annules, CIBLE.parent)
    except FichierInvalide as e:
        print(f"Liste du registre israélien refusée, listes inchangées : {e}", file=sys.stderr)
        return 1
    return 0


def ecrire_tout(contenu: bytes, avec_annules: bytes | None, dossier: Path) -> None:
    """Contrôle tout AVANT d'écrire (une liste refusée ne remplace jamais la bonne), puis écrit les listes dans
    `dossier` : celui de l'application (commande) ou le dossier partagé de la mise à jour automatique (13.8c)."""
    noms = extraire_noms(contenu)
    retires = extraire_retires(avec_annules, set(noms)) if avec_annules is not None else None
    compositions = extraire_compositions(contenu)
    dossier.mkdir(parents=True, exist_ok=True)
    ecrire(noms, dossier / CIBLE.name, compositions)
    ecrire_marques(extraire_marques(contenu), dossier / CIBLE_MARQUES.name)
    print(f"{len(noms)} noms écrits dans {dossier / CIBLE.name} ({len(compositions)} avec leurs substances)")
    if retires is not None:
        ecrire(list(retires), dossier / CIBLE_RETIRES.name, retires,
               quoi="Marques à usage humain retirées (fiches annulées du registre) : seulement reconnues, jamais "
                    "proposées ni acceptées")
        print(f"{len(retires)} marques retirées écrites dans {dossier / CIBLE_RETIRES.name}")


def mettre_a_jour(dossier: Path, telecharge=telecharger) -> bool:
    """Mise à jour automatique (13.8c, tâche du worker) : télécharge le registre, le contrôle, écrit les listes dans
    le dossier partagé. Ne lève jamais : une panne du réseau ou une liste refusée laisse les listes en place."""
    try:
        ecrire_tout(telecharge(DEMANDE), telecharge(DEMANDE_AVEC_ANNULES), Path(dossier))
    except FichierInvalide as e:
        log.warning("Registre israélien refusé, listes inchangées : %s", e)
        return False
    except Exception as e:  # réseau, site du ministère indisponible... : on réessaiera la semaine suivante
        log.warning("Registre israélien injoignable, listes inchangées : %s", type(e).__name__)
        return False
    return True


if __name__ == "__main__":
    raise SystemExit(main())
