# Architecture de MedScribe

Ce document explique **comment le code est construit et pourquoi**. Ce que fait chaque écran est dans
`docs/CARTE_PROJET.md` ; l'installation et les résultats des évaluations sont dans le `README.md`.

En une phrase : une API **FastAPI** monolithique et modulaire, une base relationnelle où toute donnée de santé est
**chiffrée colonne par colonne**, un **worker Celery** pour le son (Whisper tourne sur nos machines : l'audio ne sort
jamais), **Claude** pour rédiger et pour Jarvis, toujours **contrôlé par du code**, et une interface web **sans
dépendance ni étape de construction**.

## 1. Vue d'ensemble

```mermaid
flowchart LR
    subgraph Navigateur
      UI[index.html + static/js/*.js<br/>15 scripts par écran, CSP stricte]
      PUB[Pages publiques<br/>rdv.html · document.html]
    end
    UI -->|JWT court + renouvellement| API
    PUB -->|jeton au hasard, haché en base| API
    subgraph Serveur
      API[FastAPI · app/main.py<br/>en-têtes, journaux, 17 routeurs]
      MET[Règles métier<br/>app/*.py]
      IA[app/llm/<br/>compte-rendu · Jarvis · lecture des documents]
      W[Worker Celery · app/worker.py<br/>Whisper local, tâches planifiées]
    end
    API --> MET --> DB[(PostgreSQL / SQLite<br/>colonnes Fernet)]
    API --> IA
    API -->|paquets audio chiffrés| R[(Redis)] --> W
    W --> IA
    IA -->|texte seulement| C[(API Claude)]
    MET -->|SMS · e-mail| EXT[(Fournisseurs<br/>en simulation tant que non branchés)]
```

| Couche | Où | Règle |
|---|---|---|
| Interface | `app/static/` | Aucun framework, aucun `innerHTML` (aide `h()`), textes dans `static/langues/*.json` (6 langues). |
| Routes HTTP | `app/routers/*.py` | Minces : vérifier l'accès, appeler la règle métier, journaliser, `commit`. |
| Règles métier | `app/*.py` | Une règle = un module (`prise_rdv`, `liens`, `courriels`, `consentement`…), testable sans HTTP. |
| IA | `app/llm/` | Tout appel à Claude passe par `llm.client._ask_claude` ; toute réponse est revérifiée par du code. |
| Données | `app/models.py`, `migrations/` | SQLAlchemy 2, migrations Alembic écrites à la main et testées dans les deux sens. |
| Arrière-plan | `app/worker.py` | Son, rappels, sauvegarde, scellement du journal, détection d'incidents, purges. |

## 2. Les modules

