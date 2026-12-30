"""Israeli drug registry, the only database (`REGISTRE`): most recent list, autocomplete, `est_medicament_valide`, foreign
or withdrawn brands recognised (never suggested), molecules of a name."""

import functools
import logging
import os
import re
import time
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Consultation, Doctor, Patient
from app.security import current_doctor

log = logging.getLogger("medscribe.medicaments")
# Reserved for logged-in doctors, like the rest of the API (keeps the route from being used as a free public service).
router = APIRouter(prefix="/api/medicaments", tags=["medicaments"], dependencies=[Depends(current_doctor)])

# Geresh / gershayim between two Hebrew letters ("מאונג'רו", "ג׳ל"): part of the word, not a separator.
_GERESH = re.compile(r"(?<=[א-ת])['\"׳״’](?=[א-ת])")


def _norm(s: str) -> str:
    """Normalises the text for searching (lower case, without accents or Hebrew vowel points)."""
    s = unicodedata.normalize("NFKD", s.casefold())
    return "".join(c for c in s if not unicodedata.combining(c))


def _mots_du_nom(texte: str) -> list[str]:
    """Words of the name, before the dose: "PARACETAMOL ACCORD 500 mg" -> ["paracetamol", "accord"]."""
    mots = []
    for mot in re.sub(r"[\W_]+", " ", _GERESH.sub("", _norm(texte))).split():
        if mot[0].isdigit():  # start of the dose (500 mg, 1 g, 10 mg/mL...)
            break
        mots.append(mot)
    return mots


# First words too generic to identify a drug on their own ("acide folique" yes, "acide" alone no): common chemical
# substances, dosage forms ("crème", "collyre"...) and, for the Israeli registry, their English and Hebrew equivalents
# ("sodium", "tablets", "טבליות"...) and range words ("children").
MOTS_GENERIQUES = {
    "acide", "bicarbonate", "calcium", "carbonate", "chlorure", "citrate", "complexe", "eau", "extrait", "fer",
    "gluconate", "glucose", "huile", "hydroxyde", "lactate", "magnesium", "oxyde", "phosphate", "potassium", "sel",
    "sels", "serum", "sodium", "solution", "sulfate", "vitamine", "zinc",
    "ampoule", "bain", "baume", "capsule", "collyre", "comprime", "comprimes", "creme", "emulsion", "gel", "gelule",
    "gelules", "granules", "lotion", "pastille", "pastilles", "pate", "pommade", "poudre", "savon", "sirop", "spray",
    "suppositoire", "the", "tisane",
    # English (Israeli registry)
    "acid", "baby", "capsules", "chloride", "children", "cream", "dextrose", "drops", "eye", "for", "iron", "junior",
    "kids", "medical", "nasal", "ointment", "oral", "oxide", "oxygen", "powder", "saline", "suppositories", "syrup",
    "tablets", "vitamin", "water",
    # Hebrew (Israeli registry): sodium, calcium, potassium, magnesium, vitamin, acid, oxygen, water, tablets, capsules,
    # cream, ointment, gel, syrup, drops, solution, spray, powder, children
    "סודיום", "סידן", "אשלגן", "מגנזיום", "ויטמין", "חומצה", "חמצן", "מים", "טבליות", "כמוסות", "קרם", "משחה", "גל",
    "סירופ", "טיפות", "תמיסה", "תרסיס", "אבקה", "ילדים",
}


