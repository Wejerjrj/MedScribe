"""Registre israélien des médicaments, seule base (`REGISTRE`) : liste la plus récente,
autocomplétion, `est_medicament_valide`, marques étrangères ou retirées reconnues (jamais proposées), molécules d'un
nom."""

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
# Réservé aux médecins connectés, comme le reste de l'API (évite l'usage de la route comme service public gratuit).
router = APIRouter(prefix="/api/medicaments", tags=["medicaments"], dependencies=[Depends(current_doctor)])

# Geresh / gershayim entre deux lettres hébraïques (« מאונג'רו », « ג׳ל ») : partie du mot, pas une séparation.
_GERESH = re.compile(r"(?<=[א-ת])['\"׳״’](?=[א-ת])")


def _norm(s: str) -> str:
    """Normalise le texte pour la recherche (minuscules, sans accents ni points-voyelles hébreux)."""
    s = unicodedata.normalize("NFKD", s.casefold())
    return "".join(c for c in s if not unicodedata.combining(c))


def _mots_du_nom(texte: str) -> list[str]:
    """Mots du nom, avant le dosage : « PARACETAMOL ACCORD 500 mg » -> ["paracetamol", "accord"]."""
    mots = []
    for mot in re.sub(r"[\W_]+", " ", _GERESH.sub("", _norm(texte))).split():
        if mot[0].isdigit():  # début du dosage (500 mg, 1 g, 10 mg/mL...)
            break
        mots.append(mot)
    return mots


# Premiers mots trop génériques pour identifier un médicament à eux seuls (« acide folique » oui, « acide » seul non) :
# substances chimiques courantes, formes galéniques (« crème », « collyre »...) et, pour le registre israélien, leurs
# équivalents anglais et hébreux (« sodium », « tablets », « טבליות »...) et les mots de gamme (« children »).
MOTS_GENERIQUES = {
    "acide", "bicarbonate", "calcium", "carbonate", "chlorure", "citrate", "complexe", "eau", "extrait", "fer",
    "gluconate", "glucose", "huile", "hydroxyde", "lactate", "magnesium", "oxyde", "phosphate", "potassium", "sel",
    "sels", "serum", "sodium", "solution", "sulfate", "vitamine", "zinc",
    "ampoule", "bain", "baume", "capsule", "collyre", "comprime", "comprimes", "creme", "emulsion", "gel", "gelule",
    "gelules", "granules", "lotion", "pastille", "pastilles", "pate", "pommade", "poudre", "savon", "sirop", "spray",
    "suppositoire", "the", "tisane",
    # anglais (registre israélien)
    "acid", "baby", "capsules", "chloride", "children", "cream", "dextrose", "drops", "eye", "for", "iron", "junior",
    "kids", "medical", "nasal", "ointment", "oral", "oxide", "oxygen", "powder", "saline", "suppositories", "syrup",
    "tablets", "vitamin", "water",
    # hébreu (registre israélien) : sodium, calcium, potassium, magnésium, vitamine, acide, oxygène, eau, comprimés,
    # gélules, crème, pommade, gel, sirop, gouttes, solution, spray, poudre, enfants
    "סודיום", "סידן", "אשלגן", "מגנזיום", "ויטמין", "חומצה", "חמצן", "מים", "טבליות", "כמוסות", "קרם", "משחה", "גל",
    "סירופ", "טיפות", "תמיסה", "תרסיס", "אבקה", "ילדים",
}


