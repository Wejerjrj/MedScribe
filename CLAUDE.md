# MedScribe — notes pour Claude

Assistant de documentation médicale : le praticien dicte/enregistre la consultation → transcription (Whisper local)
→ Claude rédige un **brouillon** de compte-rendu + ordonnance → le praticien corrige et **valide** (verrouillage) → PDF.
Plus un copilote conversationnel « Jarvis » qui agit sur la base via tool use.

Langue du projet : **français** (code, commentaires, messages d'erreur, commits). Le plan de travail est dans `ROADMAP.md`.

## Stack
- FastAPI + SQLAlchemy 2 + Alembic ; SQLite en local, PostgreSQL en Docker.
- `app/llm.py` : transcription faster-whisper, extraction via API Anthropic, Jarvis (`executer_commande_copilot`),
  audit pharmacologique. `LLM_BACKEND=stub` = IA simulée (démo/tests sans clé). Tout appel à Claude passe par
  `_ask_claude()` (modèle `ANTHROPIC_MODEL`, défaut `claude-opus-5-5`, repli `fallbacks="default"`, erreurs → `LLMError`)
  et le texte se lit avec `_text()` (jamais `content[0]` : les réponses commencent par des blocs de réflexion).
  SDK `anthropic` 1.x : pas de `temperature`/`top_p`/`top_k`.
- `app/worker.py` : Celery + Redis traite l'audio en arrière-plan (statut `processing` → `draft` | `error`).
- `app/security.py` : scrypt, JWT HS256, limiteur de débit Redis (fail-open).
- `app/crypto.py` : colonnes `EncryptedText` / `EncryptedJSON` (Fernet) pour toutes les données de santé.
- Mémoire patient de Jarvis : **pas de base vectorielle** (décision du 13/10/2026). L'historique est relu dans PostgreSQL
  (consultations validées, déjà chiffrées, isolées, effacées en cascade) et donné à Claude. Ne pas réintroduire ChromaDB/torch.
- `app/routers/medicaments.py` : base `app/data/medicaments.txt` (~15 000 noms FR + israéliens), autocomplétion
  et `est_medicament_valide`.
- Front : `app/static/app.js`, JS sans dépendance, **jamais d'innerHTML** (helper `h()`), CSP stricte.

## Invariants à respecter
- Isolation par médecin : tout accès passe par `get_patient_or_404` / `_get_consultation` (même 404 qu'un id inexistant).
- Aucune donnée médicale en clair en base, dans les logs ou dans `audit_logs`.
- Une consultation `validated` n'est plus modifiable ; PDF seulement si validée.
- Chaque action métier écrit une ligne d'audit (`app.audit.log`, commit par l'appelant).
- `prompt_version` ≤ 10 caractères, `model` ≤ 60 (contrainte PostgreSQL).
- L'IA ne doit rien inventer : citations mot pour mot vérifiées par `check_grounding`.

## Commandes
```bash
pip install -r requirements-dev.txt
ruff check .
pytest --cov=app
alembic upgrade head && uvicorn app.main:app --reload
docker compose up --build          # api + worker + postgres + redis
python -m evals.run_eval --repeat 3
```
Sous Windows, préfixer les scripts Python qui affichent des accents par `PYTHONIOENCODING=utf-8`.
