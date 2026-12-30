"""The same molecule twice on a prescription (step 12.10c): "Acamol 500 mg + Paracetamol 1 g", "Acamol + Dexamol". No AI:
molecules read from the Israeli registry (`medicaments.substances`).

The total daily dose is given only if it can be read without doubt (a single dose, in the name or the dosage, and a
recognised number of doses per day, in French, English or Hebrew); otherwise the warning asks to check it. Better no total
than a wrong total.
"""

import re
from dataclasses import dataclass

from app.langues import VIRGULE_DECIMALE
from app.routers.medicaments import nom_molecule, substances

_NOMBRE = r"\d+(?:[.,]\d+)?"
# A dose by mass: "500 mg", "1 g", "1,5g", "100 µg" (not "5 ml").
_DOSE = re.compile(rf"({_NOMBRE})\s*(mg|g|µg|mcg|microgrammes?)(?![\w/])", re.IGNORECASE)
_EN_MG = {"mg": 1, "g": 1000, "µg": 0.001, "mcg": 0.001, "microgramme": 0.001, "microgrammes": 0.001}
# A concentration ("250 mg/5 ml", "20 mg/ml") or two molecules ("37,5 mg/325 mg"): the dose per intake cannot be read.
_PAR_UNITE = re.compile(rf"{_NOMBRE}\s*(?:mg|g|µg|mcg)\s*/", re.IGNORECASE)

_MOTS_NOMBRES = {"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6,
                 "once": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
                 "פעם": 1, "אחת": 1, "שתיים": 2, "שלוש": 3, "ארבע": 4, "חמש": 5, "שש": 6}
# A number in digits ("x3" included) or in words (whole word: "une", never the end of "brune").
_N = rf"(\d+|(?<!\w)(?:{'|'.join(_MOTS_NOMBRES)})(?!\w))"
_JUSQUA = rf"(?:{_N}\s*(?:à|a|-|to|או|עד)\s*)?"  # "1 à 2", "1-2", "3 to 4": we keep the largest
# Nombre de prises par jour.
_PRISES = [
    re.compile(rf"{_JUSQUA}{_N}\s*(?:fois|x)\s*(?:par|/|\s)\s*(?:jour|j|24\s*h)\b"),
    re.compile(rf"\bx\s*{_N}\s*/\s*(?:jour|j)\b"),
    re.compile(rf"{_JUSQUA}{_N}\s*(?:times|x)\s*(?:a|per|/)\s*day\b"),
    re.compile(rf"{_JUSQUA}{_N}\s*times\s*daily\b"),
    re.compile(rf"{_JUSQUA}{_N}\s*פעמים\s*(?:ביום|ליום)"),
]
_PRISES_MOTS = [(re.compile(r"\btwice\s*(?:(?:a|per)\s*day|daily)"), 2),
                (re.compile(r"\bonce\s*(?:(?:a|per)\s*day|daily)"), 1),
                (re.compile(r"פעמיים\s*(?:ביום|ליום)"), 2), (re.compile(r"פעם\s*(?:אחת\s*)?(?:ביום|ליום)"), 1),
                (re.compile(r"\bmatin,?\s*midi\s*et\s*soir\b"), 3), (re.compile(r"\bmatin\s*et\s*soir\b"), 2)]
# One dose every N hours.
_INTERVALLE = re.compile(rf"(?:toutes\s*les|every|כל)\s*{_JUSQUA}{_N}\s*(?:h|heures|hours?|שעות)\b")
# "per day" without a number of doses: one dose a day ("1 sachet par jour").
_PAR_JOUR = re.compile(r"(?:par|/)\s*(?:jour|j)\b|\b(?:per|a)\s*day\b|\bdaily\b|ביום|ליום")
# Number of units per dose, at the start of the dosage: "2 comprimés", "1 à 2 gélules", "2 טבליות".
_UNITES = re.compile(rf"^\s*{_JUSQUA}{_N}\s*(?:comprimés?|cp|gélules?|sachets?|capsules?|caps|tablets?|caplets?|"
                     r"suppositoires?|טבליות|טבלית|כמוסות|כמוסה|קפליות)\b")


def _nombre(texte: str | None) -> int | None:
    if texte is None:
        return None
    return int(texte) if texte.isdigit() else _MOTS_NOMBRES.get(texte)


def _plus_grand(m: re.Match) -> int:
    """The largest number of a range ("1 to 2" -> 2), or the number alone."""
    return max(n for n in (_nombre(g) for g in m.groups()) if n is not None)


def _dose_mg(texte: str) -> list[float]:
    return [float(n.replace(",", ".")) * _EN_MG[u.casefold()] for n, u in _DOSE.findall(texte)]


def _prises_par_jour(posologie: str) -> int | None:
    for motif in _PRISES:
        if m := motif.search(posologie):
            return _plus_grand(m)
    for motif, prises in _PRISES_MOTS:
        if motif.search(posologie):
            return prises
    if (m := _INTERVALLE.search(posologie)) and 0 < (heures := _plus_grand(m)) <= 24:
        return 24 // heures
    return 1 if _PAR_JOUR.search(posologie) else None


def dose_par_jour_mg(nom: str, posologie: str) -> float | None:
    """Maximum daily dose in mg, or None if it cannot be read without doubt."""
    posologie = (posologie or "").casefold()
    if _PAR_UNITE.search(nom) or _PAR_UNITE.search(posologie):
        return None
    doses_nom, doses_poso = _dose_mg(nom), _dose_mg(posologie)
    if len(doses_nom) > 1 or len(doses_poso) > 1 or (doses_nom and doses_poso and doses_nom != doses_poso):
        return None  # several doses, or a name and a dosage that contradict each other
    dose = (doses_nom or doses_poso or [None])[0]
    prises = _prises_par_jour(posologie)
    if dose is None or prises is None:
        return None
    m = _UNITES.search(posologie)
    unites = _plus_grand(m) if m and not doses_poso else 1  # "1 g 3 times": the dose is already that of one intake
    return dose * unites * prises


@dataclass
class Doublon:
    molecule: str  # displayed name: "Paracetamol"
    noms: list[str]  # the prescription lines that contain it, in order
    total_mg: float | None  # total daily dose, None if one of the doses cannot be read without doubt


def doublons(medicaments: list[dict]) -> list[Doublon]:
    """Molecules present in at least two lines of the prescription (`{"nom", "posologie"}`), in order."""
    lignes_par_molecule: dict[str, list[dict]] = {}
    for m in medicaments:
        for cle in substances(m.get("nom", "")):
            lignes_par_molecule.setdefault(cle, []).append(m)
    trouves = []
    for cle, lignes in lignes_par_molecule.items():
        if len(lignes) < 2:
            continue
        doses = [dose_par_jour_mg(m.get("nom", ""), m.get("posologie", "")) for m in lignes]
        # A line with several molecules ("Augmentin"): its dose does not say which one belongs to this molecule.
        if any(len(substances(m.get("nom", ""))) > 1 for m in lignes):
            doses = [None]
        total = sum(doses) if None not in doses else None
        trouves.append(Doublon(nom_molecule(cle), [m.get("nom", "") for m in lignes], total))
    return trouves


def ecrire_dose(mg: float, langue: str) -> str:
    """"5 g", "4,5 g" (comma in French), "800 mg"."""
    valeur, unite = (mg / 1000, "g") if mg >= 1000 else (mg, "mg")
    texte = f"{round(valeur, 2):g}"
    return f"{texte.replace('.', ',') if langue in VIRGULE_DECIMALE else texte} {unite}"


def noms_lies(d: Doublon) -> str:
    return " + ".join(d.noms)