class Base:
    """Liste officielle d'un pays, indexée pour la vérification (débuts de noms) et l'autocomplétion (tiroirs)."""

    def __init__(self, fichier: str, autocompletion: bool = True):
        self.fichier = fichier
        self.autocompletion = autocompletion
        # Tiroirs : les médicaments rangés par leurs 2 premières lettres (autocomplétion rapide).
        self.index = defaultdict(list)
        # Tous les débuts de noms de la base : « paracetamol », « paracetamol accord », « acide folique », ...
        self.debuts_de_noms = set()
        # Étape 12.10c : début de nom -> molécules contenues par TOUS les produits qui commencent ainsi (« acamol » =
        # paracétamol, même si « Acamol Focus » contient aussi de l'aspirine) ; molécule -> nom affiché.
        self.molecules_par_debut: dict[str, frozenset[str]] = {}
        self.noms_molecules: dict[str, str] = {}
        # Chemin absolu : la base doit se charger quel que soit le dossier de lancement de l'application (sinon elle
        # serait vide et TOUS les médicaments seraient signalés comme inventés).
        if not os.path.exists(fichier):
            log.error("Base de médicaments introuvable : %s", fichier)
            return
        with open(fichier, encoding="utf-8") as f:
            for line in f:
                nom, _, molecules = line.strip().partition("\t")  # « DOLIPRANE 1000 mg<tab>PARACÉTAMOL »
                if nom and not nom.startswith("#"):  # en-tête (source, date) : sinon « source » serait un médicament
                    self._ajouter(nom, [m for m in molecules.split(" + ") if m])

    def _ajouter(self, nom: str, molecules: list[str]) -> None:
        mots = _mots_du_nom(nom)
        cles = frozenset(_norm(m) for m in molecules)
        for m in molecules:
            self.noms_molecules.setdefault(_norm(m), m.capitalize())
        for i in range(1, len(mots) + 1):
            debut = " ".join(mots[:i])
            self.debuts_de_noms.add(debut)
            if cles:  # composition inconnue : ce produit ne retire rien aux autres
                connues = self.molecules_par_debut.get(debut)
                self.molecules_par_debut[debut] = cles if connues is None else connues & cles
            # « vitamine d3 » doit aussi reconnaître « vitamine d » (idem b12 -> b) : forme courante à l'oral.
            if (court := mots[i - 1].rstrip("0123456789")) != mots[i - 1] and court:
                self.debuts_de_noms.add(" ".join([*mots[:i - 1], court]))
        nom_norm = _norm(nom)
        if self.autocompletion and len(nom_norm) >= 2:
            self.index[nom_norm[:2]].append((nom_norm, nom))


DOSSIER_DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
# Étape 13.8c : le worker réécrit chaque semaine ces listes dans un dossier partagé (`MEDICAMENTS_MAJ_DIR`) ; on prend
# la plus récente des deux (livrée avec l'application ou mise à jour), d'après la date de leur en-tête.
FICHIERS_MAJ = ("medicaments_il.txt", "medicaments_il_retires.txt", "medicaments_il_marques.txt")
REVERIFIER_S = 600  # l'API regarde au plus toutes les 10 minutes si une liste plus récente a été écrite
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
    """Chemin de la liste `nom` à lire : celle du dossier mis à jour si sa date est au moins celle de la liste livrée
    (une nouvelle version de l'application peut livrer une liste plus récente que la dernière mise à jour)."""
    livree = os.path.join(DOSSIER_DATA, nom)
    if not dossier or (date_maj := _date_entete(os.path.join(dossier, nom))) is None:
        return livree
    date_livree = _date_entete(livree)
    return os.path.join(dossier, nom) if date_livree is None or date_maj >= date_livree else livree


# Étape 13.5a (produit vendu en Israël seulement) : le registre du ministère de la Santé israélien est la SEULE base
# (autocomplétion, alertes du brouillon, outils de Jarvis), pour tous les comptes.
REGISTRE = Base(plus_recente("medicaments_il.txt", dossier_maj()))
# Marques d'autres pays, seulement RECONNUES (« Doliprane » dit par un médecin francophone → Jarvis propose la molécule
# du registre) : jamais proposées ni acceptées. Liste française = BDPM figée le 18/10/2026 (choix du propriétaire en
# 13.5a : plus de mise à jour). Clé = nom du pays tel que Jarvis le lit (« vendu en France »).
# Étape 13.8b : en premier, les marques RETIRÉES du registre israélien (« Prozac », annulé en 2024), reconnues de la
# même façon (`python -m app.data.maj_israel`, fiches annulées) : un médecin israélien les dit encore.
FICHIER_RETIRES = os.path.join(DOSSIER_DATA, "medicaments_il_retires.txt")
ETRANGERES = {
    "Israël": Base(plus_recente("medicaments_il_retires.txt", dossier_maj()), autocompletion=False),
    "France": Base(os.path.join(DOSSIER_DATA, "marques_francaises.txt"), autocompletion=False),
}
# Ce que Jarvis lit dans le refus de l'outil : « c'est … ».
PROVENANCES = {"Israël": "une marque retirée du registre israélien (elle n'est plus vendue en Israël)",
               "France": "un médicament vendu en France"}