**Socle** : `config.py` (tous les réglages, validés au démarrage : une clé invalide arrête le serveur), `database.py`
(moteur, session, et les deux seules fonctions qui savent que SQLite oublie le fuseau : `en_utc`, `pour_requete`),
`models.py`, `schemas.py` (entrées et sorties de l'API, validées par Pydantic), `i18n.py` + `langues.py`.

**Sécurité** : `security.py` (mots de passe scrypt, JWT, limiteur de débit, empreinte des jetons), `totp.py` (double
authentification), `crypto.py` (colonnes chiffrées, fichiers chiffrés, rotation des clés avec `rotation_cles.py`),
`audit.py` (journal des accès, scellé par une chaîne HMAC), `alertes.py` (incidents), `journaux.py` (aucune donnée dans
les journaux du serveur), `sauvegarde.py`, `retention.py`.

**Consultation** : `flux.py` (écoute en direct : paquets, verrou, coupe aux silences), `llm/transcription.py`
(Whisper), `notes.py` (notes pendant la consultation), `llm/compte_rendu.py` (rédaction contrôlée), `brouillon.py`
(un seul remplissage pour toutes les voies), `doublons.py` (même molécule deux fois), `consentement.py`, `pdf.py`.

**Cabinet** : `routers/patients.py` (dont `creer_patient`, seul endroit où naît un dossier), `routers/agenda.py`,
`routers/taches.py`, `documents.py`, `fichiers.py`, `cabinet_export.py`, `import_patients.py`, `import_cabinet.py`,
`zikaron.py` (agent des archives).

**Patients et extérieur** : `sms.py`, `rappels.py`, `resultats.py`, `courriels.py` (boîte du médecin : seul point
d'entrée et seul point d'envoi), `courriels_patients.py`, `ses.py` (Amazon SES signé à la main), `liens.py` (PDF par
lien sécurisé), `prise_rdv.py` (page publique de rendez-vous).

**IA (`app/llm/`)** : `client` → `contexte` → `transcription`, `compte_rendu`, `lecture_documents`, `pharmaco`, et
Jarvis en quatre fichiers : `jarvis_outils` (description des outils, arguments revérifiés), `jarvis_dossiers` et
`jarvis_agenda` (ce que fait chaque outil), `jarvis` (règles et boucle de conversation). `from app import llm` donne
accès à tout ; une fonction qu'un test remplace se remplace **dans son module** (`llm.client._ask_claude`).

## 3. Une consultation, de bout en bout

```mermaid
sequenceDiagram
    participant M as Médecin (navigateur)
    participant A as API
    participant R as Redis
    participant W as Worker
    participant C as Claude
    M->>A: consentement du patient (nom écrit, journalisé)
    M->>A: /direct/paquets (toutes les 30 s, son chiffré sur le disque)
    A->>R: tâche transcrire_flux
    R->>W: un seul tour à la fois (verrou local + Redis)
    W->>W: Whisper local, coupe aux silences, langue de chaque passage
    W->>C: notes en direct (texte seulement, toutes les ~2 min 30)
    M->>A: /direct/fin
    W->>C: compte-rendu + ordonnance (sortie structurée)
    W->>W: contrôle : citations mot pour mot, chiffres, registre des médicaments
    W->>A: brouillon + alertes (statut draft)
    M->>A: relit, corrige, /validate → verrouillé
    M->>A: /pdf, ou lien sécurisé au patient
```

Trois voies mènent au même brouillon : **texte dicté** (`/consultations/text`, synchrone), **fichier audio**
(`process_audio_task`) et **écoute en direct** (`transcrire_flux`). Toutes finissent dans `brouillon.remplir_brouillon` :
une seule façon de produire un brouillon et ses alertes. Une consultation validée ne se réécrit plus : on ajoute des
**compléments datés**, ou une **correction** qui range d'abord l'ancienne version (rien n'est jamais effacé du dossier).

## 4. Sécurité, en couches

1. **Isolation** : tout accès passe par `get_patient_or_404` / `_get_consultation`, qui filtrent sur le médecin
   connecté et rendent la même 404 qu'un identifiant inexistant (on ne peut pas deviner qu'un dossier existe).
2. **Chiffrement au repos** : `EncryptedText` / `EncryptedJSON` / `EncryptedBytes` sur toutes les données de santé ;
   l'audio en attente est chiffré sur le disque et déchiffré en mémoire seulement ; sauvegardes chiffrées et relues.
3. **Session** : JWT court renouvelé par l'activité, 12 h au plus depuis la connexion, révocable (`ver`), double
   authentification obligatoire pour les vrais comptes.
4. **Jetons des liens publics** : tirés au hasard (256 bits), seule leur empreinte est en base, masqués dans les
   journaux ; ת״ז et 5 essais pour ouvrir un document.
5. **Traçabilité** : chaque action métier écrit une ligne d'audit (jamais de contenu médical) ; le journal est scellé
   chaque heure ; une altération ou un accès en masse déclenche une alerte.
6. **Navigateur** : CSP stricte sans script en ligne, aucun `innerHTML`, COOP / CORP, HSTS derrière le proxy.
7. **IA** : Jarvis ne voit que les dossiers du médecin ; après avoir lu un e-mail, il ne peut plus agir pendant le même
   tour (un e-mail ne fait jamais agir Jarvis) ; une suppression attend toujours le clic du médecin.

## 5. L'IA ne fait pas foi

Claude rédige, le code vérifie : citations mot pour mot (`check_grounding`), chiffres non dits, médicaments absents de
la transcription ou du registre israélien, même molécule deux fois, audit pharmacologique contre le dossier. Ce qui ne
se vérifie pas devient une **alerte** en marge du brouillon, jamais une correction silencieuse. Les règles de Jarvis et
ses outils sont **fixes** (aucune donnée variable) pour que le cache de prompt tienne (`tests/test_cache_jarvis.py`) :
un message coûte ~4 fois moins cher. Tout modèle est un réglage (`ANTHROPIC_MODEL`, `NOTES_MODEL`…), jamais écrit en dur.

## 6. Décisions et leurs raisons

| Décision | Pourquoi |
|---|---|
| Monolithe modulaire, pas de microservices | Une équipe, un produit : un seul déploiement, une seule base, des frontières nettes par module. |
| Whisper sur nos machines | L'audio d'une consultation ne quitte jamais l'infrastructure ; seul le texte part vers Claude. |
| Pas de base vectorielle pour la mémoire de Jarvis | L'historique est relu dans la base (déjà chiffrée, isolée, effacée en cascade) : rien à synchroniser. |
| Interface sans framework ni construction | Rien à mettre à jour, aucune dépendance tierce dans le navigateur, CSP stricte possible. Scripts classiques (pas de modules ES) : l'état partagé reste tel qu'il a été testé. |
| Dates en UTC, fuseau envoyé par le navigateur | « Aujourd'hui » se calcule dans le fuseau du médecin (Israël par défaut) ; une seule horloge (`agenda.maintenant`), fixée dans les tests. |
| Registre israélien comme seule base de médicaments | Liste officielle, mise à jour chaque semaine par le worker, contrôlée avant d'être écrite. |
| Fournisseurs (SMS, e-mail) en simulation par défaut | Tout le parcours est testable sans compte payant ; un réglage branche le vrai fournisseur. |

## 7. Tests et outillage

- **~2 900 tests** (`pytest`, ~6 min), sans aucun service extérieur : faux serveur Claude (fixture `claude`), Redis
  injoignable, Whisper simulé. Tables créées une fois puis vidées entre deux tests.
- **Interface** : `tests/test_frontend.py` lit les scripts dans l'ordre de `index.html` ; `python -m tools.apercu_ui`
  pilote un vrai navigateur sur une démo jetable (4 largeurs, clair et sombre, 6 langues) et refuse texte cassé,
  débordement et erreur JavaScript.
- **Garde-fous d'architecture** : `test_regles_communes.py` (une règle n'est pas réécrite ailleurs),
  `test_cache_jarvis.py`, `test_isolation.py`, `test_cles_chiffrement.py` (toute colonne chiffrée est connue de la
  rotation), `test_scripts_des_outils.py`.
- **Évaluations** (`evals/`, vraie API, payantes) : comptes-rendus, Jarvis, documents, archives, écoute en direct.
- `ruff` (règles dans `pyproject.toml`), `pip-audit` pour les failles connues des bibliothèques.

## 8. Ajouter une fonctionnalité

1. La règle métier dans un module `app/<sujet>.py` (pas dans la route), avec ses tests écrits d'abord.
2. La route dans `app/routers/` : accès par `get_patient_or_404`, ligne d'audit, `commit`.
3. Une nouvelle colonne : migration Alembic à la main, testée en montée et en descente ; donnée de santé = colonne
   chiffrée (la rotation des clés la prendra d'office).
4. L'écran dans le script de l'écran concerné (`static/js/`), textes dans les 6 fichiers de langue.
5. Un outil de Jarvis : description dans `jarvis_outils` (ordre fixe), action dans `jarvis_dossiers` ou
   `jarvis_agenda`, ajout à `OUTILS_LECTURE` s'il ne modifie rien.
