"""Updates app/data/medicaments_il.txt from the official drug registry of the Israeli Ministry of Health.

Usage:
    python -m app.data.maj_israel                          # downloads the registry, then updates the list
    python -m app.data.maj_israel --fichier registre.json  # from an answer already downloaded

Source: the "תרופות" registry at https://registries.health.gov.il/Medicines (the old site israeldrugs.health.gov.il redirects
there). The full list comes from the service the site calls for its "download this list" button (`POST
/api/Medicines/GetMedicines`, registered drugs, without the cancelled ones).

Kept: drugs for human use whose registration is not cancelled (a cancelled drug stays until its cancellation date): the brand
name in English ("ACAMOL") AND in Hebrew ("אקמול"), plus their active substances ("PARACETAMOL", "AMOXICILLIN") to recognise
a prescription by molecule. Each name is followed by its substances (step 12.10c): they are used to spot the same molecule
twice on a prescription.
The answer is checked before anything is written: an error page or a truncated list must never replace the list (otherwise
every drug would be flagged as invented).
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
CIBLE_MARQUES = Path(__file__).parent / "medicaments_il_marques.txt"  # Hebrew → Latin brand (13.1f3b)
SEPARATEUR = " + "  # between the substances of a drug, in the written list (like the French list)
MINIMUM_NOMS = 5000  # the registry gives ~4,900 human drugs, that is ~11,000 names: below that, suspicious
# Step 13.8a: a list long enough but without these drugs (registry changed, wrong filter) is refused too: otherwise every
# prescribed Acamol would be flagged as invented. First word of a name of the list (brand or molecule).
ESSENTIELS = ("ACAMOL", "OPTALGIN", "NUROFEN", "MOXYPEN", "AUGMENTIN", "ELTROXIN", "GLUCOMIN", "VENTOLIN", "CONCOR",
              "PARACETAMOL", "AMOXICILLIN", "IBUPROFEN", "METFORMIN", "אקמול")
OUI = "כן"  # "yes" in the registry's fields (veterinaryUse, canceled)
# Same request as the site's "download this list" button: all active registrations, in one page.
DEMANDE = {"sortBy": "tradeNameHeb", "sortDirection": "asc", "pageNumber": 0, "maxResult": 100000,
           "includeActive": True, "includeCanceled": False}
# Step 13.8b: brands WITHDRAWN from the registry ("Prozac" cancelled in 2024), only recognised (like "Doliprane"): Jarvis
# suggests their molecule. Same service, cancelled entries included (~9,500 cancelled human entries on 21/10).
CIBLE_RETIRES = Path(__file__).parent / "medicaments_il_retires.txt"
DEMANDE_AVEC_ANNULES = {**DEMANDE, "includeCanceled": True}
MINIMUM_RETIRES = 5000  # names (English and Hebrew): ~17,000 on 21/10


class FichierInvalide(ValueError):
    pass



def _aujourdhui() -> date:
    """Today's date in Israel (the registry's cancellation dates are Israeli; the server runs in UTC)."""
    return datetime.now(FUSEAU).date()

def _annule(fiche: dict, aujourdhui: date) -> bool:
    if fiche.get("canceled") != OUI:
        return False
    try:
        return date.fromisoformat(str(fiche.get("cancelDate", ""))[:10]) <= aujourdhui
    except ValueError:
        return True  # cancelled without a readable date: to be safe, it is no longer in the list


def _propre(texte) -> str:
    return " ".join(str(texte or "").split())  # espaces en trop (« ACAMOL ® TEVA TABLETS  »)


def extraire_compositions(contenu: bytes, aujourdhui: date | None = None) -> dict[str, list[str]]:
    """Name -> active substances (sorted), step 12.10c: English and Hebrew brand names, and each substance on its own. A
    name carried by several entries keeps only the substances common to all of them."""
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


# Latin letters with which the transcription of a brand starting with this Hebrew letter can start.
PREMIERES_LETTRES = {"א": "AEIOUY", "ע": "AEIOUY", "ב": "BV", "ג": "GJ", "ד": "D", "ה": "HAEIOU", "ו": "VWOU",
                     "ז": "ZJ", "ח": "HCK", "ט": "T", "י": "YIJE", "כ": "KCH", "ל": "L", "מ": "M", "נ": "N", "ס": "SCX",
                     "פ": "PF", "צ": "TZCS", "ק": "KQC", "ר": "R", "ש": "SC", "ת": "T"}


def _premier_mot(nom: str, lettres: str) -> str:
    """Brand = first word of the name ("PROMNIX 0.4" → "PROMNIX", "פרומניקס 0.4" → "פרומניקס"), without ® or punctuation;
    empty if it is not made of these letters (at least 3)."""
    mot = (_propre(nom).replace("®", " ").split() or [""])[0]
    return mot if re.fullmatch(f"[{lettres}]{{3,}}", mot) else ""


def extraire_marques(contenu: bytes, aujourdhui: date | None = None) -> dict[str, str]:
    """Hebrew brand → the same brand in Latin letters, read from each registry entry (step 13.1f3b: "פרומניקס" was written
    "Promenix" instead of PROMNIX). A Hebrew brand carried by two different Latin brands is ambiguous: never guessed."""
    paires: dict[str, set[str]] = {}
    for fiche in _fiches_gardees(contenu, aujourdhui or _aujourdhui()):
        hebreu = _premier_mot(fiche.get("tradeNameHeb"), "א-ת'\"׳״")
        latin = _premier_mot(fiche.get("tradeName"), "A-Za-z")
        # Same sound at the start, otherwise the words are not in the same order ("חמצן רפואי" / "MEDICAL OXYGEN").
        if hebreu and latin and latin[0].upper() in PREMIERES_LETTRES.get(hebreu[0], ""):
            paires.setdefault(hebreu, set()).add(latin.title())
    return {h: latins.pop() for h, latins in sorted(paires.items()) if len(latins) == 1}


def extraire_noms(contenu: bytes, aujourdhui: date | None = None) -> list[str]:
    """Brand names (English and Hebrew) and active substances of the non-cancelled human drugs, sorted."""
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
    """Step 13.8b: name -> substances of the CANCELLED human drugs (date passed) whose name is no longer in the list on
    sale (`actifs`). Answer checked like the other one: too short = refused, the old list stays."""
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
    """ESSENTIELS that start no name of the list (lines of the written file accepted: header, tab)."""
    premiers = {(ligne.split("\t")[0].split() or [""])[0].upper() for ligne in noms if not ligne.startswith("#")}
    return [e for e in ESSENTIELS if e not in premiers]


def _fiches_gardees(contenu: bytes, aujourdhui: date) -> list[dict]:
    """Entries of the non-cancelled human drugs, after checking the registry's answer."""
    return [f for f in _toutes_les_fiches(contenu) if f.get("veterinaryUse") != OUI and not _annule(f, aujourdhui)]