# Marques hébraïques du registre → leur forme latine (étape 13.1f3b, `python -m app.data.maj_israel`) : fichier
# medicaments_il_marques.txt, lu par `marques_hebreu` (la plus récente des listes, comme le registre).
MARQUE_MIN = 5  # lettres : « שלוש » (trois), « טבע », « אלה » sont des mots courants qui commencent aussi des marques
_LIAISON = "ובהלמשכ"  # lettres collées devant un mot hébreu (« ופרומניקס » = « et Promnix »), comme llm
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
    """Seulement les noms latins que la base israélienne reconnaît : ceux que l'alerte du brouillon acceptera."""
    global _marques
    rafraichir()
    if _marques is None:
        chemin = plus_recente("medicaments_il_marques.txt", dossier_maj())
        lues = lire_marques(chemin) if os.path.exists(chemin) else {}
        _marques = {h: latin for h, latin in lues.items() if est_medicament_valide(latin)}
    return _marques


def _etats() -> dict[str, tuple[str, float]]:
    """Chaque liste à lire : son chemin et sa date de modification."""
    etats = {}
    for nom in FICHIERS_MAJ:
        chemin = plus_recente(nom, dossier_maj())
        etats[nom] = (chemin, os.path.getmtime(chemin) if os.path.exists(chemin) else 0.0)
    return etats


_lues = _etats()
_prochaine_verification = 0.0


def rafraichir(force: bool = False) -> None:
    """Étape 13.8c : relit les listes si le worker en a écrit de plus récentes, sans redémarrer l'API. Regardé au plus
    toutes les REVERIFIER_S secondes (`force` : tout de suite). Les bases sont remplacées sur place : tout le code qui
    les tient (Jarvis, brouillon, autocomplétion) voit la nouvelle liste."""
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
    """Marques du registre dites en hébreu dans ce texte, dans l'ordre, une fois chacune : (nom hébreu, nom latin).
    Jusqu'à 3 lettres de liaison tolérées devant (« ופרומניקס »)."""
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
    """Le médicament existe-t-il dans le registre israélien ? Sert à signaler les médicaments inventés par l'IA, et
    un médicament qui n'est pas vendu en Israël (« Doliprane »).

    Le registre contient des libellés complets (« ACAMOL », « MOXYPEN FORTE 250 MG/5 ML ») alors que le médecin dit
    « Acamol » ou « paracétamol 1 g » : on compare donc le nom (sans dosage) au début des noms de la base.
    On retient le plus long début reconnu ; un premier mot générique (« acid ») ou trop court doit être suivi d'un
    second mot reconnu. Les mots en plus (« Ventolin spray ») sont tolérés.
    """
    rafraichir()
    return _debut_reconnu(nom, REGISTRE) is not None


def _debut_reconnu(nom: str, b: Base) -> str | None:
    """Le plus long début du nom présent dans la base (« paracetamol accord »), ou None s'il n'identifie pas un
    médicament (inconnu, ou premier mot générique / trop court sans second mot reconnu)."""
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
    """Molécules (clés normalisées : « paracetamol ») que contient à coup sûr le médicament prescrit, d'après le
    registre : « Acamol 500 mg » -> ["paracetamol"], « Augmentin » -> ["amoxicillin", "clavulanic acid"].
    Liste vide si le nom est inconnu de la base ou sa composition non donnée (étape 12.10c)."""
    debut = _debut_reconnu(nom, b)
    return sorted(b.molecules_par_debut.get(debut, ())) if debut else []


def nom_molecule(cle: str, b: Base = REGISTRE) -> str:
    """Nom affiché d'une molécule : « Paracetamol » (registre israélien), « Paracétamol » (liste française)."""
    return b.noms_molecules.get(cle, cle.capitalize())


@dataclass(frozen=True)
class MarqueEtrangere:
    pays: str  # liste qui connaît ce nom : « France » pour « Doliprane », « Israël » (retirée) pour « Prozac »
    molecules: list[str]  # ses molécules sous leur nom dans le registre (« Paracetamol »), [] s'il en manque une
    origine: list[str]  # ses molécules sous leur nom dans la liste de ce pays (« Paracétamol »)


