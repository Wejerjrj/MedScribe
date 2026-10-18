import logging
import os
import re
import unicodedata
from collections import defaultdict

from fastapi import APIRouter, Depends, Query

from app.models import Doctor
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

    def __init__(self, fichier: str):
        self.fichier = fichier
        # Tiroirs : les médicaments rangés par leurs 2 premières lettres (autocomplétion rapide).
        self.index = defaultdict(list)
        # Tous les débuts de noms de la base : « paracetamol », « paracetamol accord », « acide folique », ...
        self.debuts_de_noms = set()
        # Chemin absolu : la base doit se charger quel que soit le dossier de lancement de l'application (sinon elle
        # serait vide et TOUS les médicaments seraient signalés comme inventés).
        if not os.path.exists(fichier):
            log.error("Base de médicaments introuvable : %s", fichier)
            return
        with open(fichier, encoding="utf-8") as f:
            for line in f:
                nom = line.strip()
                if nom and not nom.startswith("#"):  # en-tête (source, date) : sinon « source » serait un médicament
                    self._ajouter(nom)

    def _ajouter(self, nom: str) -> None:
        mots = _mots_du_nom(nom)
        for i in range(1, len(mots) + 1):
            self.debuts_de_noms.add(" ".join(mots[:i]))
            # « vitamine d3 » doit aussi reconnaître « vitamine d » (idem b12 -> b) : forme courante à l'oral.
            if (court := mots[i - 1].rstrip("0123456789")) != mots[i - 1] and court:
                self.debuts_de_noms.add(" ".join([*mots[:i - 1], court]))
        nom_norm = _norm(nom)
        if len(nom_norm) >= 2:
            self.index[nom_norm[:2]].append((nom_norm, nom))


DOSSIER_DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
# Une base par pays du cabinet (étape 12.10) : BDPM de l'ANSM en France, registre du ministère de la Santé en Israël.
BASES = {
    "FR": Base(os.path.join(DOSSIER_DATA, "medicaments.txt")),
    "IL": Base(os.path.join(DOSSIER_DATA, "medicaments_il.txt")),
}
PAYS_PAR_DEFAUT = "FR"  # comptes d'avant l'étape 12.8, évals, tests


def base(pays: str | None) -> Base:
    return BASES.get(pays or PAYS_PAR_DEFAUT, BASES[PAYS_PAR_DEFAUT])


def est_medicament_valide(nom: str, pays: str | None = PAYS_PAR_DEFAUT) -> bool:
    """Le médicament existe-t-il dans la base officielle du pays du cabinet ? Sert à signaler les médicaments inventés
    par l'IA (et, en Israël, un médicament qui n'y est pas vendu : « Doliprane »).

    La base contient des libellés complets (« DOLIPRANE 1000 mg », « PARACETAMOL ACCORD 500 mg ») alors que le médecin
    dit « Doliprane » ou « paracétamol 1 g » : on compare donc le nom (sans dosage) au début des noms de la base.
    On retient le plus long début reconnu ; un premier mot générique (« acide ») ou trop court doit être suivi d'un
    second mot reconnu. Les mots en plus (« Ventoline spray ») sont tolérés.
    """
    debuts = base(pays).debuts_de_noms
    mots = _mots_du_nom(nom)
    reconnus = 0
    for i in range(1, len(mots) + 1):
        if " ".join(mots[:i]) in debuts:
            reconnus = i
        else:
            break
    if reconnus == 0:
        return False
    if mots[0] in MOTS_GENERIQUES or len(mots[0]) < 3:
        return reconnus >= 2
    return True


@router.get("/search")
def search_medicaments(q: str = Query(..., min_length=2), doctor: Doctor = Depends(current_doctor)):
    """Autocomplétion du médecin, dans la base du pays de son cabinet : on ne fouille que le tiroir des 2 premières
    lettres."""
    query_norm = _norm(q)
    resultats = []
    for nom_norm, nom_reel in base(doctor.pays).index.get(query_norm[:2], []):
        if query_norm in nom_norm:
            resultats.append(nom_reel)
            if len(resultats) >= 10:
                break
    return {"resultats": resultats}