class Base:
    """Official list of a country, indexed for checking (starts of names) and autocomplete (drawers)."""

    def __init__(self, fichier: str, autocompletion: bool = True):
        self.fichier = fichier
        self.autocompletion = autocompletion
        # Drawers: the drugs sorted by their first 2 letters (fast autocomplete).
        self.index = defaultdict(list)
        # All the starts of names in the database: "paracetamol", "paracetamol accord", "acide folique", ...
        self.debuts_de_noms = set()
        # Step 12.10c: start of a name -> molecules contained by ALL the products that start this way ("acamol" =
        # paracetamol, even if "Acamol Focus" also contains aspirin); molecule -> displayed name.
        self.molecules_par_debut: dict[str, frozenset[str]] = {}
        self.noms_molecules: dict[str, str] = {}
        # Absolute path: the database must load whatever folder the application is started from (otherwise it would be empty
        # and ALL drugs would be flagged as invented).
        if not os.path.exists(fichier):
            log.error("Base de médicaments introuvable : %s", fichier)
            return
        with open(fichier, encoding="utf-8") as f:
            for line in f:
                nom, _, molecules = line.strip().partition("\t")  # « DOLIPRANE 1000 mg<tab>PARACÉTAMOL »
                if nom and not nom.startswith("#"):  # header (source, date): otherwise "source" would be a drug
                    self._ajouter(nom, [m for m in molecules.split(" + ") if m])

    def _ajouter(self, nom: str, molecules: list[str]) -> None:
        mots = _mots_du_nom(nom)
        cles = frozenset(_norm(m) for m in molecules)
        for m in molecules:
            self.noms_molecules.setdefault(_norm(m), m.capitalize())
        for i in range(1, len(mots) + 1):
            debut = " ".join(mots[:i])
            self.debuts_de_noms.add(debut)
            if cles:  # unknown composition: this product takes nothing away from the others
                connues = self.molecules_par_debut.get(debut)
                self.molecules_par_debut[debut] = cles if connues is None else connues & cles
            # "vitamine d3" must also recognise "vitamine d" (same for b12 -> b): a common spoken form.
            if (court := mots[i - 1].rstrip("0123456789")) != mots[i - 1] and court:
                self.debuts_de_noms.add(" ".join([*mots[:i - 1], court]))
        nom_norm = _norm(nom)
        if self.autocompletion and len(nom_norm) >= 2:
            self.index[nom_norm[:2]].append((nom_norm, nom))


DOSSIER_DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
# Step 13.8c: the worker rewrites these lists every week into a shared folder (`MEDICAMENTS_MAJ_DIR`); the more recent of the
# two is taken (shipped with the application or updated), according to the date of their header.
FICHIERS_MAJ = ("medicaments_il.txt", "medicaments_il_retires.txt", "medicaments_il_marques.txt")
REVERIFIER_S = 600  # the API checks at most every 10 minutes whether a more recent list was written
_DATE_ENTETE = re.compile(r"mis à jour le (\d{2})/(\d{2})/(\d{4})")


def dossier_maj() -> str | None:
    from app.config import get_settings

    return get_settings().medicaments_maj_dir


def _date_entete(chemin: str) -> tuple[int, int, int] | None:
    try:
        with open(chemin, encoding="utf-8") as f:
            entete = "".join(next(f, "") for _ in range(3))
    except OSError:
        return None
    m = _DATE_ENTETE.search(entete)
    return (int(m[3]), int(m[2]), int(m[1])) if m else None


def plus_recente(nom: str, dossier: str | None) -> str:
    """Path of the list `nom` to read: the one in the updated folder if its date is at least that of the shipped list (a
    new version of the application can ship a list more recent than the last update)."""
    livree = os.path.join(DOSSIER_DATA, nom)
    if not dossier or (date_maj := _date_entete(os.path.join(dossier, nom))) is None:
        return livree
    date_livree = _date_entete(livree)
    return os.path.join(dossier, nom) if date_livree is None or date_maj >= date_livree else livree


# Step 13.5a (product sold in Israel only): the Israeli Ministry of Health registry is the ONLY database (autocomplete, draft
# warnings, Jarvis's tools), for all accounts.
REGISTRE = Base(plus_recente("medicaments_il.txt", dossier_maj()))
# Brands of other countries, only RECOGNISED ("Doliprane" said by a French-speaking doctor → Jarvis suggests the registry
# molecule): never suggested or accepted. French list = BDPM frozen on 18/10/2026 (owner's choice in 13.5a: no more updates).
# Key = name of the country as Jarvis reads it ("sold in France").
# Step 13.8b: first, the brands WITHDRAWN from the Israeli registry ("Prozac", cancelled in 2024), recognised the same way
# (`python -m app.data.maj_israel`, cancelled entries): an Israeli doctor still says them.
FICHIER_RETIRES = os.path.join(DOSSIER_DATA, "medicaments_il_retires.txt")
ETRANGERES = {
    "Israël": Base(plus_recente("medicaments_il_retires.txt", dossier_maj()), autocompletion=False),
    "France": Base(os.path.join(DOSSIER_DATA, "marques_francaises.txt"), autocompletion=False),
}
# What Jarvis reads in the tool's refusal: "it is …".
PROVENANCES = {"Israël": "une marque retirée du registre israélien (elle n'est plus vendue en Israël)",
               "France": "un médicament vendu en France"}


