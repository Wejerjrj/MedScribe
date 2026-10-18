"""Même molécule deux fois sur une ordonnance (étape 12.10c) : « Acamol 500 mg + Paracetamol 1 g », « Doliprane +
Dafalgan ». Sans IA : molécules lues dans la base officielle du pays du cabinet (`medicaments.substances`).

La dose totale par jour n'est donnée que si elle se lit sans doute (une seule dose, dans le nom ou la posologie, et un
nombre de prises par jour reconnu, en français, anglais ou hébreu) ; sinon l'alerte demande de la vérifier. Mieux vaut
pas de total qu'un total faux.
"""

import re
from dataclasses import dataclass

from app.langues import VIRGULE_DECIMALE
from app.routers.medicaments import nom_molecule, substances

_NOMBRE = r"\d+(?:[.,]\d+)?"
# Une dose en masse : « 500 mg », « 1 g », « 1,5g », « 100 µg » (pas « 5 ml »).
_DOSE = re.compile(rf"({_NOMBRE})\s*(mg|g|µg|mcg|microgrammes?)(?![\w/])", re.IGNORECASE)
_EN_MG = {"mg": 1, "g": 1000, "µg": 0.001, "mcg": 0.001, "microgramme": 0.001, "microgrammes": 0.001}
# Une concentration (« 250 mg/5 ml », « 20 mg/ml ») ou deux molécules (« 37,5 mg/325 mg ») : dose par prise illisible.
_PAR_UNITE = re.compile(rf"{_NOMBRE}\s*(?:mg|g|µg|mcg)\s*/", re.IGNORECASE)

_MOTS_NOMBRES = {"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6,
                 "once": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
                 "פעם": 1, "אחת": 1, "שתיים": 2, "שלוש": 3, "ארבע": 4, "חמש": 5, "שש": 6}
# Un nombre en chiffres (« x3 » compris) ou en toutes lettres (mot entier : « une », jamais la fin de « brune »).
_N = rf"(\d+|(?<!\w)(?:{'|'.join(_MOTS_NOMBRES)})(?!\w))"
_JUSQUA = rf"(?:{_N}\s*(?:à|a|-|to|או|עד)\s*)?"  # « 1 à 2 », « 1-2 », « 3 to 4 » : on garde le plus grand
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
# Une prise toutes les N heures.
_INTERVALLE = re.compile(rf"(?:toutes\s*les|every|כל)\s*{_JUSQUA}{_N}\s*(?:h|heures|hours?|שעות)\b")
# « par jour » sans nombre de prises : une prise par jour (« 1 sachet par jour »).
_PAR_JOUR = re.compile(r"(?:par|/)\s*(?:jour|j)\b|\b(?:per|a)\s*day\b|\bdaily\b|ביום|ליום")
# Nombre d'unités par prise, en tête de posologie : « 2 comprimés », « 1 à 2 gélules », « 2 טבליות ».
_UNITES = re.compile(rf"^\s*{_JUSQUA}{_N}\s*(?:comprimés?|cp|gélules?|sachets?|capsules?|caps|tablets?|caplets?|"
                     r"suppositoires?|טבליות|טבלית|כמוסות|כמוסה|קפליות)\b")


def _nombre(texte: str | None) -> int | None:
    if texte is None:
        return None
    return int(texte) if texte.isdigit() else _MOTS_NOMBRES.get(texte)


def _plus_grand(m: re.Match) -> int:
    """Le plus grand nombre d'une fourchette (« 1 à 2 » -> 2), ou le nombre seul."""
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
    """Dose maximale par jour en mg, ou None si elle ne se lit pas sans doute."""
    posologie = (posologie or "").casefold()
    if _PAR_UNITE.search(nom) or _PAR_UNITE.search(posologie):
        return None
    doses_nom, doses_poso = _dose_mg(nom), _dose_mg(posologie)
    if len(doses_nom) > 1 or len(doses_poso) > 1 or (doses_nom and doses_poso and doses_nom != doses_poso):
        return None  # plusieurs doses, ou nom et posologie qui se contredisent
    dose = (doses_nom or doses_poso or [None])[0]
    prises = _prises_par_jour(posologie)
    if dose is None or prises is None:
        return None
    m = _UNITES.search(posologie)
    unites = _plus_grand(m) if m and not doses_poso else 1  # « 1 g 3 fois » : la dose est déjà celle de la prise
    return dose * unites * prises


@dataclass
class Doublon:
    molecule: str  # nom affiché : « Paracétamol »
    noms: list[str]  # les lignes de l'ordonnance qui la contiennent, dans l'ordre
    total_mg: float | None  # dose totale par jour, None si une des doses ne se lit pas sans doute


def doublons(medicaments: list[dict], pays: str | None) -> list[Doublon]:
    """Molécules présentes dans au moins deux lignes de l'ordonnance (`{"nom", "posologie"}`), dans l'ordre."""
    lignes_par_molecule: dict[str, list[dict]] = {}
    for m in medicaments:
        for cle in substances(m.get("nom", ""), pays):
            lignes_par_molecule.setdefault(cle, []).append(m)
    trouves = []
    for cle, lignes in lignes_par_molecule.items():
        if len(lignes) < 2:
            continue
        doses = [dose_par_jour_mg(m.get("nom", ""), m.get("posologie", "")) for m in lignes]
        # Une ligne à plusieurs molécules (« Ixprim ») : sa dose ne dit pas laquelle est celle de cette molécule.
        if any(len(substances(m.get("nom", ""), pays)) > 1 for m in lignes):
            doses = [None]
        total = sum(doses) if None not in doses else None
        trouves.append(Doublon(nom_molecule(cle, pays), [m.get("nom", "") for m in lignes], total))
    return trouves


def ecrire_dose(mg: float, langue: str) -> str:
    """« 5 g », « 4,5 g » (virgule en français), « 800 mg »."""
    valeur, unite = (mg / 1000, "g") if mg >= 1000 else (mg, "mg")
    texte = f"{round(valeur, 2):g}"
    return f"{texte.replace('.', ',') if langue in VIRGULE_DECIMALE else texte} {unite}"


def noms_lies(d: Doublon) -> str:
    return " + ".join(d.noms)
