import os

import chromadb
from chromadb.utils import embedding_functions

# Dossier où seront stockés les vecteurs localement
CHROMA_PATH = os.getenv("CHROMA_PATH", "/tmp/chroma_db")

# Initialisation du client de base de données
client = chromadb.PersistentClient(path=CHROMA_PATH)

# Modèle d'intelligence artificielle léger pour transformer le texte en vecteurs mathématiques
sentence_transformer_ef = embedding_functions.SentenceTransformerEmbeddingFunction(
    model_name="paraphrase-multilingual-MiniLM-L12-v2" 
)

# Création de l'espace de stockage dédié aux consultations
collection = client.get_or_create_collection(
    name="consultations_medicales", 
    embedding_function=sentence_transformer_ef
)

def sauvegarder_souvenir(patient_id: int, consultation_id: int, compte_rendu_texte: str):
    """Stocke le compte-rendu d'un patient dans la base vectorielle."""
    if not compte_rendu_texte or len(compte_rendu_texte.strip()) < 10:
        return
        
    collection.add(
        documents=[compte_rendu_texte],
        metadatas=[{"patient_id": patient_id, "consultation_id": consultation_id}],
        ids=[f"consult_{consultation_id}"]
    )

def chercher_historique(patient_id: int, question: str, limit: int = 3) -> str:
    """Recherche des informations spécifiques dans le passé de ce patient unique."""
    results = collection.query(
        query_texts=[question],
        n_results=limit,
        where={"patient_id": patient_id}
    )
    
    documents = results.get("documents", [[]])[0]
    if not documents:
        return "Aucun historique pertinent trouvé pour ce patient."
        
    return "\n---\n".join(documents)