# Hebrew brands of the registry → their Latin form (step 13.1f3b, `python -m app.data.maj_israel`): file
# medicaments_il_marques.txt, read by `marques_hebreu` (the most recent of the lists, like the registry).
MARQUE_MIN = 5  # letters: "שלוש" (three), "טבע", "אלה" are common words that also start brands
_LIAISON = "ובהלמשכ"  # letters joined in front of a Hebrew word ("ופרומניקס" = "and Promnix"), like llm
_marques: dict[str, str] | None = None


def lire_marques(chemin) -> dict[str, str]:
    marques = {}
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            if ligne.strip() and not ligne.startswith("#") and "\t" in ligne:
                hebreu, latin = ligne.rstrip("\r\n").split("\t", 1)
                marques[hebreu] = latin
    return marques


def marques_hebreu() -> dict[str, str]:
    """Only the Latin names the Israeli database recognises: those the draft warning will accept."""
    global _marques
    rafraichir()
    if _marques is None:
        chemin = plus_recente("medicaments_il_marques.txt", dossier_maj())
        lues = lire_marques(chemin) if os.path.exists(chemin) else {}
        _marques = {h: latin for h, latin in lues.items() if est_medicament_valide(latin)}
    return _marques


def _etats() -> dict[str, tuple[str, float]]:
    """Each list to read: its path and its modification date."""
    etats = {}
    for nom in FICHIERS_MAJ:
        chemin = plus_recente(nom, dossier_maj())
        etats[nom] = (chemin, os.path.getmtime(chemin) if os.path.exists(chemin) else 0.0)
    return etats


_lues = _etats()
_prochaine_verification = 0.0


def rafraichir(force: bool = False) -> None:
    """Step 13.8c: rereads the lists if the worker wrote more recent ones, without restarting the API. Checked at most
    every REVERIFIER_S seconds (`force`: right away). The databases are replaced in place: all the code that holds them
    (Jarvis, draft, autocomplete) sees the new list."""
    global _marques, _prochaine_verification
    maintenant = time.monotonic()
    if not force and maintenant < _prochaine_verification:
        return
    _prochaine_verification = maintenant + REVERIFIER_S
    etats = _etats()
    if etats == _lues:
        return
    REGISTRE.__dict__.update(Base(etats["medicaments_il.txt"][0]).__dict__)
    ETRANGERES["Israël"].__dict__.update(Base(etats["medicaments_il_retires.txt"][0], autocompletion=False).__dict__)
    _marques = None
    molecules_du_nom.cache_clear()
    _lues.clear()
    _lues.update(etats)
    log.info("Liste israélienne des médicaments relue : %s", etats["medicaments_il.txt"][0])


def _cle_hebreu(mot: str) -> str:
    return re.sub(r"[^א-ת]", "", _GERESH.sub("", _norm(mot)))


def marques_entendues(texte: str) -> list[tuple[str, str]]:
    """Registry brands said in Hebrew in this text, in order, once each: (Hebrew name, Latin name).
    Up to 3 prefix letters tolerated in front ("ופרומניקס")."""
    index = {_cle_hebreu(h): (h, latin) for h, latin in marques_hebreu().items()}
    vues: list[tuple[str, str]] = []
    for mot in re.findall(r"[א-ת'\"׳״]+", texte or ""):
        cle = _cle_hebreu(mot)
        for i in range(min(4, len(cle))):
            if i and cle[i - 1] not in _LIAISON:
                break
            trouvee = index.get(cle[i:]) if len(cle) - i >= MARQUE_MIN else None
            if trouvee:
                if trouvee not in vues:
                    vues.append(trouvee)
                break
    return vues


def est_medicament_valide(nom: str) -> bool:
    """Does the drug exist in the Israeli registry? Used to flag drugs invented by the AI, and a drug that is not sold in
    Israel ("Doliprane").

    The registry contains full labels ("ACAMOL", "MOXYPEN FORTE 250 MG/5 ML") while the doctor says "Acamol" or "paracetamol
    1 g": so the name (without dose) is compared with the start of the names in the database.
    The longest recognised start is kept; a generic first word ("acid") or one that is too short must be followed by a second
    recognised word. Extra words ("Ventolin spray") are tolerated.
    """
    rafraichir()
    return _debut_reconnu(nom, REGISTRE) is not None