def _cle_dans(cle: str, b: Base) -> str | None:
    """La molécule sous sa clé dans une autre base : français et anglais ne diffèrent souvent que par la fin
    (« amoxicilline » / « amoxicillin », « acide acetylsalicylique » / « acetylsalicylic acid »)."""
    candidates = [cle, cle.removesuffix("e"), f"{cle}e"]
    if cle.startswith("acide ") and cle.endswith("ique"):
        candidates.append(f"{cle[6:-3]}c acid")
    if cle.endswith("ic acid"):
        candidates.append(f"acide {cle[:-6]}que")
    return next((c for c in candidates if c in b.noms_molecules), None)


@functools.lru_cache(maxsize=8192)  # la recherche dans la patientèle repasse les mêmes morceaux de texte
def molecules_du_nom(nom: str) -> frozenset[str]:
    """Étape 13.6a2b : molécules (clés du registre : « metformin ») d'un médicament nommé de n'importe quelle façon :
    nom du registre (« Metformin », « Glucophage », « מטפורמין »), molécule dite en français (« metformine »,
    « acide acétylsalicylique ») ou marque d'un autre pays (« Doliprane », « aspirine »). Vide si ce n'est pas un
    médicament reconnu (« diabète »), ou si une de ses molécules manque au registre."""
    if _debut_reconnu(nom, REGISTRE) is not None:
        return frozenset(substances(nom))
    mots = _mots_du_nom(nom)
    for i in range(len(mots), 0, -1):  # le plus long d'abord : « acide acetylsalicylique », pas « acide »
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
    """Le texte cite-t-il un médicament qui contient TOUTES ces molécules, où qu'il soit dans le texte et quel que
    soit son nom ? « Acamol si douleur, Cartia 100 mg » cite l'acide acétylsalicylique (Cartia) ; « Moxypen » ne
    cite pas tout l'Augmentin (amoxicilline sans acide clavulanique)."""
    if not molecules or not texte:
        return False
    mots = re.sub(r"[\W_]+", " ", _GERESH.sub("", _norm(texte))).split()
    # 4 mots suffisent pour le plus long nom de molécule utile (« acide acetylsalicylique ») ; un chiffre l'arrête.
    return any(not mot[0].isdigit() and molecules <= molecules_du_nom(" ".join(mots[i:i + 4]))
               for i, mot in enumerate(mots))


def marque_etrangere(nom: str) -> MarqueEtrangere | None:
    """Étape 12.10d : nom absent du registre israélien mais connu de la liste d'un autre pays (« Doliprane »). Rien
    n'est ajouté à sa place sans l'accord du médecin : on dit seulement à Jarvis quelle molécule lui proposer. None si
    le nom est vendu en Israël ou inconnu partout."""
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
    """Médicament tapé à la main dans l'ordonnance (18.3) : même règle que les alertes du brouillon et Jarvis
    (majuscules, dose et mots en plus tolérés). Refusé : la molécule d'une marque d'un autre pays, pour la proposer."""
    if est_medicament_valide(nom):
        return {"valide": True, "molecules": []}
    etrangere = marque_etrangere(nom)
    return {"valide": False, "molecules": etrangere.molecules if etrangere else []}


# Étape 19.2 : « Mes médicaments fréquents », appris des ordonnances validées du médecin (les plus récentes seulement :
# ses habitudes d'aujourd'hui, et un calcul borné même après des années).
FREQUENTS_MAX = 20
FREQUENTS_FOIS_MIN = 2
FREQUENTS_CONSULTATIONS = 500


def medicaments_frequents(db: Session, doctor_id: int) -> list[dict]:
    """Les médicaments prescrits au moins `FREQUENTS_FOIS_MIN` fois par ce médecin, du plus au moins fréquent, avec
    l'écriture et la posologie qu'il emploie le plus. Jamais un brouillon, jamais un médicament sorti du registre."""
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
    """Proposés en premier dans l'ordonnance (19.2) : ses propres prescriptions, rien d'autre."""
    rafraichir()
    return {"medicaments": medicaments_frequents(db, doctor.id)}


@router.get("/search")
def search_medicaments(q: str = Query(..., min_length=2)):
    """Autocomplétion du médecin, dans le registre israélien : on ne fouille que le tiroir des 2 premières lettres."""
    rafraichir()
    query_norm = _norm(q)
    resultats = []
    for nom_norm, nom_reel in REGISTRE.index.get(query_norm[:2], []):
        if query_norm in nom_norm:
            resultats.append(nom_reel)
            if len(resultats) >= 10:
                break
    return {"resultats": resultats}
