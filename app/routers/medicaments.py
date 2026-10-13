import logging
import os
import re
import unicodedata
from collections import defaultdict

from fastapi import APIRouter, Depends, Query

from app.security import current_doctor

log = logging.getLogger("medscribe.medicaments")
# Réservé aux médecins connectés, comme le reste de l'API (évite l'usage de la route comme service public gratuit).
router = APIRouter(prefix="/api/medicaments", tags=["medicaments"], dependencies=[Depends(current_doctor)])

def _norm(s: str) -> str:
    """Normalise le texte pour la recherche (minuscules, sans accents)."""
    s = unicodedata.normalize("NFKD", s.casefold())
    return "".join(c for c in s if not unicodedata.combining(c))

def _mots_du_nom(texte: str) -> list[str]:
    """Mots du nom, avant le dosage : « PARACETAMOL ACCORD 500 mg » -> ["paracetamol", "accord"]."""
    mots = []
    for mot in re.sub(r"[\W_]+", " ", _norm(texte)).split():
        if mot[0].isdigit():  # début du dosage (500 mg, 1 g, 10 mg/mL...)
            break
        mots.append(mot)
    return mots


# Premiers mots trop génériques pour identifier un médicament à eux seuls (« acide folique » oui, « acide » seul non) :
# substances chimiques courantes et formes galéniques (« crème », « collyre »...).
MOTS_GENERIQUES = {
    "acide", "bicarbonate", "calcium", "carbonate", "chlorure", "citrate", "complexe", "eau", "extrait", "fer",
    "gluconate", "glucose", "huile", "hydroxyde", "lactate", "magnesium", "oxyde", "phosphate", "potassium", "sel",
    "sels", "serum", "sodium", "solution", "sulfate", "vitamine", "zinc",
    "ampoule", "bain", "baume", "capsule", "collyre", "comprime", "comprimes", "creme", "emulsion", "gel", "gelule",
    "gelules", "granules", "lotion", "pastille", "pastilles", "pate", "pommade", "poudre", "savon", "sirop", "spray",
    "suppositoire", "the", "tisane",
}

# --- Architecture SaaS : Indexation par "tiroirs" (Buckets) ---
DB_INDEX = defaultdict(list)
# Tous les débuts de noms de la base : « paracetamol », « paracetamol accord », « acide folique », ...
DB_DEBUTS_DE_NOMS = set()

# Chemin absolu : la base doit se charger quel que soit le dossier depuis lequel on lance l'application
# (sinon elle serait vide et TOUS les médicaments seraient signalés comme inventés).
FILE_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "medicaments.txt")
if os.path.exists(FILE_PATH):
    with open(FILE_PATH, encoding="utf-8") as f:
        for line in f:
            nom = line.strip()
            if nom and not nom.startswith("#"):  # en-tête (source, date) : sinon « source » deviendrait un médicament
                nom_norm = _norm(nom)
                mots = _mots_du_nom(nom)
                for i in range(1, len(mots) + 1):
                    DB_DEBUTS_DE_NOMS.add(" ".join(mots[:i]))
                    # « vitamine d3 » doit aussi reconnaître « vitamine d » (idem b12 -> b) : forme courante à l'oral.
                    if (court := mots[i - 1].rstrip("0123456789")) != mots[i - 1] and court:
                        DB_DEBUTS_DE_NOMS.add(" ".join([*mots[:i - 1], court]))
                # On range le médicament dans le tiroir de ses 2 premières lettres
                if len(nom_norm) >= 2:
                    prefixe = nom_norm[:2]
                    DB_INDEX[prefixe].append((nom_norm, nom))
else:
    log.error("Base de médicaments introuvable : %s", FILE_PATH)


def est_medicament_valide(nom: str) -> bool:
    """Le médicament existe-t-il dans la base officielle ? Utilisé pour signaler les médicaments inventés par l'IA.

    La base contient des libellés complets (« DOLIPRANE 1000 mg », « PARACETAMOL ACCORD 500 mg ») alors que le médecin
    dit « Doliprane » ou « paracétamol 1 g » : on compare donc le nom (sans dosage) au début des noms de la base.
    On retient le plus long début reconnu ; un premier mot générique (« acide ») ou trop court doit être suivi d'un
    second mot reconnu. Les mots en plus (« Ventoline spray ») sont tolérés.
    """
    mots = _mots_du_nom(nom)
    reconnus = 0
    for i in range(1, len(mots) + 1):
        if " ".join(mots[:i]) in DB_DEBUTS_DE_NOMS:
            reconnus = i
        else:
            break
    if reconnus == 0:
        return False
    if mots[0] in MOTS_GENERIQUES or len(mots[0]) < 3:
        return reconnus >= 2
    return True

@router.get("/search")
def search_medicaments(q: str = Query(..., min_length=2)):
    """Retourne les correspondances pour l'autocomplétion du médecin de façon ultra-optimisée."""
    query_norm = _norm(q)
    prefixe = query_norm[:2]
    
    resultats = []
    
    # On fouille UNIQUEMENT dans le tiroir correspondant aux 2 premières lettres
    for nom_norm, nom_reel in DB_INDEX.get(prefixe, []):
        if query_norm in nom_norm:
            resultats.append(nom_reel)
            if len(resultats) >= 10:
                break
                
    return {"resultats": resultats}