def _debut_reconnu(nom: str, b: Base) -> str | None:
    """The longest start of the name present in the database ("paracetamol accord"), or None if it does not identify a
    drug (unknown, or generic / too short first word without a recognised second word)."""
    mots = _mots_du_nom(nom)
    reconnus = 0
    for i in range(1, len(mots) + 1):
        if " ".join(mots[:i]) in b.debuts_de_noms:
            reconnus = i
        else:
            break
    if reconnus == 0 or ((mots[0] in MOTS_GENERIQUES or len(mots[0]) < 3) and reconnus < 2):
        return None
    return " ".join(mots[:reconnus])


def substances(nom: str, b: Base = REGISTRE) -> list[str]:
    """Molecules (normalised keys: "paracetamol") that the prescribed drug surely contains, according to the registry:
    "Acamol 500 mg" -> ["paracetamol"], "Augmentin" -> ["amoxicillin", "clavulanic acid"].
    Empty list if the name is unknown to the database or its composition is not given (step 12.10c)."""
    debut = _debut_reconnu(nom, b)
    return sorted(b.molecules_par_debut.get(debut, ())) if debut else []


def nom_molecule(cle: str, b: Base = REGISTRE) -> str:
    """Displayed name of a molecule: "Paracetamol" (Israeli registry), "Paracétamol" (French list)."""
    return b.noms_molecules.get(cle, cle.capitalize())


@dataclass(frozen=True)
class MarqueEtrangere:
    pays: str  # list that knows this name: "France" for "Doliprane", "Israël" (withdrawn) for "Prozac"
    molecules: list[str]  # its molecules under their name in the registry ("Paracetamol"), [] if one is missing
    origine: list[str]  # its molecules under their name in this country's list ("Paracétamol")


def _cle_dans(cle: str, b: Base) -> str | None:
    """The molecule under its key in another database: French and English often differ only by the ending ("amoxicilline"
    / "amoxicillin", "acide acetylsalicylique" / "acetylsalicylic acid")."""
    candidates = [cle, cle.removesuffix("e"), f"{cle}e"]
    if cle.startswith("acide ") and cle.endswith("ique"):
        candidates.append(f"{cle[6:-3]}c acid")
    if cle.endswith("ic acid"):
        candidates.append(f"acide {cle[:-6]}que")
    return next((c for c in candidates if c in b.noms_molecules), None)


@functools.lru_cache(maxsize=8192)  # the search across the patients goes over the same pieces of text again
def molecules_du_nom(nom: str) -> frozenset[str]:
    """Step 13.6a2b: molecules (registry keys: "metformin") of a drug named in any way: registry name ("Metformin",
    "Glucophage", "מטפורמין"), molecule said in French ("metformine", "acide acétylsalicylique") or brand of another
    country ("Doliprane", "aspirine"). Empty if it is not a recognised drug ("diabète"), or if one of its molecules is
    missing from the registry."""
    if _debut_reconnu(nom, REGISTRE) is not None:
        return frozenset(substances(nom))
    mots = _mots_du_nom(nom)
    for i in range(len(mots), 0, -1):  # the longest first: "acide acetylsalicylique", not "acide"
        if i == 1 and (mots[0] in MOTS_GENERIQUES or len(mots[0]) < 3):
            break
        if cle := _cle_dans(" ".join(mots[:i]), REGISTRE):
            return frozenset({cle})
    for autre in ETRANGERES.values():
        if _debut_reconnu(nom, autre) is not None:
            cles = [_cle_dans(cle, REGISTRE) for cle in substances(nom, autre)]
            return frozenset(cles) if cles and None not in cles else frozenset()
    return frozenset()


def contient_molecules(texte: str | None, molecules: frozenset[str]) -> bool:
    """Does the text name a drug that contains ALL these molecules, wherever it is in the text and whatever its name?
    "Acamol si douleur, Cartia 100 mg" names acetylsalicylic acid (Cartia); "Moxypen" does not name all of Augmentin
    (amoxicillin without clavulanic acid)."""
    if not molecules or not texte:
        return False
    mots = re.sub(r"[\W_]+", " ", _GERESH.sub("", _norm(texte))).split()
    # 4 words are enough for the longest useful molecule name ("acide acetylsalicylique"); a digit stops it.
    return any(not mot[0].isdigit() and molecules <= molecules_du_nom(" ".join(mots[i:i + 4]))
               for i, mot in enumerate(mots))


