# 🩺 MedScribe

Assistant de documentation médicale : le praticien enregistre (ou dicte) sa consultation, une IA rédige un **brouillon** de compte-rendu et d'ordonnance, le praticien **relit, corrige et valide**, puis exporte des PDF.

> ⚠️ **Projet de démonstration — pas un dispositif médical.** Ne saisissez jamais de vraies données de patients dans une instance non conforme (voir [Conformité](#conformité-et-limites)). L'IA produit un brouillon : le praticien reste responsable de tout contenu validé.

## Ce qui le distingue

- **Humain dans la boucle** : rien n'est exportable tant que le praticien n'a pas validé ; une consultation validée est verrouillée.
- **IA contrôlée, pas crue sur parole** : le modèle doit citer *mot pour mot* la phrase qui justifie le motif, le diagnostic et chaque médicament. Le code vérifie ces citations ; tout médicament ou diagnostic non retrouvé dans la transcription est signalé en marge du dossier.
- **Évalué** : un jeu de consultations synthétiques (avec des *pièges* : aucune prescription, traitement habituel du patient, symptôme nié) mesure les hallucinations à chaque changement de prompt ou de modèle.
- **Sécurité by design** : isolation par médecin, données de santé chiffrées au repos, journal d'audit sans contenu médical, limitation de débit, CSP stricte, droit à l'effacement et à la portabilité.

## Architecture

```mermaid
flowchart LR
    B[Navigateur<br/>HTML/JS sans dépendance] -->|JWT| A[FastAPI]
    A --> R[Routeurs<br/>auth · patients · consultations]
    R --> L[llm.py<br/>sortie structurée Pydantic<br/>+ vérification d'ancrage]
    L -->|audio / texte| G[(Gemini)]
    R --> D[(PostgreSQL / SQLite<br/>champs de santé chiffrés Fernet)]
    R --> P[pdf.py<br/>ReportLab]
    R --> U[audit_logs]
```

| Dossier | Rôle |
|---|---|
| `app/` | API FastAPI, modèles SQLAlchemy 2, sécurité, IA, PDF, interface (`app/static`) |
| `migrations/` | Migrations Alembic |
| `tests/` | 28 tests (API, isolation, chiffrement, ancrage IA, évaluation) |
| `evals/` | Jeu d'évaluation de l'IA et métriques |
| `docs/BUSINESS.md` | Positionnement, conformité, plan de lancement |

## Démarrage rapide

### Sans clé API (IA simulée, données fictives)

```bash
cp .env.example .env
# Génère les deux clés et colle-les dans .env :
python -c "import secrets; print(secrets.token_urlsafe(48))"                       # SECRET_KEY
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # ENCRYPTION_KEY
# Dans .env : LLM_BACKEND=stub  et  DEMO_MODE=true

pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```
Ouvre http://localhost:8000 — compte démo : `demo@medscribe.dev` / `demo-medscribe`.

### Avec Gemini

Dans `.env` : `LLM_BACKEND=gemini`, `GEMINI_API_KEY=...`, `GEMINI_MODEL=<ton modèle>`.

### Avec Docker (PostgreSQL)

```bash
cp .env.example .env   # remplir SECRET_KEY, ENCRYPTION_KEY, POSTGRES_PASSWORD, GEMINI_API_KEY
docker compose up --build
```
L'image est multi-étapes, tourne en utilisateur non-root, applique les migrations au démarrage et expose un healthcheck (`/api/health`).

## Tests, lint, évaluation

```bash
pip install -r requirements-dev.txt
ruff check .
pytest --cov=app

GEMINI_API_KEY=... python -m evals.run_eval --repeat 3   # qualité de l'IA
```

### Résultats d'évaluation de l'IA

> À compléter : lance la commande ci-dessus et colle le tableau produit. Refais-le à chaque changement de modèle ou de `PROMPT_VERSION`.

## API (extrait)

Documentation interactive : `/docs`.

| Méthode | Route | Rôle |
|---|---|---|
| POST | `/api/auth/register`, `/api/auth/login` | Compte praticien, jeton JWT |
| GET/POST | `/api/patients` | Liste (recherche `?q=`) / création |
| GET/DELETE | `/api/patients/{id}` | Fiche / effacement (RGPD art. 17) |
| GET | `/api/patients/{id}/export` | Portabilité (RGPD art. 20) |
| POST | `/api/patients/{id}/consultations/audio` \| `/text` | Génère un brouillon |
| PATCH | `/api/consultations/{id}` | Le praticien corrige |
| POST | `/api/consultations/{id}/validate` | Valide et verrouille |
| GET | `/api/consultations/{id}/pdf?kind=cr\|ordonnance` | PDF (validée uniquement) |
| GET | `/api/audit` | Mon journal d'audit |

## Conformité et limites

Ce que le projet **fait** : chiffrement applicatif des données de santé, isolation par praticien, audit, effacement/portabilité, consentement affiché avant enregistrement, audio jamais conservé sur le serveur (supprimé aussi chez le fournisseur d'IA après traitement), pas de contenu médical dans les logs.

Ce qu'il **ne fait pas** (à traiter avant tout usage réel) :

- **Hébergement HDS** et contrat de sous-traitance avec le fournisseur d'IA (rétention nulle, région UE). Le palier gratuit de certaines API peut réutiliser les données : ne pas l'utiliser avec des données réelles.
- **Nom et prénom du patient sont en clair** en base (pour la recherche) ; chiffrement du disque/base et *blind index* nécessaires en production.
- **Clés** : pas de rotation automatique (voir `app/crypto.py`), pas de gestionnaire de secrets.
- **Limiteur de débit en mémoire** : à remplacer par Redis en multi-instances.
- **Pas de double authentification**, pas de réinitialisation de mot de passe, pas de verrouillage de compte.
- **Statut réglementaire** : un « diagnostic présumé » et une ordonnance générés par IA peuvent relever de la réglementation des dispositifs médicaux. À faire valider par un juriste/consultant réglementaire.
- **Format audio** : le navigateur enregistre en WebM (ou MP4 sur Safari), que Gemini n'accepte pas. L'API convertit donc l'audio en MP3 avec **ffmpeg** (inclus dans l'image Docker). En local sans Docker, installe ffmpeg (`winget install ffmpeg` / `brew install ffmpeg` / `apt install ffmpeg`), sinon l'audio est envoyé tel quel et peut être refusé.
- **Surcharge de l'IA (erreur 503)** : l'API réessaie 3 fois avec attente, puis bascule sur `GEMINI_FALLBACK_MODEL` s'il est défini. Sinon le message « service surchargé » s'affiche et le praticien peut relancer sans réenregistrer.
- Le PDF n'est **pas une ordonnance légale** (pas de signature électronique, pas de logiciel d'aide à la prescription certifié).

## Pistes d'évolution

Vérification des médicaments avec la base publique BDPM · diarisation (médecin/patient) · transcription auto-hébergée (Whisper) pour ne rien envoyer à l'extérieur · double authentification · Redis · intégration aux logiciels métiers · application mobile.
