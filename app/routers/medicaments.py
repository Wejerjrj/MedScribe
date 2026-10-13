import logging
import unicodedata
import os
from collections import defaultdict
from fastapi import APIRouter, Query

log = logging.getLogger("medscribe.medicaments")
router = APIRouter(prefix="/api/medicaments", tags=["medicaments"])

def _norm(s: str) -> str:
    """Normalise le texte pour la recherche (minuscules, sans accents)."""
    s = unicodedata.normalize("NFKD", s.casefold())
    return "".join(c for c in s if not unicodedata.combining(c))

# --- Architecture SaaS : Indexation par "tiroirs" (Buckets) ---
DB_INDEX = defaultdict(list)
DB_EXACTE = set()

FILE_PATH = "app/data/medicaments.txt"
if os.path.exists(FILE_PATH):
    with open(FILE_PATH, "r", encoding="utf-8") as f:
        for line in f:
            nom = line.strip()
            if nom:
                nom_norm = _norm(nom)
                DB_EXACTE.add(nom_norm)
                # On range le médicament dans le tiroir de ses 2 premières lettres
                if len(nom_norm) >= 2:
                    prefixe = nom_norm[:2]
                    DB_INDEX[prefixe].append((nom_norm, nom))
else:
    log.warning("Fichier medicaments.txt introuvable dans app/data/")

def est_medicament_valide(nom: str) -> bool:
    """Fonction utilisée par l'IA pour vérifier si le médicament existe."""
    return _norm(nom) in DB_EXACTE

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