def marque_etrangere(nom: str) -> MarqueEtrangere | None:
    """Step 12.10d: name missing from the Israeli registry but known to another country's list ("Doliprane"). Nothing is
    added in its place without the doctor's agreement: Jarvis is only told which molecule to suggest. None if the name
    is sold in Israel or unknown everywhere."""
    if est_medicament_valide(nom):
        return None
    for pays, autre in ETRANGERES.items():
        if _debut_reconnu(nom, autre) is None:
            continue
        origine = substances(nom, autre)
        cles = [_cle_dans(cle, REGISTRE) for cle in origine]
        return MarqueEtrangere(pays, [REGISTRE.noms_molecules[c] for c in cles] if cles and None not in cles else [],
                               [nom_molecule(c, autre) for c in origine])
    return None


@router.get("/verifier")
def verifier_medicament(nom: str = Query(..., min_length=1, max_length=200)):
    """Drug typed by hand into the prescription (18.3): same rule as the draft warnings and Jarvis (capitals, dose and
    extra words tolerated). Refused: the molecule of another country's brand, to suggest it."""
    if est_medicament_valide(nom):
        return {"valide": True, "molecules": []}
    etrangere = marque_etrangere(nom)
    return {"valide": False, "molecules": etrangere.molecules if etrangere else []}


# Step 19.2: "My frequent drugs", learned from the doctor's validated prescriptions (the most recent only: their habits of
# today, and a bounded computation even after years).
FREQUENTS_MAX = 20
FREQUENTS_FOIS_MIN = 2
FREQUENTS_CONSULTATIONS = 500


def medicaments_frequents(db: Session, doctor_id: int) -> list[dict]:
    """The drugs prescribed at least `FREQUENTS_FOIS_MIN` times by this doctor, from most to least frequent, with the
    spelling and dosage they use most. Never a draft, never a drug that has left the registry."""
    ordonnances = db.scalars(
        select(Consultation.ordonnance).join(Patient)
        .where(Patient.doctor_id == doctor_id, Consultation.status == "validated")
        .order_by(Consultation.validated_at.desc()).limit(FREQUENTS_CONSULTATIONS))
    fois: Counter[str] = Counter()
    ecritures: dict[str, Counter[str]] = defaultdict(Counter)
    posologies: dict[str, Counter[str]] = defaultdict(Counter)
    for ordonnance in ordonnances:
        for m in (ordonnance or {}).get("medicaments") or []:
            nom = " ".join(str(m.get("nom") or "").split())
            if not nom:
                continue
            cle = nom.casefold()
            fois[cle] += 1
            ecritures[cle][nom] += 1
            if posologie := " ".join(str(m.get("posologie") or "").split()):
                posologies[cle][posologie] += 1
    retenus = sorted((cle for cle, n in fois.items() if n >= FREQUENTS_FOIS_MIN), key=lambda c: (-fois[c], c))
    resultat = []
    for cle in retenus:
        nom = ecritures[cle].most_common(1)[0][0]
        if est_medicament_valide(nom):
            resultat.append({"nom": nom, "posologie": posologies[cle].most_common(1)[0][0] if posologies[cle] else "",
                             "fois": fois[cle]})
        if len(resultat) == FREQUENTS_MAX:
            break
    return resultat


@router.get("/frequents")
def frequents(db: Session = Depends(get_db), doctor: Doctor = Depends(current_doctor)):
    """Suggested first in the prescription (19.2): their own prescriptions, nothing else."""
    rafraichir()
    return {"medicaments": medicaments_frequents(db, doctor.id)}


@router.get("/search")
def search_medicaments(q: str = Query(..., min_length=2)):
    """The doctor's autocomplete, in the Israeli registry: only the drawer of the first 2 letters is searched."""
    rafraichir()
    query_norm = _norm(q)
    resultats = []
    for nom_norm, nom_reel in REGISTRE.index.get(query_norm[:2], []):
        if query_norm in nom_norm:
            resultats.append(nom_reel)
            if len(resultats) >= 10:
                break
    return {"resultats": resultats}