def _toutes_les_fiches(contenu: bytes) -> list[dict]:
    """All the entries of the registry's answer, after checking the answer."""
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
    """One line per name, followed by its active substances after a tab when they are known."""
    compositions = compositions or {}
    entete = (f"# Source : registre des médicaments du ministère de la Santé israélien, {URL_REGISTRE}\n"
              f"# {quoi}, mis à jour le {_aujourdhui():%d/%m/%Y} ({len(noms)} noms : "
              "nom commercial anglais et hébreu, substances actives ; chacun suivi de ses substances).\n"
              "# Généré par : python -m app.data.maj_israel (ne pas modifier à la main)\n")
    lignes = [f"{nom}\t{SEPARATEUR.join(compositions[nom])}" if compositions.get(nom) else nom for nom in noms]
    temporaire = cible.with_suffix(".tmp")
    # newline: the same file on Windows and on Linux (13.8a; otherwise lire_marques kept the carriage return)
    temporaire.write_text(entete + "\n".join(lignes) + "\n", encoding="utf-8", newline="\n")
    temporaire.replace(cible)  # atomic replacement: never a half-written list


def ecrire_marques(marques: dict[str, str], cible: Path = CIBLE_MARQUES) -> None:
    """One line per brand: the Hebrew name, a tab, the same name in Latin letters."""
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
    """Checks everything BEFORE writing (a refused list never replaces the good one), then writes the lists into
    `dossier`: the application's folder (command) or the shared folder of the automatic update (13.8c)."""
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
    """Automatic update (13.8c, worker task): downloads the registry, checks it, writes the lists into the shared folder.
    Never raises: a network failure or a refused list leaves the lists in place."""
    try:
        ecrire_tout(telecharge(DEMANDE), telecharge(DEMANDE_AVEC_ANNULES), Path(dossier))
    except FichierInvalide as e:
        log.warning("Registre israélien refusé, listes inchangées : %s", e)
        return False
    except Exception as e:  # network, ministry site unavailable...: we will try again the following week
        log.warning("Registre israélien injoignable, listes inchangées : %s", type(e).__name__)
        return False
    return True


if __name__ == "__main__":
    raise SystemExit(main())
