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
- Dossier patient **permanent** (allergies, antécédents, traitements de fond, mesures, NIR) ≠ consultation (le jour
  même). L'IA lit le dossier via `llm.dossier_medical(patient)` (audit pharmaco, Jarvis) ; ne pas remettre de champ
  « antécédents » dans le compte-rendu (`historique_medical` ne subsiste que pour les anciens comptes-rendus).
- Mémoire patient de Jarvis : **pas de base vectorielle** (décision du 13/10/2026). L'historique est relu dans PostgreSQL
  (consultations validées, déjà chiffrées, isolées, effacées en cascade) et donné à Claude. Ne pas réintroduire ChromaDB/torch.
- `app/routers/medicaments.py` : base `app/data/medicaments.txt` (~14 000 médicaments à AMM active, générée depuis la
  BDPM officielle par `python -m app.data.maj_bdpm` ; ne pas l'éditer à la main), autocomplétion et `est_medicament_valide`.
- Cache de prompt de Jarvis (`llm.JARVIS_REGLES`, `JARVIS_TOOLS`) : **aucun contenu variable** (patient, médecin, date)
  dans les règles ni dans les outils, ordre des outils fixe ; ce qui change va dans le dernier bloc système. Sinon le
  cache casse et le coût par message est multiplié par ~4 (`tests/test_cache_jarvis.py` le vérifie).
- Front : `app/static/app.js`, JS sans dépendance, **jamais d'innerHTML** (helper `h()`), CSP stricte.
- Agenda (`app/routers/agenda.py`) : rendez-vous stockés en **UTC** ; le navigateur envoie son fuseau (`?fuseau=`,
  le PC de dev est à l'heure d'Israël !) et des heures exactes (`toISOString`) ; « aujourd'hui » se calcule dans ce
  fuseau (Paris par défaut). Ne jamais comparer des heures sans fuseau. « Maintenant » passe toujours par
  `agenda.maintenant(fuseau)` (agenda, tâches `app/routers/taches.py`, date du jour de Jarvis) : une seule horloge,
  fixée dans les tests.
- Outils de Jarvis : le mode `strict` est réservé à `llm.OUTILS_STRICTS` (écriture de contenu médical). L'API
  limite les outils stricts (20 au plus ET une grammaire compilée de taille bornée : erreurs 400 le 14/10) et le faux
  serveur des tests ne le voit pas : tout ajout à `OUTILS_STRICTS` se vérifie par UNE requête réelle (refusée = non
  facturée). Les arguments de tous les outils sont revérifiés par `llm._arguments_invalides`.
- Réponses de Jarvis : jamais d'identifiant interne (« ID 3 », « n°12 ») écrit au médecin (règle 12) ; l'éval le
  refuse dans tous les scénarios (`IDENTIFIANT_INTERNE`). Une action de Jarvis qui porte `patient_id` dans son payload
  emmène le médecin sur ce dossier : ne pas en mettre pour une action qui ne doit pas naviguer (tâche, recherche).

## Invariants à respecter
- Isolation par médecin : tout accès passe par `get_patient_or_404` / `_get_consultation` (même 404 qu'un id inexistant).
- Aucune donnée médicale en clair en base, dans les logs ou dans `audit_logs`.
- Une consultation `validated` n'est plus modifiable ; PDF seulement si validée. Seule exception : des **compléments
  datés** s'y ajoutent (`POST /consultations/{id}/complements`), jamais modifiés ni supprimés (dossier médical).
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
python -m evals.run_eval --repeat 3                     # comptes-rendus (vraie API, payant)
python -m evals.jarvis_eval --repeat 3 --only <ids...>    # Jarvis (vraie API, payant)
```
Sous Windows, préfixer les scripts Python qui affichent des accents par `PYTHONIOENCODING=utf-8`.

## Méthode de travail (demandée par le propriétaire)
- **Commencer chaque session par `ROADMAP.md`** : état, actions en attente côté propriétaire, prochaine étape.
- **Une étape de la ROADMAP à la fois** : coder → tester → cocher l'étape dans ROADMAP.md avec une note (ce qui a
  été fait, chiffres, limites) → **un commit** en français expliquant le pourquoi → résumé au propriétaire →
  proposer l'étape suivante et attendre son accord.
- Prouver un bug par un test qui échoue avant de le corriger ; un bug connu non corrigé = `xfail(strict=True)`.
- **Les évaluations appellent la vraie API et coûtent de l'argent : toujours annoncer le coût et demander l'accord**
  avant de les lancer (`--only` pour ne rejouer que quelques cas). Les tests, eux, n'appellent jamais la vraie API
  (faux serveur Claude : fixture `claude` de `tests/conftest.py`).
- Toute modification du prompt d'extraction → incrémenter `PROMPT_VERSION` puis re-mesurer.
- Nouvelle colonne → migration Alembic écrite à la main, testée en montée/descente + `alembic check` sur une base
  jetable, puis appliquée à la base locale (`alembic upgrade head`).
- Front : `tests/test_frontend.py` vérifie la syntaxe d'`app.js` ; **après toute modification de l'interface, lancer
  `python -m tools.apercu_ui`** (démo jetable, IA simulée, gratuit) puis **regarder les captures** (`apercu_ui/`,
  4 largeurs) : l'outil signale texte cassé, débordement horizontal et erreurs JS, mais pas un écran laid ou confus.
  Le micro, le vrai téléphone (2FA) et l'envoi d'e-mails restent à valider par le propriétaire.

## Pièges connus de cet environnement (Windows + OneDrive)
- Pour modifier du code contenant `\n` ou des antislashs, utiliser l'outil d'édition, **pas** un script Python dans
  un heredoc bash (les `\n` y deviennent de vrais retours à la ligne et cassent les chaînes).
- OneDrive peut verrouiller un fichier pendant un test (`OSError: [Errno 22]`) : relancer.
- Le port 6379 peut être tenu par Docker Desktop sans répondre : les tests ne dépendent d'aucun Redis réel.
- Avant d'arrêter un processus par son port, vérifier son nom (un `Stop-Process` a déjà tué Docker Desktop).
