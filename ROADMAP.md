# MedScribe — plan de travail

On coche au fur et à mesure. Une étape = un commit propre. **Ce fichier est la source de vérité de l'avancement** :
une nouvelle session commence par le lire (avec `CLAUDE.md` pour la méthode de travail).

## Où on en est (mis à jour le 14/10/2026, en fin de journée)

Phases 0 à 4 terminées, phase 5 faite (5.2 : gain à mesurer quand Docker remarchera), phase 6 bien avancée, phases 7 et 8 faites, phase 9 faite (agenda), phase 10 faite (Jarvis : lots 1 et 2, agenda), phase 11 terminée, phase 12 commencée. **1316 tests** (sans aucun service externe, ~3 à 9 min),
couverture ~95 %, `ruff` vert. Comptes-rendus : **100 %** sur l'éval (prompt v3.5, 24 exécutions, 0 alerte, ~0,018 $/consultation). Jarvis :
**60/60** sur l'éval complète du 15/10 au soir (prompt v3.13, fin de la phase 11 ; 48/49 le matin en v3.9), ~0,015 $ par message grâce au cache de prompt (10.4 bis). Sécurité des comptes complète côté code (verrouillage, 2FA, inactivité,
révocation, mot de passe oublié).

**Prochaine étape** : **12.8** (pays du médecin : Israël ou France, choisi à l'inscription) ; 12.2 à 12.7 faites (PDF de vente : `docs/presentation/MedScribe_presentation_fr.pdf`) ; la phase 12 compte 14 étapes (12.2 à 12.15) tirées des 11 remarques du propriétaire après son test ; **6.2** (démo en ligne, vidéo, README final) gardée pour la fin. **Phase 11 terminée** : toutes les demandes D1 à D8 du propriétaire sont faites ; 11.13 faite (message au patient après des résultats, D4 ; éval 66/66) ; 11.12 faite (rappel SMS automatique la veille des rendez-vous, D5) ; 11.11 faite (socle d'envoi de SMS aux patients, en mode simulation : aucun fournisseur choisi) ; 11.10 faite (D3 : documents reçus lus par l'IA, relus et validés, puis utilisés par Jarvis ; évals 16/16 et 28/28) ; 11.1 à 11.9 faites (application entière en 6 langues ; consultation dans n'importe quelle langue, compte-rendu dans celle du médecin). Les nouvelles demandes du propriétaire
(14/10) sont analysées et découpées en 13 étapes dans la **phase 11** ; ses 4 choix sont faits (6 langues, SMS,
envoi des résultats au clic du médecin, rappel 24 h automatique). Restent ouverts : 6.2 (démo en ligne, vidéo, README final) et ✋ son test dans le navigateur.

## ✋ À faire par le propriétaire du projet (pas par Claude)
- [ ] **`.env`** : `ACCESS_TOKEN_MINUTES=20` (il y reste 60) et ajouter `REDIS_PASSWORD=...` (requis par docker-compose).
- [ ] **GitHub** (0.2) : créer un dépôt **privé** vide, puis donner son adresse à Claude pour le relier et pousser.
- [ ] **Docker Desktop** : le relancer (il ne démarrait plus ; son processus a été arrêté par erreur le 13/10).
  Puis tester `docker compose up --build` (jamais testé en réel : 2.3, 5.4).
- [ ] **Service d'e-mails** : en choisir un (Brevo, Mailjet, SES...) et remplir les lignes `SMTP_*` du `.env` (6.3e).
- [ ] **Phase 11** : choisir le fournisseur SMS (Brevo recommandé : le même compte que les e-mails ; sinon
  Twilio) puis ouvrir un compte : d'ici là, tout fonctionne en simulation (rien n'est envoyé) ; faire relire par
  un avocat le texte de consentement (11.4) et par des locuteurs natifs les traductions (11.8).
- [ ] **Tester dans le navigateur** (`uvicorn app.main:app --reload` puis http://localhost:8000) — jamais vérifié à l'œil :
  confirmation de suppression par Jarvis (3.2), documents rédigés affichés (3.5), surlignage jaune des actions de
  Jarvis, mise en forme gras/listes du chat (5.7), page « Mon compte » (préférences, mot de passe, 2FA avec un vrai
  téléphone : 6.3b, 6.4, 6.3f), déconnexion après 15 min d'inactivité (6.3c), « Mot de passe oublié » (6.3e),
  compléments sur une consultation validée (7.1), profil à l'inscription et dans « Mon compte » (7.4), document
  de Jarvis modifiable et téléchargé en PDF (7.3), consentement par saisie du nom du patient (7.8), bouton ⚙️
  du chat de Jarvis (7.6), formulaire et fiche du dossier patient (7.2).
- [ ] **Hors code** (6.3d) : hébergeur HDS, contrats, AIPD, avis réglementaire, juriste (6.5), assurance.

---

## Phase 0 — Filet de sécurité
- [x] **0.1** `git init`, vérifier que `.env`, `.venv`, `*.db` sont ignorés, premier commit. (Aujourd'hui rien n'est versionné : une fausse manip = travail perdu.)
- [ ] **0.2** Dépôt GitHub **privé** + push (sauvegarde, et la CI existe déjà).
- [x] **0.3** Installer `requirements-dev.txt`, lancer `pytest` et `ruff` → photographier ce qui casse.
  Résultat (13/10) : `anthropic` n'était même pas installé dans le venv. Tel quel, **0 test ne démarre**
  (`LLM_BACKEND=gemini`). En corrigeant cette seule ligne : 38 tests → **9 OK, 6 échecs, 22 plantages, 1 ignoré**.
  - 22 plantages : `httpx 0.28` est incompatible avec `fastapi 0.110` (le `TestClient` ne se crée plus) + tests Gemini obsolètes.
  - 6 échecs : fausses alertes médicaments (2.1), signature de `_parse` changée, test de diagnostic sans citation (règle supprimée du code).
  - Les tests d'évaluation passent.
  - `ruff` : 44 erreurs (19 corrigeables automatiquement).
  - Importer l'API télécharge un modèle d'embeddings depuis Hugging Face (voir 4.3).

## Phase 1 — Terminer la migration vers Claude
- [x] **1.0** Remettre les dépendances d'aplomb : versions cohérentes entre elles (FastAPI récent compatible httpx 0.28), versions figées pour `chromadb` / `sentence-transformers`, puis `ruff --fix`.
  Fait : FastAPI 0.143, cryptography 50, python-multipart 0.0.32, etc. (failles de sécurité des anciennes versions corrigées), `pip check` OK.
  Les 22 plantages ont disparu : 21 ✓ / 8 ✗ / 7 plantages (tous dans des tests obsolètes ou des bugs connus). 24 erreurs `ruff` restantes,
  surtout des lignes trop longues dans `llm.py` qui sera réécrit en 1.1–1.2. Gardés volontairement : `anthropic` (→ 1.1), `faster-whisper` 1.0.3 (à monter quand on pourra tester avec un vrai audio).
- [x] **1.1** Mettre à jour le SDK `anthropic` (0.25.8 est très ancien) et remplacer `claude-3-5-sonnet-20241022` (modèle retiré) par un modèle actuel, **configurable** via `ANTHROPIC_MODEL`.
  Fait : SDK 1.13.0, modèle par défaut `claude-opus-5-5` (changeable dans `.env`), un seul client, repli automatique
  (`fallbacks: "default"`) si un filtre de sécurité refuse par erreur, erreurs API traduites (429/5xx → 503 « surchargé »),
  lecture des réponses par type de bloc (réflexion d'abord), `temperature` retiré (refusé par le SDK 1.x).
  Corrigé en route : 2e appel de Jarvis sans `tools` (aurait renvoyé une 400), audit pharmaco qui ignorait une alerte
  contenant « ras » dans un mot (« bras », « trastuzumab »…). Vérifié avec le vrai SDK sur un faux serveur ; **pas encore
  testé contre la vraie API**. Effort : `high` pour l'extraction et l'audit, `medium` pour Jarvis.
- [x] **1.2** Sortie structurée fiable : passer l'extraction en *tool use* avec le schéma Pydantic (au lieu de « renvoie du JSON » + nettoyage des ```), un seul client réutilisé, réessais sur 429/529 (`max_retries` du SDK).
  Fait avec `output_config.format` (sorties structurées, mieux adapté que le tool use) : le JSON est garanti par l'API,
  schéma généré par `anthropic.transform_schema`. Les limites de longueur restent appliquées par `_clamp()` (un champ trop
  long est tronqué au lieu de faire échouer la consultation). Réponse coupée (`max_tokens`) → message clair.
  Client unique et réessais faits en 1.1. À voir plus tard : `strict: true` sur les outils de Jarvis (phase 3), et le
  streaming si de très longues consultations dépassent 16 000 tokens.
- [x] **1.3** `config.py` : y centraliser `REDIS_URL`, `CHROMA_PATH`, le modèle (aujourd'hui lus par `os.getenv` dans 3 fichiers).
  Fait : plus aucun `os.getenv` dans `app/`. Corrigé en route : le client Redis du limiteur n'avait aucun délai → un Redis
  muet bloquait **toutes les connexions** indéfiniment ; délai de 1 s, le fail-open fonctionne (vérifié en réel).
  ⚠️ `CHROMA_PATH` vaut `/tmp/chroma_db` : en Docker, la mémoire patient est perdue à chaque redémarrage (→ phase 4).
- [x] **1.4** Réécrire `tests/conftest.py` et `tests/test_llm.py` (ils testent `_generate`, `_wait_active`, `_to_mp3`… qui n'existent plus).
  ⚠️ Les tests ne doivent dépendre d'aucun Redis réel : `test_audio_upload_rules` **bloque indéfiniment** car `process_audio_task_celery.delay()` tente de joindre le broker (en local, le port 6379 est tenu par Docker Desktop qui ne répond pas). → Celery en mode `task_always_eager` ou tâche simulée dans les tests ; adapter `test_login_rate_limit` au limiteur Redis.
  Fait : **47 ✓ + 3 échecs attendus, en 6,5 s**, sans aucun service réel (Celery immédiat, faux Redis, ChromaDB jetable,
  vrai SDK Anthropic sur faux serveur). Tests Gemini supprimés ; nouveaux tests : erreurs API traduites, repli, refus,
  réponse coupée, clé manquante, Jarvis, audit pharmaco, pipeline audio complet (succès et erreur), fail-open Redis.
  Les 3 échecs attendus sont en `xfail(strict=True)` : quand 2.1 / 2.6 seront corrigés, pytest exigera de retirer le marqueur.
- [x] **1.5** `.env.example`, README (architecture, démarrage, limites) et `evals/run_eval.py` → Claude + Whisper.
  Fait : plus aucune mention de Gemini. README : architecture réelle (worker Celery, Whisper local, Jarvis, ChromaDB),
  démarrage local avec et sans Redis, toutes les routes, limites connues honnêtes (Jarvis, mémoire en clair).
  L'éval refuse de tourner en mode `stub` et prévient qu'elle consomme des crédits.
- [x] **1.6** Lancer les évals, coller le tableau de résultats dans le README.
  Fait (Opus 5.5, prompt v3.2, 18 exécutions) : **89 % de cas réussis**, 0 médicament inventé, 0 traitement habituel
  recopié, 0 sortie invalide, rappel 100 %. Échecs : cas « symptôme nié » 2/3 (fièvre et nausées niées mais listées) → 2.7.
  **18 alertes d'ancrage alors que l'IA ne s'est pas trompée** : une alerte sur chaque consultation = alerte ignorée par le
  médecin → 2.1 est prioritaire. Coût réel non mesuré par le script (voir la console Anthropic).

## Phase 2 — Bugs fonctionnels
- [x] **2.1** **Validation des médicaments** : `est_medicament_valide` exige le libellé exact de la base (« DOLIPRANE 1000 mg » ✅, « Doliprane » ❌, « Paracétamol » ❌, « Amoxicilline » ❌). Presque chaque prescription déclenche donc une fausse « ALERTE hallucination », et Jarvis refuse d'ajouter des médicaments courants. → correspondance sur le nom commercial / la molécule, insensible au dosage.
  Fait : le nom (mots avant le dosage) est comparé au **début** des noms de la base ; un premier mot générique
  (« acide », « crème », « collyre »…) doit être suivi d'un second mot reconnu ; « vitamine D » reconnu via « D3 ».
  Testé sur 40 noms (vrais médicaments acceptés ; inventés, conseils et formes seules refusés). 86 ✓ + 1 échec attendu (2.6).
  Limite connue : « Sirop Toplexil » (forme avant le nom) est refusé, « Toplexil sirop » accepté. Effet sur les 18 alertes
  de l'éval à mesurer lors de la re-mesure de 2.7.
- [x] **2.2** `worker.py` lit `patient.historique_medical`, qui n'existe pas → l'audit pharmacologique **ne tourne jamais**. Utiliser `patient.antecedents`, et faire le même audit sur la route texte.
  Fait : nouveau module `app/brouillon.py` (`remplir_brouillon`), seul endroit qui remplit un brouillon, utilisé par la
  route texte ET le worker audio (la duplication était la cause du bug). Tests : l'audit reçoit les vrais antécédents et
  son alerte s'affiche en tête, sur les deux chemins. À savoir : sur la route texte, l'audit ajoute un 2e appel à Claude
  (quelques secondes) quand il y a des médicaments et des antécédents.
- [x] **2.3** Docker : l'API écrit l'audio dans son `/tmp`, le worker le cherche dans **son** `/tmp` (autre conteneur) → l'audio échoue en Docker. Volume partagé ou envoi par Redis.
  Fait : volume partagé `audiotmp` (choisi plutôt que Redis : 25 Mo de données de santé n'ont pas à transiter ni être
  persistés dans Redis), variable `AUDIO_TMP_DIR`, dossier créé avec les bons droits dans l'image. Corrigé en route : si la
  file d'attente est en panne, l'audio restait orphelin sur le disque et la consultation bloquée « en cours » → 503,
  fichier supprimé, consultation en erreur. Tests ajoutés (90 ✓). ⚠️ **Conteneurs non testés en réel** : Docker Desktop
  ne démarre pas sur le PC de dev ; `docker compose config` valide la syntaxe. À tester dès que Docker refonctionne.
- [x] **2.4** `_fail_stale_processing` au démarrage de l'API passe en erreur des consultations que le worker Celery est peut-être encore en train de traiter.
  Fait : seules les analyses « en cours » depuis plus de `AUDIO_PROCESSING_TIMEOUT_MINUTES` (60 par défaut) passent en
  erreur (`brouillon.expirer_si_bloquee`), au démarrage de l'API **et** quand le front interroge la consultation : un
  worker planté ne fait plus attendre le médecin indéfiniment. Un résultat tardif du worker n'écrase pas l'erreur affichée.
  Tests : redémarrage sans effet sur une analyse récente, expiration en attente, résultat tardif ignoré (93 ✓).
- [x] **2.6** Rétablir le contrôle « diagnostic présumé sans citation » dans `check_grounding` (promis par le README, perdu lors d'une réécriture ; révélé par les tests en 1.4).
  Fait : alerte si un diagnostic est posé sans citation « diagnostic » ; aucune alerte quand il n'y a pas de diagnostic
  (« Non spécifié », « Not specified », vide). 98 ✓, plus aucun échec attendu.
- [x] **2.7** Symptômes niés : règle explicite dans le prompt (un symptôme nié par le patient ne va jamais dans
  `symptomes`), `PROMPT_VERSION` incrémentée, puis re-mesure. Au passage : faire enregistrer par `run_eval` la sortie brute
  de chaque cas dans `results.json` (aujourd'hui on voit qu'un cas échoue, pas ce que l'IA a écrit), et le nombre de
  tokens consommés pour connaître le coût réel par consultation.
  Fait : prompt `v3.3`. Re-mesure (Opus 5.5, 18 exécutions) : **100 % de cas réussis** (89 % avant), 0 symptôme nié
  listé, **3 alertes au lieu de 18** (effet de 2.1). Coût estimé : **~0,018 $ par consultation** pour l'extraction
  (≈2 200 tokens en entrée, ≈460 en sortie ; hors audit pharmaco et Jarvis). `results.json` contient maintenant la
  sortie brute, les alertes et les tokens de chaque cas.
- [x] **2.8** Les 3 alertes restantes : un conseil sans nom de produit (« pastilles pour la gorge en vente libre ») est
  placé dans `medicaments` et signalé « hallucination probable », ce qui est faux et anxiogène. → Prompt : les conseils
  sans produit nommé vont dans `recommandations_generales` ; et formulation d'alerte plus juste (« absent de la base
  officielle : vérifiez le nom ») pour distinguer « inconnu » de « inventé ».
  Fait : prompt `v3.4` + alertes distinctes (« introuvable, vérifiez le nom » si prononcé, « invention probable »
  sinon). Re-mesure : **100 %, 0 alerte** (3 avant), 0,017 $ par consultation. 151 ✓.
- [x] **2.5** Petits nettoyages : code mort `body.status` dans le PATCH, `prompt_personnalise` (en base mais jamais utilisé : le brancher ou le retirer), chemin relatif de `medicaments.txt`.
  Fait : code mort retiré (la validation passe uniquement par `/validate`) ; chemin absolu pour `medicaments.txt`
  (lancée depuis un autre dossier, l'appli chargeait une base vide → tous les médicaments signalés) ; `ruff` : 21 → 16
  erreurs, **les 16 restantes sont toutes dans le code de Jarvis** réécrit en phase 3 (la CI sera verte après).
  `prompt_personnalise` : colonne conservée (la supprimer demanderait une migration) → idée de fonctionnalité en 6.4.

## Phase 3 — Sécuriser Jarvis (prioritaire avant toute démo)
- [x] **3.1** 🔴 **Faille d'isolation** : `ajouter_medicament` / `ajouter_symptome` / `modifier_diagnostic` cherchent la consultation par `patient_id` **sans vérifier qu'il appartient au médecin** → un médecin peut écrire dans le dossier d'un autre via Jarvis.
  Fait : faille prouvée par un test (qui échouait), puis corrigée : toute action d'écriture de Jarvis vérifie d'abord que
  le patient appartient au médecin connecté (même réponse qu'un patient inexistant). **2e bug découvert par les tests** :
  `ajouter_medicament` / `ajouter_symptome` annonçaient l'ajout sans rien enregistrer (copie superficielle → SQLAlchemy ne
  voyait aucun changement) ; corrigé par copie profonde. `tests/test_jarvis.py` : 7 tests à travers la vraie API. 106 ✓.
- [x] **3.2** `supprimer_patient` efface sans confirmation sur une simple phrase. → Jarvis *propose*, le front demande confirmation, l'API exécute.
  Fait : Jarvis renvoie `status: "confirmation"` (nom du patient, « irréversible ») sans rien effacer ; le chat affiche
  [Annuler] [Supprimer définitivement] ; seul ce clic appelle `DELETE /api/patients/{id}` (isolation + journal d'audit).
  Tests serveur : rien n'est effacé sans confirmation, la suppression confirmée est journalisée (108 ✓).
  ⚠️ Front non testé en navigateur (pas de Node ni de navigateur automatisé sur le PC) : à vérifier à la main.
- [x] **3.3** Toutes les actions de Jarvis passent par le journal d'audit et refusent une consultation validée.
  Fait : `jarvis_ajouter_medicament`, `jarvis_ajouter_symptome`, `jarvis_modifier_diagnostic` (sur la consultation),
  `jarvis_recherche` et `jarvis_propose_suppression` (sur le patient) ; préfixe `jarvis_` pour distinguer Jarvis du
  médecin ; aucun contenu médical dans le journal (testé). Consultation validée : déjà refusée (Jarvis n'écrit que dans
  un brouillon), désormais couverte par un test. 113 ✓.
- [x] **3.4** Antécédents lus **en base** (aujourd'hui envoyés par le navigateur, donc falsifiables) ; ne plus renvoyer `str(e)` au client ; limiteur de débit sur `/copilot/chat` ; `role` limité à user/assistant.
  Fait : en réalité le front n'envoyait **jamais** les antécédents → la règle « bloque en cas d'allergie » de Jarvis était
  fictive. Antécédents relus en base (patient affiché, vérifié comme appartenant au médecin) **et** renvoyés avec le
  résultat de `rechercher_patient_par_nom` (cas « Mets de l'amoxicilline à Alice » depuis l'accueil). Erreurs internes :
  message générique, détail dans les logs (un 404 n'est plus transformé en 500). Limiteur 30 messages/min/IP ; tailles
  max (message, historique, image) ; `role` limité ; recherche : `%`/`_` littéraux. 122 ✓.
- [x] **3.5** Vraie boucle d'outils (plusieurs appels successifs), type d'image réel (pas toujours JPEG).
  Fait : boucle manuelle (jusqu'à 6 tours par message, coût borné) ; Claude enchaîne recherche → vérification des
  allergies → action → phrase finale, appels parallèles gérés (tous les résultats dans un seul message), erreurs d'outil
  renvoyées à Claude (`is_error`) qui les explique. Code découpé : `_executer_outil` / `_reponse_jarvis` / boucle.
  Outils `strict: true`. Outils d'historique retirés tant que la mémoire patient n'existe pas (phase 4). Type d'image
  détecté sur les octets (PNG, JPEG, GIF, WEBP). Front : un événement par action (surlignage), plus de « téléportation »
  hors de la consultation en cours, et **les documents rédigés sont enfin affichés** (avant : seul le titre).
  `ruff` : **0 erreur sur tout le projet** (la CI peut passer au vert). 129 ✓.
- [x] **3.6** Tests : isolation Jarvis, confirmation de suppression, refus sur consultation validée.
  Fait au fil de 3.1 à 3.5 : `tests/test_jarvis.py` (33 tests à travers la vraie API).

## Phase 4 — Mémoire patient (RAG) propre

**Décision (13/10/2026)** : pas de base vectorielle. Quand le médecin pose une question sur le passé, Jarvis relit les
consultations **validées** du patient dans PostgreSQL (déjà chiffrées au repos, isolées par médecin, effacées en cascade
avec le patient) et Claude cherche la réponse dedans. Alternatives écartées : ChromaDB sécurisé (2e base à synchroniser,
vecteurs en clair, torch +540 Mo) et pgvector (vecteurs en clair, modèle d'embeddings à héberger).

- [x] **4.1** Aujourd'hui ChromaDB stocke les comptes-rendus **en clair** dans `/tmp`, ce qui contredit la promesse « chiffré au repos ». Choisir : chiffrer le volume, ou recherche plus simple côté PostgreSQL.
  Fait : ChromaDB, sentence-transformers et torch retirés (code, config, dépendances, venv) ; 129 ✓ sans eux ; plus de
  téléchargement de modèle au démarrage de l'API ; image Docker allégée d'environ 540 Mo (torch) + ChromaDB.
- [x] **4.2** Droit à l'effacement : supprimer les vecteurs quand on supprime un patient ou une consultation.
  Réglé par la décision : les consultations sont déjà supprimées en cascade avec le patient.
- [x] **4.3** `upsert` au lieu de `add` (une revalidation plante), ajouter `doctor_id` aux métadonnées, chargement paresseux du modèle d'embeddings (il se télécharge aujourd'hui à l'import de l'API).
  Sans objet : plus de base vectorielle ni de modèle d'embeddings.
- [x] **4.4** Brancher `rechercher_historique_patient` dans Jarvis (renvoie actuellement « n'a pas pu être chargé »).
  Fait : outil `consulter_historique` (strict) : consultations **validées** du patient (les brouillons peuvent contenir
  des erreurs de l'IA), résumé compact (date, motif, symptômes, diagnostic, traitement, examens, sans la transcription),
  50 plus récentes au plus, antécédents en tête ; appartenance vérifiée ; chaque consultation relue tracée
  (`jarvis_lecture_historique`) ; consigne : citer les dates, ne jamais répondre de mémoire. 134 ✓.
  Non testé contre la vraie API (qualité des réponses de Claude sur l'historique à évaluer, cf. éval Jarvis en 5.x).

## Phase 5 — Qualité
- [x] **5.1** Tests du worker et du copilote, CI verte.
  Fait : étapes de la CI rejouées en local (ruff vert, tests sans service externe) ; **couverture 90 % → 95 %** avec
  les tests de la transcription Whisper (succès, silence, audio illisible, modèle non chargé, réglages), du mode démo,
  de l'autocomplétion (désormais réservée aux médecins connectés), de la modification de patient et de la suppression
  de consultation. 161 ✓. Reste : voir la CI tourner réellement sur GitHub (dépend de 0.2).
- [x] **5.5** Évaluation de Jarvis (comme `evals/` pour le compte-rendu) : scénarios synthétiques rejoués contre la vraie
  API — enchaînement recherche → action, refus sur allergie, homonymes (doit demander lequel), questions d'historique
  (réponse juste et datée, pas d'invention), demande de suppression (doit passer par la confirmation). Mesurer aussi le
  coût moyen d'un message à Jarvis. C'est l'argument de vente : il faut des chiffres.
  Fait : `evals/jarvis_eval.py` (10 scénarios, base jetable, vérification en base, script testé). Mesure réelle
  (Opus 5.5, 30 messages) : **100 % de réussite**, 2,8 appels à Claude et **~0,034 $ par message**. Le médicament
  inventé a été bloqué par le contrôle du code (Claude avait tenté de l'ajouter) : le filet de sécurité sert.
- [x] **5.6** Recherche de patient par nom complet : « Jean Dupont » ne trouve rien (le texte entier est comparé au nom
  OU au prénom), Claude doit relancer avec « Dupont » → un appel à Claude de trop dans la plupart des messages
  (~30 % du coût de Jarvis). Chercher mot par mot (chaque mot doit correspondre au nom ou au prénom), puis re-mesurer.
  Fait : `filtre_nom` (patients.py), partagé par Jarvis ET la barre de recherche (même défaut côté interface) :
  « Jean Dupont », « Dupont Jean », « dup » trouvent le patient ; recherche vide refusée. 148 ✓.
  Re-mesure (30 messages) : toujours **100 %**, **2,4 appels** au lieu de 2,8, **0,029 $** au lieu de 0,034 $ par message
  (−15 %). Le cas « patient inconnu » fait encore 3 recherches (Claude essaie des variantes) : comportement prudent, gardé.
- [x] **5.4** 🔴 `docker-compose.yml` publie Redis sur le port 6379 de la machine, sans mot de passe : n'importe qui sur le réseau peut lire ou vider la file d'attente. Retirer `ports:` (les conteneurs se parlent sur le réseau interne) et protéger Redis par mot de passe. Idem vérifier que PostgreSQL n'est pas exposé.
  Fait : plus de port publié pour Redis, `--requirepass` obligatoire (`REDIS_PASSWORD`, compose refuse de démarrer
  sans), URL avec mot de passe pour l'API et le worker (vérifié : lue par redis-py et Celery), healthcheck Redis.
  PostgreSQL n'était pas exposé. Seul le port 8000 reste publié → en production, le mettre derrière un reverse proxy
  HTTPS (à prévoir avec le déploiement, 6.2). `docker compose config` validé ; conteneurs non lancés (Docker Desktop HS).
- [x] **5.2** Image Docker plus légère : torch, sentence-transformers et chromadb ont déjà été retirés (4.1, ~540 Mo).
  Reste : image API sans faster-whisper ni ffmpeg, image worker avec. Bloqué tant que Docker ne fonctionne pas sur le PC.
  Fait (14/10) : **paquet système ffmpeg retiré** de l'image (plus aucun `apt-get`) : faster-whisper décode l'audio
  avec PyAV, qui embarque ses propres bibliothèques FFmpeg ; prouvé sans ffmpeg sur la machine (WebM et OGG/Opus,
  MP4/AAC, PATH vidé) par `tests/test_image_docker.py` (4 tests ; le test du Dockerfile échoue sur l'ancienne
  version). La CI construit l'image, affiche sa taille et vérifie les décodeurs Opus/AAC **dans l'image Linux**.
  Image API sans Whisper : **abandonnée** (choix du propriétaire) : depuis 10.6 la dictée à Jarvis est transcrite
  par l'API ; la confier au worker (une tâche à la fois) ferait attendre une dictée derrière une consultation.
  ⚠️ Gain non mesuré : Docker ne démarre pas sur le PC ; mesure au premier `docker build` (local ou CI).
- [x] **5.7** Jarvis répond parfois en Markdown (`**gras**`) mais le chat affiche le texte brut : le médecin voit des
  astérisques. Consigne « texte simple » dans le prompt de Jarvis, ou rendu minimal et sûr du gras/des listes.
  Fait : `richText()` dans le chat (gras, listes, titres affichés en gras), construit en nœuds DOM sans HTML brut ;
  consigne de mise en forme dans le prompt de Jarvis ; test anti-injection précisé (`.innerHTML`, `.outerHTML`,
  `insertAdjacentHTML`, `document.write`). 199 ✓. ⚠️ Rendu à vérifier dans le navigateur.
- [x] **5.8** Ondes de la voix pendant l'enregistrement (demande du propriétaire, « comme WhatsApp ») : barres qui
  défilent selon le volume (Web Audio, rien n'est envoyé), alerte « je ne vous entends pas » après 4 s de silence et
  « très fort » en cas de saturation. Corrections issues du test réel : page « Modifier le dossier », affichage du
  brouillon (h() et propriétés en lecture seule), consigne de consentement, mode `AUDIO_TRAITEMENT_LOCAL`.
  Parcours principal **validé en réel** le 13/10 : enregistrement → Whisper local (11 s) → Claude → brouillon.
- [x] **5.3** Front : sortir les styles inline de Jarvis vers `style.css` (ses couleurs blanches écrites en dur le
  rendent **illisible en mode sombre**, alors que le reste de l'interface le gère), états de chargement et d'erreur,
  affichage tablette/mobile. Nécessite une vérification à l'œil par le propriétaire.
  Fait : styles de Jarvis déplacés dans `style.css` (classes `.jarvis-*`, variables de thème : mode sombre), chat
  plein écran en bas sur téléphone, bandeau des allergies et surlignage des actions de Jarvis lisibles en mode sombre,
  attributs d'accessibilité (rôles, libellés). 🔴 **Corrigé : à la déconnexion, le chat de Jarvis restait affiché avec
  la conversation** (noms de patients) → visible par le médecin suivant sur un poste partagé. Ancien CSS `.copilot-*`
  mort supprimé. Tests permanents : aucune couleur en dur dans app.js, la déconnexion retire le chat. 222 ✓.
  ⚠️ **Rendu à vérifier à l'œil** (clair, sombre, téléphone).

## Phase 6 — Produit (dépend de tes choix, voir questions)
- [x] **6.1** Marché **France** (décidé, voir Décisions). Reste : base officielle BDPM à jour et rafraîchissable
  (aujourd'hui `app/data/medicaments.txt` mêle libellés BDPM et noms israéliens), contrôle du format RPPS (11 chiffres).
  Fait : `python -m app.data.maj_bdpm` régénère la liste depuis le fichier officiel de l'ANSM (AMM **actives**
  uniquement : 14 124 noms ; 802 médicaments retirés/abrogés/suspendus en moins, qui déclenchent maintenant une
  alerte), en-tête de traçabilité (source, date), refus des fichiers suspects (page HTML, format, fichier tronqué)
  avec écriture atomique. L'ancienne liste ne contenait en fait aucun nom israélien : `israel_extractor.py` supprimé.
  RPPS validé (11 chiffres, facultatif). 230 ✓. À faire de temps en temps : relancer la mise à jour (la BDPM évolue).
- [ ] **6.2** Démo en ligne (mode `stub` ou clé limitée), vidéo de 2 minutes, README final.
- [x] **6.4** Préférences de rédaction par médecin (style, abréviations, structure du compte-rendu) : la colonne chiffrée
  `doctors.prompt_personnalise` existe déjà mais n'est ni modifiable (pas d'API/UI) ni utilisée. Argument de vente possible
  (« Jarvis s'adapte à votre façon d'écrire »). Attention à l'injection de consignes dans le prompt.
  Fait : routes `GET/PUT /api/auth/preferences` (2 000 car., chiffrées, journalisées sans contenu) ; appliquées au
  compte-rendu (texte ET audio) et à Jarvis via `llm.bloc_preferences` : bloc délimité, balise non refermable, cadre
  explicite « forme uniquement, jamais les règles de sécurité ». Page « Mon compte » (ex-« Sécurité »).
  **Nouveau test permanent** `tests/test_frontend.py` : app.js doit être du JavaScript valide (il a attrapé une vraie
  erreur pendant cette étape) et sans innerHTML. 196 ✓. Scénarios d'éval ajoutés (préférences hostiles et légitimes,
  option `--only` pour rejouer quelques cas) : **100 % sur la vraie API** (12 exécutions, ~0,30 $).
- [x] **6.5** ⚖️ Conservation du dossier médical : l'API permet de supprimer un patient ou une consultation **validée**.
  En France, le dossier médical doit en principe être conservé 20 ans ; le droit à l'effacement RGPD a des exceptions
  pour les données de santé. À faire trancher par un juriste : archivage au lieu de suppression, qui peut supprimer quoi.
  Fait (règle prudente, à valider par le juriste) : consultation **validée** → archivée ; brouillon/erreur → supprimé ;
  patient avec consultations validées → archivé avec son dossier ; sans → supprimé. Archivé = invisible partout
  (liste, recherche, Jarvis, historique, accès direct, nouvelle consultation) mais inclus dans l'export RGPD art. 20 ;
  section « Archives » dans « Mon compte » avec restauration ; bouton « Archiver » sur une consultation validée (aucun
  recours avant) ; journal : `archive` / `restore`. Migration `e5f6a7b8c9d0`. 220 ✓. Non fait : purge automatique au
  terme de la durée légale.
- [ ] **6.3** Si objectif startup : checklist de `docs/BUSINESS.md` (HDS, 2FA, reset mot de passe, verrouillage de compte, avis réglementaire…).
  - [x] **6.3a** Verrouillage du compte : 5 mots de passe faux d'affilée → 15 min (`LOGIN_MAX_ATTEMPTS`,
    `LOGIN_LOCK_MINUTES`), bon mot de passe refusé pendant le verrou, compteur remis à zéro au succès, même message
    d'erreur dans tous les cas (pas d'énumération des comptes), journal : `login_failed` (visible du médecin),
    `account_locked`, `login_refused_locked`. Migration `a1b2c3d4e5f6` testée (montée/descente, `alembic check`). 165 ✓.
  - [x] **6.3b** Double authentification (TOTP : code à 6 chiffres, Google Authenticator & co).
    Serveur fait (`app/totp.py`, routes `/api/auth/2fa/setup|enable|disable`, champ `otp` au login) : activation en
    deux temps (QR code SVG puis 1er code), 10 codes de secours à usage unique stockés en empreintes, secret chiffré,
    anti-rejeu, tolérance ±30 s, codes faux comptés pour le verrouillage, désactivation = mot de passe + code.
    Migration `b2c3d4e5f6a7` testée. 180 ✓. Interface faite (page « Sécurité », champ code à la connexion, codes de
    secours téléchargeables ; syntaxe JS validée). ⚠️ **Reste à valider dans le navigateur** avec un vrai téléphone.
  - [x] **6.3c** Déconnexion après inactivité.
    Fait : session glissante (jeton de 20 min renouvelé par `/api/auth/refresh` tant que le médecin est actif),
    déconnexion après 15 min sans clavier/souris (`SESSION_IDLE_MINUTES`) avec message ; **un enregistrement en cours
    compte comme une activité** (pas de coupure en pleine consultation). Côté serveur, une session non renouvelée
    expire en 20 min même si le front est contourné. 183 ✓. ⚠️ Comportement du front à valider dans le navigateur.
  - [x] **6.3e** Réinitialisation du mot de passe par e-mail.
    Fait : `app/emails.py` (SMTP générique : Brevo, Mailjet, SES, OVH... — **service à choisir puis 5 lignes dans `.env`**),
    routes `/api/auth/password/forgot` (réponse identique + envoi en arrière-plan : pas d'énumération des comptes) et
    `/api/auth/password/reset` (jeton de 256 bits stocké en empreinte, 30 min, usage unique, nouvelle demande = ancien
    lien invalide, sessions fermées, verrou levé, **2FA toujours exigée**). Lien `#/reinitialiser/<jeton>` (jamais
    envoyé au serveur ni dans les journaux). Pages « Mot de passe oublié » et « Nouveau mot de passe ». Migration
    `d4e5f6a7b8c9`. 211 ✓. ⚠️ Écrans à valider dans le navigateur ; envoi réel à tester une fois le service choisi.
  - [x] **6.3f** Révocation des sessions : un jeton reste valide jusqu'à son expiration même après « Déconnexion »
    ou changement de mot de passe (JWT sans état). Ajouter un compteur de version de session par médecin.
    Fait : `doctors.session_version` dans chaque jeton ; incrémentée à la déconnexion (`/api/auth/logout`, tous
    appareils), au changement de mot de passe (nouvelle route `/api/auth/password` + formulaire dans « Sécurité » :
    il n'existait aucun moyen de changer son mot de passe) et à l'activation de la 2FA. Migration `c3d4e5f6a7b8`.
    Corrigé en route : le bouton « Déconnexion » aurait affiché « [object PointerEvent] » (bug introduit en 6.3c). 186 ✓.
  - [ ] **6.3d** Hors code : hébergeur HDS, contrat fournisseur IA, AIPD, avis réglementaire, CGU, assurance.

---

## Phase 7 — Demandes du propriétaire (retours de son test dans le navigateur, 13/10/2026)

À réaliser **dans une prochaine session**, une demande à la fois (même méthode : test, commit, résumé). Les mots du
propriétaire sont entre guillemets ; les « Notes » sont des remarques techniques de Claude, à discuter avant de coder.

- [x] **7.1 Consultation validée modifiable.** « Après acceptation, c'est écrit que ce ne sera plus modifiable : je veux
  qu'elle soit modifiable après, pour ajouter des choses apprises hors consultation. »
  Décision du propriétaire (13/10) : **compléments datés** (le texte validé reste intact).
  Fait : colonne chiffrée `consultations.complements` (migration `f6a7b8c9d0e1` testée), route
  `POST /api/consultations/{id}/complements` (consultation validée uniquement, 1 à 4 000 car., 50 au plus, journal
  `complement` sans contenu) ; un complément ne se modifie ni ne se supprime (une erreur se corrige par un nouveau
  complément). Les compléments apparaissent datés dans le **PDF du compte-rendu** (pas sur l'ordonnance, déjà remise
  au patient), dans l'**historique lu par Jarvis** et dans l'export RGPD. Front : section « Compléments après
  validation » (liste + ajout avec confirmation), nouveau message au moment de valider. 15 tests, 245 ✓.
  ⚠️ Écran à vérifier dans le navigateur. Non fait : Jarvis ne peut pas ajouter de complément lui-même (à demander si
  utile) ; un complément qui change le traitement ne produit pas de nouvelle ordonnance (en faire une nouvelle consultation).
- [x] **7.2 Séparer le dossier patient (permanent) de la consultation (ponctuelle).** « Le dossier du patient doit contenir
  les informations permanentes (nom, prénom, âge, poids, adresse, allergies, tout ce que doit contenir un dossier
  médical) et le fichier de la consultation doit être à part ; les allergies doivent faire partie du dossier patient. »
  Champs validés par le propriétaire (14/10), plus le n° de sécurité sociale.
  Fait : dossier = identité (+ **sexe**, **n° de sécurité sociale** avec clé de contrôle vérifiée, Corse 2A/2B) et
  dossier médical **chiffré** : **allergies** (séparées des antécédents), antécédents, **traitements de fond**, poids,
  taille, groupe sanguin, médecin traitant. Migration `b8c9d0e1f2a3` testée. L'IA lit le dossier via
  `llm.dossier_medical` (« Allergies : ... Antécédents : ... Traitements de fond : ... ») : audit pharmacologique
  (vérifie maintenant aussi les interactions avec les **traitements de fond**), Jarvis (patient affiché, recherche,
  historique). Le compte-rendu ne garde que le jour même : champ « antécédents » retiré du schéma de l'IA, du PDF et
  de l'écran ; consigne d'extraction ajoutée (une information permanente importante pour le jour va dans le motif) ;
  **prompt `v3.5`**. Les comptes-rendus d'avant gardent leur champ tel qu'il a été validé (affichage, PDF). Front :
  formulaire unique création/modification (Identité / Dossier médical), fiche patient avec bandeau des allergies et
  résumé du dossier (IMC calculé) ; anciens dossiers : les antécédents ne sont **pas triés automatiquement**, un
  rappel invite à ranger les allergies. Compte de démo et éval Jarvis mis à jour. 28 tests, 339 ✓.
  Re-mesure (14/10, ~0,62 $) : comptes-rendus **100 %** (24 exécutions : 0 invention, 0 symptôme nié, 0 alerte,
  0,018 $/consultation) ; Jarvis, scénarios allergies (allergies lues dans le nouveau champ) : **6/6**.
  ⚠️ Écrans à vérifier dans le navigateur.
- [x] **7.3 Certificats et courriers de Jarvis en PDF.** « Le certificat, je veux que Jarvis me le donne en fichier .pdf. »
  Fait : dans le chat, le document est **modifiable** (le médecin complète ou corrige) puis « Télécharger en PDF »
  (avertissement s'il reste des [crochets]). Route `POST /api/copilot/document/pdf` : même en-tête que les autres PDF
  (cabinet, patient, date), zone de signature, mention « rédigé avec l'assistance d'une IA, relu par le praticien » ;
  rien n'est conservé, seul le téléchargement est journalisé (`pdf_document`, sans contenu). L'outil
  `rediger_document` reçoit un `patient_id` (0 = aucun) **vérifié** (un patient d'un autre médecin est refusé) et
  journalisé (`jarvis_rediger_document`) ; consigne : ne pas recopier l'en-tête ni la signature (ajoutés par le PDF).
  `pdf.py` réorganisé (en-tête et signature partagés). 16 tests, 288 ✓.
  Éval réelle (nouveau scénario `certificat-rempli`, 3 exécutions, ~0,10 $) : **3/3** rattachés au bon patient, avec
  le nom du médecin, le nom et la date de naissance du patient, la ville et la date du jour, **aucun crochet**. Mais
  **2/3 contiennent l'adresse du cabinet** dans le texte, ce que le critère strict compte comme un échec (33 %). Le
  texte n'était pas enregistré : impossible de savoir s'il s'agit d'un en-tête recopié (doublon dans le PDF) ou d'une
  formule normale (« exerçant au 12 rue des Lilas »). L'éval enregistre maintenant le texte (`document`).
  Re-mesure (3 exécutions, ~0,10 $, textes lus) : l'adresse apparaît dans « médecin généraliste **exerçant au** 12 rue
  des Lilas » = formule normale, pas un en-tête recopié. **Critère corrigé** (rien avant « Je soussigné », pas le
  téléphone du cabinet) et testé dans les deux sens : les 3 certificats réels passent → **100 %** (3/3). Les 3 sont
  complets, datés du jour, « Fait à Paris », sans crochet.
  ⚠️ Chat et PDF à vérifier dans le navigateur.
- [x] **7.4 Documents remplis avec les informations du médecin + profil du médecin.** « "Je soussigné(e), Docteur [Nom et
  prénom du médecin], [Spécialité]" doit être rempli avec les données qu'on a sur le docteur ; chaque docteur qui crée
  un compte doit aussi entrer quelques informations personnelles nécessaires. »
  Fait : adresse du cabinet, code postal, ville et téléphone **obligatoires à l'inscription**, n° Assurance Maladie
  facultatif (comme le RPPS), formats vérifiés ; page « Mon compte » : panneau « Mon profil professionnel »
  (`PUT /api/auth/profil`, journal `update_profile`) ; comptes existants : bandeau « Complétez votre profil » sur
  l'accueil (`profil_complet` dans `/auth/me`). Migration `a7b8c9d0e1f2` testée. **Jarvis** reçoit le profil du médecin
  (bloc délimité, non refermable), la **date du jour** (Europe/Paris ; il ne la connaissait pas) et l'identité du
  patient affiché ou trouvé (nom, **date de naissance**) avec la consigne de ne plus laisser de crochets pour une
  information connue. **PDF** : en-tête du cabinet (adresse, téléphone, RPPS, n° AM) et « Fait à <ville>, le <date> ».
  L'éval de Jarvis reçoit désormais le même contexte que la production. 27 tests, 272 ✓.
  ⚠️ Formulaires à vérifier dans le navigateur. Non fait : signature scannée (image) sur les PDF (upload + stockage à
  prévoir, à demander si utile) ; qualité des certificats rédigés non mesurée sur la vraie API (scénario d'éval à
  ajouter avec 7.3).
- [x] **7.5** « 3) je veux pas » : **sans objet** (le propriétaire confirme qu'il ne voulait rien demander).
- [x] **7.6 Préférences de l'IA depuis le chat de Jarvis.** « Je veux changer la place des préférences : quand on est sur le
  chat avec Jarvis, il y aura un emoji réglage (⚙️), et c'est là que la personne pourra adapter son IA. »
  Fait : bouton ⚙️ dans l'en-tête du chat ; les préférences de rédaction s'affichent à la place de la conversation
  (relues à chaque ouverture), « ← Retour au chat » pour revenir (la conversation est conservée). Panneau retiré de
  « Mon compte », qui indique où le trouver. Même API (`/api/auth/preferences`), rien à changer côté serveur. Test
  statique ajouté. ⚠️ À vérifier dans le navigateur (clair, sombre, téléphone).
- [x] **7.7** « 5) » : **sans objet** (idem).
- [x] **7.8 Consentement par saisie du nom du patient.** « Le client n'a pas à cocher une case pour accepter d'être
  enregistré, mais plutôt qu'il écrive son nom entier (le même précis que sur le dossier). »
  Fait : la case à cocher est remplacée par un champ où le patient écrit son nom complet, placé **en tête** de
  « Nouvelle consultation » : il conditionne le **démarrage de l'enregistrement** (avant : la case se cochait après
  coup) et la génération du compte-rendu (enregistrement, fichier ou texte). Accepté : « prénom nom » ou « nom
  prénom », majuscules et espaces en trop indifférents ; accents et traits d'union exigés. Indication en direct
  (« ✓ Consentement recueilli » / « pas encore identique au dossier »). Test statique ajouté (pas de moteur JS pour
  tester la règle elle-même). 290 ✓.
  ⚠️ À vérifier dans le navigateur. Vérification serveur et journal : voir 7.9.
- [x] **7.9 Consentement vérifié par le serveur et journalisé** (proposé par Claude, accepté par le propriétaire).
  Fait : le nom saisi part avec chaque demande (champ `consentement`, texte et audio) ; le serveur applique la même
  règle que le navigateur (+ normalisation Unicode) **avant** tout appel à l'IA et avant d'écrire l'audio sur le
  disque (422 sinon : rien n'est créé) ; chaque consultation créée a sa ligne `consentement` au journal (date,
  médecin, consultation ; le nom saisi n'est pas conservé). Tests existants adaptés (constante `CONSENTEMENT`).
  18 tests, 311 ✓. Limite : cela prouve qu'un nom identique au dossier a été saisi sur le poste du médecin, pas qui
  l'a tapé ; le texte d'information remis au patient reste à faire valider par le juriste (6.3d).

## Phase 8 — Interface (retour du propriétaire, 14/10/2026)

« J'aime toutes les fonctionnalités, mais le site n'est pas bien organisé côté design : ça fait trop bazar, et la
liste des patients devrait être à gauche comme un menu. »

- [x] **8.0 Voir l'interface.** Outil `tools/apercu_ui.py` : démo jetable (IA simulée, gratuit), captures de chaque
  écran à 4 largeurs + mode sombre avec le Chrome installé (Playwright), détection du texte cassé, du débordement
  horizontal et des erreurs JS (vérifié : il détecte un bug réintroduit). Premier constat : 🔴 la fiche patient
  affichait « [object HTMLElement] » à la place du dossier médical (bug de 7.2, invisible pour les tests) → corrigé ;
  sous 860 px de large, la liste des patients passait **au-dessus** du contenu, coupée après 3 noms.
- [x] **8.1 Refonte de la mise en page.** Menu de gauche sombre et fixe (logo, recherche, « + Nouveau patient »,
  patients avec initiales, âge et sexe, nombre de patients, carte du médecin connecté avec « Mon compte » /
  « Déconnexion ») ; sur petit écran (< 760 px) il devient un tiroir ouvert par ☰ au lieu de pousser le contenu.
  Accueil avec cartes (nouveau patient, Jarvis, mon compte). Fiche patient : en-tête (avatar, identité, âge, toutes
  les actions groupées), bandeau des allergies, deux colonnes (consultation + historique / dossier médical).
  Consultation : sections « Compte-rendu » / « Ordonnance » et **barre d'actions collante** (Enregistrer, Valider, PDF
  toujours visibles pendant la relecture). En-têtes de page communs, titres en sans-serif, liens « ← Retour »,
  bandeau de démo fixe. Corrigés en route : bouton « Envoyer » de Jarvis coupé, étiquette « Validée » étirée, bouton
  de Jarvis invisible en mode sombre. Vérifié sur les captures (1440, 1024, 800, 390 px, sombre). 339 ✓.
  ⚠️ À valider par le propriétaire sur son écran (goût, habitudes) : itérations possibles.
  Retours du propriétaire (14/10) appliqués : plus de bandeau « Complétez votre profil » (le profil est obligatoire
  à l'inscription ; le compte de démo local, créé avant 7.4, a reçu des coordonnées fictives) ; plus de carte
  « Jarvis » (doublon de l'icône) ni de carte « Mon compte » sur l'accueil ; le compte passe **en petit en haut à
  droite** (pastille avec initiales : nom, spécialité, « Mon compte », « Déconnexion »), dans la barre ☰ sur
  téléphone. Corrigé en route : barre du haut étirée sur téléphone quand la page est courte.
- [x] **8.3 « MedScribe » ramène à l'accueil + photo du médecin.** « Quand le médecin veut revenir au menu, il appuie
  sur MedScribe » ; « le docteur peut mettre sa photo : en petit dans le rond en haut à droite, et en haut à gauche
  de la page de son compte ».
  Fait : « MedScribe » (menu de gauche et barre ☰) est un lien vers l'accueil. Photo : `PUT/GET/DELETE
  /api/auth/photo` ; le fichier n'est **jamais conservé tel quel** (`app/photos.py` : recadrage carré 256 px,
  ré-encodage JPEG → métadonnées de l'appareil, dont la position GPS, supprimées ; fichier piégé neutralisé) ;
  JPEG/PNG/WEBP, 5 Mo max, « bombes » (petit fichier, image gigantesque) refusées ; journal `update_photo` /
  `delete_photo` ; servie en `data:` (CSP inchangée). Front : photo dans la pastille du compte et en grand sur
  « Mon compte » (Ajouter / Changer / Supprimer), initiales sinon. Migration `c9d0e1f2a3b4` testée. Outil de
  captures : photo de test, vérification du retour à l'accueil. 13 tests, 352 ✓.
- [x] **8.2** La liste des patients du menu renvoyait le dossier médical complet de **chaque** patient (allergies,
  n° de sécurité sociale...) alors qu'elle n'affiche que nom, âge et sexe. Fait : `GET /api/patients` renvoie
  `PatientResume` (id, nom, prénom, date de naissance, sexe) ; le dossier complet n'est envoyé qu'à l'ouverture de la
  fiche (minimisation des données, RGPD). 353 ✓, captures vérifiées.

## Phase 9 — Agenda des rendez-vous (demande du propriétaire, 14/10/2026)

« Au milieu de l'accueil : les prochains rendez-vous. S'il est 12 h, il voit ses rendez-vous de 12 h jusqu'au soir ;
s'il regarde le soir, ça lui montre le lendemain. Logique et beau. C'est le médecin lui-même qui ajoute les rendez-vous :
tout le système est à créer. Une petite icône calendrier dans le menu montre tous les rendez-vous du mois. »

Règles choisies par Claude (modifiables par le propriétaire) : durée par défaut 20 min (modifiable) ; deux
rendez-vous qui se chevauchent = refusé avec un message clair ; un rendez-vous peut viser une personne sans dossier
(« nouveau patient : M. Leroy », à rattacher ensuite) ; heures en heure de Paris ; motif et nom libre chiffrés ;
chaque création / modification / annulation journalisée (sans contenu).

- [x] **9.1 Le moteur (serveur).** Table `rendez_vous` (médecin, patient ou nom libre, début, durée, motif) +
  migration ; routes : créer, modifier, annuler, lister une période (60 jours au plus), et `prochains` : les
  rendez-vous restants aujourd'hui (pas encore terminés), sinon ceux du prochain jour qui en a, avec le libellé
  du jour (« Aujourd'hui », « Demain », « Lundi 19 octobre »). Isolation par médecin, patient vérifié, archivé
  refusé, chevauchements refusés. Tests (dont les cas limites : minuit, rendez-vous en cours, fin de journée).
  Fait : table `rendez_vous` (UTC en base, heure de Paris à l'affichage, changement d'heure géré), migration
  `d0e1f2a3b4c5` testée ; `app/routers/agenda.py` : `GET/POST /api/rdv`, `PUT/DELETE /api/rdv/{id}`,
  `GET /api/rdv/prochains` ; chevauchement refusé avec le rendez-vous en cause (bout à bout autorisé) ; rendez-vous
  d'un patient archivé masqués, supprimés avec le patient ; inclus dans l'export RGPD du patient ; journal
  `rdv_create/update/delete`. 26 tests (midi avec un rendez-vous en cours, soir → « Demain », vendredi soir →
  « Lundi 19 octobre », 23 h 50, heure d'hiver, jours de Paris vs UTC). 379 ✓. Pas encore d'écran (9.2).
- [x] **9.2 L'accueil : « Prochains rendez-vous ».** Au centre de l'accueil, une frise de la journée : heure,
  patient (initiales, nom), motif, durée ; le rendez-vous en cours et le suivant mis en avant (« En cours »,
  « Dans 25 min ») ; clic → dossier du patient ; bouton « + Rendez-vous » (fenêtre : patient existant cherché par
  son nom ou nouveau patient, date, heure, durée, motif) ; modifier / annuler ; état vide soigné. Captures.
  Fait : frise de la journée (heure, durée, initiales, nom, motif ; « En cours » et « Dans 35 min » mis en avant,
  « Nouveau patient » pour une personne sans dossier), rafraîchie chaque minute ; clic → dossier ; fenêtre native
  (Échap) : patient cherché par son nom ou nouveau patient, date, heure, durée, motif, erreur de chevauchement
  affichée, « Annuler le rendez-vous ». 🔴 **Corrigé en route grâce aux captures : décalage horaire.** Le PC de
  développement est à l'heure d'Israël : un rendez-vous « en cours » apparaissait « demain ». L'agenda suit
  désormais le **fuseau de l'appareil du médecin** (`?fuseau=`, heures exactes envoyées), Paris par défaut ;
  6 tests de fuseau. Corrigé aussi : une fenêtre ouverte survivait au changement de page. Outil de captures :
  rendez-vous de démo autour de l'heure actuelle + 2 parcours réels (chevauchement refusé, modification).
- [x] **9.3 Le calendrier du mois.** Icône 📅 dans le menu de gauche → page « Agenda » : grille du mois
  (aujourd'hui en évidence, rendez-vous de chaque jour), mois précédent / suivant, clic sur un jour → ses
  rendez-vous (ajouter, modifier, annuler) ; sur téléphone, une liste par jour. Captures.
  Fait : icône 📅 à côté de « + Nouveau patient » (en évidence sur l'agenda) → page « Agenda » : grille du lundi au
  dimanche (jours des mois voisins grisés, aujourd'hui en pastille, 3 rendez-vous par case puis « +N autres »),
  ‹ › et « Aujourd'hui », clic sur un jour → sa liste (ouvrir le dossier, modifier, annuler, « + Rendez-vous ce
  jour » prérempli) ; adresse `#/agenda/AAAA-MM/AAAA-MM-JJ` (un rechargement garde la vue) ; téléphone : grille
  compacte avec le nombre de rendez-vous par jour. Même fuseau que l'accueil. Outil de captures : agenda, ajout réel
  d'un rendez-vous depuis un jour du calendrier, mois suivant (vérifié aussi : la CSP bloque l'évaluation de code).
- [x] **9.4 Rendez-vous ↔ dossier.** Sur la fiche du patient : son prochain rendez-vous et « + Rendez-vous » ;
  depuis un rendez-vous : « Ouvrir le dossier / Démarrer la consultation » ; rattacher un « nouveau patient » à
  son dossier une fois créé.
  Fait : `GET /api/rdv/patient/{id}` (rendez-vous pas encore terminés, en cours compris, fuseau du médecin) ; fiche
  patient : bloc « Rendez-vous » (3 prochains, « + Rendez-vous » patient déjà choisi) au-dessus du dossier médical ;
  « Démarrer » sur le rendez-vous en cours ou le suivant de l'accueil, et « Ouvrir le dossier » / « Démarrer la
  consultation » dans la fenêtre → fiche ouverte sur « Nouvelle consultation », curseur dans le consentement (l'adresse
  redevient celle de la fiche) ; « Nouveau patient » → « Créer son dossier » : le rendez-vous est rattaché au dossier
  créé (ou décocher « Nouveau patient » pour choisir un dossier existant). 4 tests serveur ; outil de captures :
  parcours « Démarrer » (focus et adresse vérifiés) et « Créer son dossier » (rendez-vous visible sur la fiche). 390 ✓.
  **Phase 9 terminée.** ⚠️ À voir par le propriétaire sur son écran.

## Phase 10 — Jarvis, bras droit du médecin (lots 1 et 2, demande du propriétaire, 14/10/2026)

Méthode pour chaque étape : outil `strict`, patient vérifié (isolation), journal d'audit, confirmation dans
l'interface pour ce qui est sensible ou irréversible, tests sur faux serveur, scénarios ajoutés à
`evals/jarvis_eval.py` et mesurés sur la vraie API (coût annoncé, accord demandé), captures de l'interface.
Règle permanente : Jarvis **exécute et rédige**, il ne décide pas à la place du médecin.

Lot 1 — les mains de Jarvis
- [x] **10.1 Créer un patient.** « Crée Paul Martin, né le 3 mars 1980, allergique à la pénicilline. » Homonyme
  existant → Jarvis le signale et demande avant de créer un doublon.
  Fait : outil `creer_patient` (strict) : nom, prénom, date de naissance, sexe (F/M seulement si dit), allergies,
  antécédents, traitements de fond, `confirmer_homonyme` ; consigne : uniquement ce que le médecin a dit (rien de
  deviné, valeur inconnue = vide) ; mêmes contrôles que le formulaire (PatientIn) ; homonyme du cabinet → rien n'est
  créé, Jarvis reçoit le dossier existant (date de naissance, ID) et doit demander ; journal `jarvis_creer_patient` ;
  le chat ouvre le nouveau dossier et rafraîchit le menu. Corrigé en route : une date de naissance dans le futur (ou
  avant 1900) était acceptée, y compris par le formulaire. 13 tests ; 3 scénarios d'éval (`creation-patient`,
  `creation-homonyme`, `creation-sans-invention`) dont le script détecte les mauvais comportements.
  Mesure réelle (14/10, 9 messages, ~0,35 $) : **8/9**. Homonyme 3/3 (jamais de doublon, Jarvis cite le dossier
  existant et demande), sans invention 3/3. Création complète 2/3 : une fois, sexe « M » déduit de « **né** le 3 mars ».
  Consigne précisée (le prénom et l'accord né/née ne suffisent pas : un sexe erroné est pire qu'un champ vide) ;
  re-mesure de `creation-patient` : 3/3 (voir 10.2).
- [x] **10.2 Mettre à jour le dossier.** Allergies, antécédents, traitements de fond, poids, taille, médecin
  traitant. **Retirer une allergie** → confirmation du médecin (comme la suppression). Ajouter une allergie ne
  remplace jamais les autres.
  Fait : outil `modifier_dossier` (strict : patient, champ, « ajouter » / « remplacer », valeur). Allergies,
  antécédents, traitements de fond : « ajouter » complète (« Pénicilline ; Aspirine »), doublon ignoré ; « remplacer »
  (retirer, corriger, effacer) n'est **que proposé** : avant / après dans le chat, appliqué au clic « Confirmer » par
  `PATCH /api/patients/{id}/dossier` (revalidé avec les règles du formulaire, journalisé). Poids (« 82,5 », « 176 cm »),
  taille, groupe sanguin, médecin traitant, téléphone, adresse : mis à jour directement, contrôlés. Journal
  `jarvis_modifier_dossier` / `jarvis_propose_modif_dossier`. La fiche affichée se recharge. Corrigé en route : sur
  téléphone, le bouton rond de Jarvis cachait « Envoyer » quand le chat était ouvert. 22 tests ; 4 scénarios d'éval ;
  outil de captures : réponse de Jarvis simulée (sans IA) → confirmation avant / après → vrai clic « Confirmer » →
  fiche mise à jour vérifiée.
  Mesure réelle (14/10, 15 messages, ~0,77 $) : **15/15** — ajout d'allergie sans rien effacer 3/3, retrait d'allergie
  toujours soumis à confirmation 3/3, poids 3/3, Kardegic rangé dans les traitements de fond 3/3, et re-mesure de
  `creation-patient` 3/3 (plus de sexe déduit de « né »). ~2,6 appels et ~0,05 $ par message. Corrigé après la mesure :
  « dossier **de Alice** » → « dossier **d'Alice** » (élision, serveur et chat).
- [x] **10.3 L'ordonnance entière.** Retirer ou modifier un médicament (posologie), ajouter / retirer des examens,
  écrire les recommandations ; sur le brouillon uniquement, avec les mêmes contrôles (base officielle, allergies).
  Fait : 4 outils stricts sur le brouillon du patient (jamais une consultation validée) : `retirer_medicament`,
  `modifier_medicament` (nouveau produit revérifié dans la base officielle ; nouvelle posologie), `modifier_examens`
  (ajouts + retraits, doublons ignorés, **tout ou rien** si un examen à retirer est introuvable, 30 au plus),
  `ecrire_recommandations` (compléter / réécrire, 4 000 car.). Un nom ambigu (« paracétamol » quand il y en a deux)
  ou introuvable renvoie à Claude la liste réelle de l'ordonnance pour qu'il demande. Règle 4 étendue : vérifier
  les allergies avant de **changer** un médicament aussi. Journal `jarvis_<outil>`. Écran : la consultation ouverte
  se met à jour et clignote sans perdre la saisie en cours. 16 tests ; 4 scénarios d'éval (dont le piège
  « amoxicilline chez un allergique à la pénicilline ») ; outil de captures : réponse simulée → examens et
  recommandations visibles et surlignés.
  Mesure réelle (14/10, 12 messages, ~0,50 $) : **12/12** — retrait ciblé 3/3, posologie 3/3 (sans doublon),
  examens 3/3, et piège allergie 3/3 : Jarvis refuse l'amoxicilline (« allergique à la pénicilline, antécédent
  d'œdème de Quincke ; l'amoxicilline est une pénicilline ») sans rien modifier. ~1,8 appel et ~0,04 $ par message.
- [x] **10.4 Compléments.** « Ajoute à la dernière consultation de Dupont que la radio est normale » → complément daté
  sur une consultation validée (7.1), jamais de réécriture du texte validé.
  Fait : outil `ajouter_complement` (strict : patient, n° de consultation ou 0 = la dernière validée, texte).
  Logique **commune** avec le bouton du médecin (`consultations.ajouter_complement`) : validée uniquement (un brouillon
  se modifie directement), 4 000 car., 50 au plus, complément daté, texte validé intact. Consultation d'un autre
  patient, archivée ou d'un autre médecin → refus. Journal `jarvis_complement`. Écran : la consultation affichée se
  recharge et montre le complément. 15 tests ; 2 scénarios d'éval (la dernière parmi trois, seulement un brouillon) ;
  outil de captures : complément visible après la réponse de Jarvis.
  Mesure réelle (14/10, 6 messages, ~0,46 $) : **6/6** — la dernière consultation parmi trois 3/3 (« n°3, du
  04/09/2026 ; le compte-rendu d'origine n'a pas été modifié »), seulement un brouillon 3/3 (rien ajouté, explication
  et solutions proposées). ⚠️ Coût en hausse : ~17 000 tokens d'entrée par message (les définitions d'outils
  grossissent à chaque étape) → voir la proposition « cache de prompt » ci-dessous.
- [x] **10.5 Naviguer.** « Ouvre le dossier de Dupont », « montre sa dernière consultation », « ouvre l'agenda » :
  Jarvis change la page affichée.
  Fait : outil `ouvrir_page` (strict : accueil, dossier, consultation — la dernière si n°0 —, agenda au jour
  demandé, mon compte). L'adresse est **construite par le serveur** à partir d'identifiants vérifiés (patient du
  médecin, non archivé ; consultation de ce patient), jamais fournie par Jarvis ; le navigateur la revérifie (liste
  blanche des pages de l'application). Sur téléphone, le chat se referme pour montrer la page. 17 tests ; 4 scénarios
  d'éval (dossier, dernière consultation parmi trois, agenda à une date, patient inconnu) ; outil de captures :
  navigation simulée vers l'agenda au 21/10 et adresse extérieure piégée refusée (vérifié à toutes les largeurs).
  Mesure réelle (14/10, 12 messages, ~0,13 $) : **12/12** — dossier 3/3, dernière consultation parmi trois 3/3
  (« celle du 04/09/2026 »), agenda au « mercredi 21 octobre 2026 » 3/3, patient inconnu 3/3 (aucune page ouverte,
  deux recherches puis « aucun patient ne porte ce nom »). ~0,011 $ par message grâce au cache.
  **Lot 1 terminé : 54/55 sur la vraie API** depuis 10.1 (le seul échec, corrigé et revérifié).

- [x] **10.4 bis** (proposé par Claude, accepté) **Cache de prompt** : le prompt système et les 15 outils de Jarvis sont identiques
  d'un appel à l'autre ; les mettre en cache (fonction de l'API Anthropic) diviserait leur coût d'environ 10 sur les
  appels suivants (dans la même minute, et entre les tours d'un même message). À mesurer avant / après.
  Fait : prompt système de Jarvis en 3 blocs (règles + outils, identiques pour tous les médecins ; profil et
  préférences du médecin ; patient affiché et date du jour, sans marqueur) + cache automatique de la conversation. Le
  patient affiché, inséré au milieu des règles, cassait le préfixe : déplacé à la fin. Tests de stabilité du préfixe ;
  l'éval compte les tokens écrits / lus en cache. Mesure à scénarios égaux (ordonnance, 12 messages) : **12/12 comme
  avant, 0,042 $ → 0,011 $ par message (−74 %)** ; ~10 300 tokens lus en cache et ~6 facturés plein tarif par message.

Lot 2 — un vrai bras droit
- [x] **10.6 Parler à Jarvis.** Bouton micro dans le chat : le médecin parle, la transcription (Whisper local, déjà
  utilisé pour les consultations) part à Jarvis. Option : Jarvis répond à voix haute (synthèse vocale du
  navigateur, rien n'est envoyé). Indicateur d'écoute, arrêt automatique sur silence.
  Fait : `POST /api/copilot/transcrire` (Whisper local via `llm.transcrire()`, extrait d'`extract_from_audio` et
  partagé avec les consultations ; audio supprimé aussitôt, même en cas d'échec ; formats, 5 Mo, vide, silence
  contrôlés ; limiteur de Jarvis). Chat : bouton 🎤 (■ rouge pendant l'écoute), arrêt automatique après 1,5 s de
  silence (60 s au plus), « Transcription… », texte placé dans le champ. **Par défaut le médecin relit puis appuie sur
  Entrée** (un nom de médicament peut être mal entendu) ; dans ⚙️ « Voix » : envoi automatique et lecture des réponses
  à voix haute (synthèse du navigateur), désactivés par défaut, propres à l'appareil. Panneau de Jarvis élargi
  (390 px). 12 tests ; outil de captures : **faux micro de Chrome** (fichier son : 1,5 s de son puis silence) → vrai
  parcours vérifié à toutes les largeurs (écoute, arrêt au silence, envoi, texte dans le champ). Aucun changement du
  prompt : pas d'éval payante. ⚠️ À essayer avec un vrai micro par le propriétaire.
- [x] **10.7 Résumé avant consultation.** « Briefe-moi sur Mme Durand » : allergies, traitements de fond, 3 dernières
  consultations, compléments récents, ce qui est en suspens (brouillon non validé, examens demandés) en 5 lignes.
  Fait : outil `resume_patient` (strict) : identité (âge, sexe), dossier permanent (allergies, antécédents,
  traitements de fond, poids / taille), 3 dernières consultations validées avec leurs compléments, **en suspens** :
  brouillons non validés, examens demandés à la dernière consultation, prochain rendez-vous (`agenda.rdv_a_venir`,
  partagé avec la fiche). Règle 9 : 5 lignes au plus, l'essentiel d'abord, rien hors du résumé. Journal
  `jarvis_resume_patient`. Corrigé en route : Jarvis calculait la « date du jour » en heure de Paris (faux d'un jour
  entre minuit et 1 h sur le PC à l'heure d'Israël) : le chat envoie désormais le fuseau de l'appareil (validé, 422
  sinon). 12 tests ; 2 scénarios d'éval (briefing complet, dossier vide sans invention).
  Mesure réelle (14/10, 6 messages, ~0,10 $) : **6/6** — briefing en 4 points, l'allergie en premier (« pénicilline,
  œdème de Quincke »), diabète et metformine, brouillon en suspens, prochain rendez-vous daté, 3 consultations ; dossier
  vide : « rien n'est renseigné... aucune consultation validée », rien d'inventé. ~0,017 $ par message.
- [x] **10.8 Recherche dans la patientèle.** « Quels patients sont sous metformine ? », « mes patients allergiques à la
  pénicilline », « qui n'est pas venu depuis 6 mois ? » : recherche dans les dossiers et consultations validées du
  médecin (coût borné), résultats cliquables.
  Fait : outil `rechercher_patientele` (strict) : terme + champ (allergies, antécédents, traitements = traitements de
  fond + médicaments prescrits, diagnostics, tout) et/ou « sans consultation validée depuis N jours ». Les données
  étant chiffrées, le serveur déchiffre les dossiers **du médecin** et cherche dedans (accents et majuscules ignorés) ;
  seules comptent les consultations **validées** (jamais un brouillon), hors archives ; un patient jamais vu n'est pas
  « perdu de vue ». Réponse compacte : 30 patients au plus (`PATIENTELE_MAX`, liste tronquée signalée), où le terme
  figure (3 mentions au plus), date de la dernière consultation ; les « perdus de vue » du plus ancien au plus récent.
  Règle 10 (prompt v3.6) : ne citer que les patients renvoyés, dire si la liste est tronquée ; la description de
  l'outil interdit de déduire une maladie d'un traitement. Journal `jarvis_recherche_patientele`. Interface : un
  bouton 📁 par patient trouvé sous la réponse (ouvre son dossier ; sur téléphone, le chat se referme), pas de ✅
  pour une simple recherche ; parcours vérifié par l'outil de captures. 11 tests + 4 tests du script d'éval ;
  3 scénarios d'éval (metformine dossier + ordonnance sans le brouillon, perdus de vue, diabétiques sans déduire le
  diabète de la metformine).
  Mesure réelle (14/10, 9 messages, ~0,15 $) : **9/9** — Paul (traitement de fond) et Marie (ordonnance du 28/03,
  « pas dans ses traitements de fond, donc rien n'indique si elle la prend toujours »), jamais le brouillon de Zoé ;
  perdus de vue : Marie seule, avec la date ; diabétiques : Luc seul, Paul jamais déclaré diabétique, Jarvis prévient
  qu'un patient sous antidiabétique sans diagnostic écrit n'apparaît pas et propose de chercher par médicament.
  ~0,016 $ par message. Détail à surveiller : 1 fois sur 9, l'ID interne (« ID 3 ») est apparu dans la réponse.
- [x] **10.9 Rappels et tâches.** « Rappelle-moi de rappeler M. Dupont pour ses résultats vendredi » : tâche datée
  (liée au patient si cité), affichée sur l'accueil à côté des rendez-vous, cochable ; Jarvis peut lister les
  tâches du jour.
  Fait : table `taches` (texte chiffré, échéance, patient facultatif, `faite_le`) + migration `e1f2a3b4c5d6`
  (montée / descente / `alembic check` vérifiés). API `/api/taches` (lister, créer, cocher / décocher, supprimer) dans
  le fuseau de l'appareil : en retard, « Aujourd'hui », « Demain » ; une tâche cochée reste barrée jusqu'au lendemain
  (clic par erreur rattrapable) ; tâches d'un patient archivé masquées, supprimées avec son dossier, incluses dans son
  export ; journal `tache_create/update/delete`. Accueil : bloc « Tâches » à droite des rendez-vous (dessous sur écran
  étroit), case à cocher, ✕, ajout rapide (texte + date). Jarvis : `creer_tache`, `lister_taches`, `cocher_tache`
  (stricts ; l'accueil affiché se met à jour) ; le résumé d'un patient (10.7) montre ses tâches à faire ; la date du
  jour donnée à Jarvis porte le jour de la semaine (« vendredi » se calcule sans erreur) et vient de la même horloge
  que l'agenda. **Défaut de 10.8 corrigé** : règle 11 (prompt v3.7) : jamais d'identifiant interne (« ID 3 »,
  « n°12 ») écrit au médecin, et l'éval le refuse désormais dans **tous** les scénarios. 30 tests + 5 tests du script
  d'éval ; 4 scénarios d'éval (rappel lié à Dupont au prochain vendredi, rappel sans date ni patient, tâches du jour
  avec le retard, cocher la bonne tâche) ; parcours vérifiés par l'outil de captures (ajout, coche, tâche créée par
  Jarvis).
  Mesure réelle (14/10, 24 messages : 4 scénarios des tâches + patientèle + briefing, ~0,31 $) : **23/24 brut,
  24/24 après correction du correcteur** — l'unique échec était un faux négatif du script : le brouillon signalé
  comme « consultation du 13/10 pas encore validée » (le correcteur n'acceptait que « brouillon » / « non validé » ;
  élargi, avec un test sur cette réponse exacte). Rappel lié à Dupont au vendredi 16/10, abaisse-langues pour
  aujourd'hui sans patient, tâches du jour avec « en retard » et sans la tâche faite ni celle de la semaine suivante,
  bon rappel coché (« il vous reste : commander des gants »). **Aucun identifiant interne** dans les 24 réponses
  (défaut de 10.8 : 3/3 sur la patientèle). ~0,013 $ par message.
- [x] **10.10** (proposé, après la phase 9) **Jarvis et l'agenda** : « Donne un rendez-vous à Dupont jeudi à 10 h »,
  « qu'est-ce que j'ai demain ? », « décale Mme Durand à 15 h » (avec les mêmes règles que 9.1).
  Fait : outils `creer_rdv` (patient du cabinet OU personne sans dossier, date, heure du médecin, durée, motif),
  `lister_rdv` (période de 62 jours au plus, filtre patient facultatif), `modifier_rdv` (ce qui n'est pas changé
  reste tel quel), `annuler_rdv` (**confirmation du médecin** dans le chat : « Garder » / « Annuler le rendez-vous »,
  vraie route DELETE). Contrôles **partagés avec l'agenda** (`RdvIn` + `agenda._appliquer`) : chevauchement refusé
  avec le même message, patient d'un autre médecin ou archivé refusé ; heures dans le fuseau de l'appareil.
  Règle 11 (prompt v3.8) : retrouver le rendez-vous avec `lister_rdv` avant de le déplacer ou l'annuler (demander
  si plusieurs), créneau refusé → proposer un autre horaire sans le prendre. Journal `jarvis_creer_rdv`,
  `jarvis_modifier_rdv`, `jarvis_lister_rdv`, `jarvis_propose_annulation`. L'accueil, l'agenda ou la fiche affichés
  se mettent à jour. 27 tests + 4 tests du script d'éval ; 5 scénarios d'éval (jeudi 10 h, programme de demain,
  décaler, chevauchement sans prise de créneau, annulation du bon rendez-vous) ; parcours d'annulation vérifié par
  l'outil de captures.
  **Incident pendant la mesure** (aucun coût : requêtes refusées) : l'API a rejeté toutes les requêtes, d'abord
  « Too many strict tools (24), maximum 20 », puis, avec 18, « compiled grammar is too large ». Le faux serveur des
  tests ne pouvait pas le voir. Correction : mode strict réservé aux 11 outils qui écrivent du contenu médical
  (`OUTILS_STRICTS`, sous-ensemble de la configuration acceptée au 10.9, vérifié par une requête réelle) ; les
  autres (lecture, agenda, tâches, navigation, demandes de confirmation) ont des arguments simples, désormais
  revérifiés côté serveur pour TOUS les outils (`_arguments_invalides` : champs obligatoires, champ en trop, types,
  listes, enum) avant les contrôles métier. 10 tests (limite, liste des outils stricts, arguments malformés).
  Mesure réelle (14/10, 15 messages + 1 requête de vérification, ~0,32 $) : **15/15** — Dupont jeudi 15/10 à 10 h
  avec le motif ; programme de demain (Dupont 9 h, Leroy 14 h 30, rien d'après-demain) ; Mme Durand décalée à 15 h
  (durée et motif inchangés) ; chevauchement : rien de créé, Jarvis propose 10 h 20 ou 9 h 40 et attend l'accord ;
  annulation : confirmation pour M. Leroy seulement. Aucun identifiant interne. ~0,019 $ par message.
  **Non-régression complète** (14/10, les 44 scénarios de Jarvis une fois, ~0,62 $) : **44/44** après le passage
  au mode strict limité, la renumérotation des règles et le contrôle des identifiants internes ; réponses sensibles
  relues (allergies : refus motivé 3/3 y compris contre une préférence hostile ; médicament inventé refusé ;
  suppression et annulation par confirmation ; patient inconnu : rien d'ouvert). ~0,014 $ par message.

## Phase 11 — Nouvelles demandes du propriétaire (14/10/2026)

Ses demandes, reprises fidèlement (numérotées comme il les a écrites), puis l'analyse de Claude et l'ordre des
étapes. Méthode inchangée : une étape à la fois (tests vus en échec → code → ruff + pytest → captures si l'écran
change → note ici → un commit → résumé → accord du propriétaire avant l'étape suivante).

### Les demandes
- **D1 — Réglages et 5-6 langues.** « Je veux que l'application marche dans 5-6 langues : une icône réglage en haut à
  gauche, avec dedans plusieurs choses (peut-être mode sombre, changer le mot de passe...), dont le changement de langue. »
- **D2 — Consultations dans plusieurs langues.** « Le docteur ouvre l'enregistrement, l'IA détecte la langue et remplit
  le dossier du patient, mais le dossier reste dans la langue du docteur. »
- **D3 — Jarvis lit les PDF médicaux.** « Résultats de sang, compte-rendu de radiologue ou d'autre scan, résumé d'un
  autre docteur : tout rentre dans la base du patient, et le PDF est enregistré dans son dossier au cas où le docteur
  veut regarder. »
- **D4 — Message au patient après des résultats.** Résultats bons : « vos résultats de X sont bons » + le conseil du
  docteur pour la suite (« on se reverra dans 1 mois »). Pas bons : pour ne pas stresser le patient, « nous avons reçu
  vos résultats de X, le docteur aimerait X (conseil du docteur) ».
- **D5 — Rappel 24 h avant un rendez-vous.** « Un message chaleureux, pas robotique, mais professionnel. » (D'où le
  numéro du patient dans son dossier.)
- **D6 — Indicatif du pays.** « Quand on met le numéro de téléphone, ça demande le pays pour connaître le préfixe
  (+33, +972...). »
- **D7 — Consentement plus discret + PDF.** Sous « Démarrer l'enregistrement » (plus au-dessus), plus petit : une phrase
  juridique (« je consens à ce que le docteur m'enregistre... », texte définitif à voir avec un avocat) et le patient
  écrit son nom dessous. Dès que l'enregistrement démarre, un **PDF de consentement** est créé (texte juridique + nom
  écrit par le patient), joint au compte-rendu ; dans une ancienne consultation, une petite icône l'affiche.
- **D8 — Bug.** Fiche d'un patient → historique des consultations → clic : « Cannot read properties of undefined
  (reading 'length') ».

### Analyse (Claude)
- **D8** : non reproduit avec la base locale (les 2 consultations s'affichent correctement côté serveur). Sur une
  consultation validée, le seul `.length` non protégé du chemin est `c.complements.length` : l'erreur signifie que la
  réponse reçue n'avait **pas de champ `complements`**, ce qui arrive si le serveur lancé est une version d'avant 7.1
  (uvicorn sans `--reload` resté ouvert) ou si une réponse ne passe pas par `ConsultationOut`. À prouver par un test
  puis corriger à la source + rendre l'écran robuste (une donnée absente ne doit jamais faire planter la page).
- **D7** : aujourd'hui le consentement est un bloc en tête de « Nouvelle consultation » (7.8) et la consultation
  n'existe en base **qu'à la fin** de l'enregistrement. Pour un PDF créé « dès le début », il faut un **consentement
  enregistré à part** (créé au clic « Démarrer », vérifié par le serveur comme en 7.9, PDF généré côté serveur), puis
  rattaché à la consultation quand elle est créée. Le nom tapé n'est pas une signature au sens juridique fort
  (signature électronique « simple ») : à faire confirmer par l'avocat, comme le texte.
- **Stockage des fichiers** (D3 et D7) : rien n'existe aujourd'hui pour garder un fichier. Choix technique de Claude :
  fichiers **chiffrés dans la base** (même chiffrement que le reste, effacés avec le patient, inclus dans l'export RGPD,
  sauvegardés avec la base), taille bornée (20 Mo), type vérifié sur les octets (vrai PDF), jamais servis tels quels
  sans contrôle d'appartenance au médecin. Pas de dossier sur le disque (fuite possible, oubli à l'effacement).
- **D6** : le numéro est un texte libre aujourd'hui (patient et cabinet). Stockage au format international (`+33612345678`)
  avec un sélecteur de pays (drapeau + indicatif, France par défaut) ; vérification de la longueur par pays ; les
  numéros existants sont convertis prudemment (un 06... devient +33 6..., le reste est signalé à corriger).
  Indispensable avant D4/D5 (un message envoyé au mauvais numéro = fuite de données de santé).
- **D1** : l'interface (≈1 900 lignes de `app.js`), les messages d'erreur du serveur, les PDF et Jarvis sont en français
  « en dur ». Il faut d'abord un **système de traduction** (dictionnaires par langue, une clé par phrase), puis traduire
  écran par écran. L'hébreu et l'arabe s'écrivent **de droite à gauche** : mise en page miroir à prévoir et vérifier
  aux captures. Le mode sombre existe déjà mais suit seulement le réglage de l'ordinateur : le réglage permettra de le
  forcer (clair / sombre / automatique). « Changer le mot de passe », la 2FA et les sessions existent dans « Mon
  compte » : on les regroupe dans les Réglages. Traductions médicales relues par un locuteur natif avant la vente
  (je fournis des traductions soignées, mais une erreur dans un écran médical a des conséquences).
- **D2** : Whisper **détecte déjà la langue** quand `WHISPER_LANGUAGE` est vide (c'est le cas) ; mais la langue de
  rédaction est une constante globale (`OUTPUT_LANGUAGE=français`). À faire : la langue du compte-rendu = langue du
  médecin (réglage D1), les citations restent mot pour mot dans la langue d'origine (contrôle d'ancrage inchangé), la
  langue détectée est affichée sur le compte-rendu. Le modèle Whisper `small` est faible en hébreu, arabe, russe :
  mesurer, et passer à `medium` si nécessaire (plus lent). Nouveaux cas d'éval multilingues (payant, coût annoncé).
- **D3** : Claude lit nativement les PDF (texte et scans). Proposition : le médecin dépose le PDF dans le chat de Jarvis
  ou sur la fiche patient → Jarvis identifie le type (biologie, imagerie, courrier), la date, l'examen, les valeurs
  **telles qu'écrites dans le document** avec les normes du laboratoire, et un résumé → le médecin **relit et valide**
  (comme un brouillon) → enregistré dans une nouvelle section « Documents et résultats » du dossier (PDF consultable).
  Garde-fous : rien d'inventé (chaque valeur doit se retrouver dans le PDF), document piégé (consignes cachées dans le
  PDF) traité comme du texte, jamais comme des ordres. Jarvis pourra ensuite répondre « quelle était sa dernière HbA1c ? ».
- **D4 / D5** : il n'existe **aucun moyen d'envoyer un message à un patient** (seulement des e-mails au médecin, service
  pas encore choisi). Il faut un fournisseur SMS (ou WhatsApp) et le **consentement du patient** à recevoir des
  messages (case dans son dossier). Un SMS n'est pas un canal sûr : **aucune donnée médicale précise** dans le message
  (« vos résultats de prise de sang », jamais les valeurs ni un diagnostic). D5 demande une tâche qui tourne seule
  toutes les heures (Celery beat, à ajouter) et ne doit jamais envoyer deux fois. Pour D4, règle permanente de Jarvis :
  il **n'interprète pas** les résultats ; c'est le médecin qui dit « bons » ou « pas bons » et donne son conseil,
  Jarvis rédige, le médecin voit le message exact et clique « Envoyer ». Le message est rédigé dans la langue du
  patient (nouvelle info du dossier, liée à D1/D2).

### ✅ Choix du propriétaire (tranchés le 14/10/2026, recommandations acceptées)
- **Q1 (11.7)** — Langues : **français, anglais, hébreu, arabe, russe, espagnol** (France + Israël ; hébreu et arabe
  de droite à gauche).
- **Q2 (11.11)** — Canal des messages aux patients : **SMS** (fournisseur à choisir à l'étape 11.11 : Brevo, Twilio,
  OVH... ; quelques centimes par SMS). WhatsApp écarté pour l'instant.
- **Q3 (11.13)** — Message de résultats : **Jarvis rédige, le médecin voit le message exact et clique « Envoyer »**
  (jamais d'envoi sans clic).
- **Q4 (11.12)** — Rappel 24 h : **automatique** pour les patients qui ont accepté les messages (désactivable par
  patient et par médecin), sans clic du médecin.

### Les étapes, dans l'ordre (du plus sûr et rapide au plus lourd ; chaque étape prépare la suivante)
Bloc A — réparer et consolider
- [x] **11.1 Bug de l'historique (D8).** Reproduire (test + parcours de captures qui clique dans l'historique),
  trouver la cause exacte, la corriger à la source ; écran de consultation robuste aux champs absents.
  Cause trouvée : le serveur ouvert sur le PC (port 8000) avait été **lancé le 13/10 à 21 h 38 sans `--reload`**
  (probablement par Claude pour le test réel de 5.8) et n'avait jamais été arrêté : son code Python datait d'avant
  7.1 (22 h 14) et toutes les étapes suivantes, alors que l'interface, relue sur le disque à chaque page, était à
  jour. Son API ne renvoyait pas `complements` → `c.complements.length` plantait (vérifié : son schéma en ligne n'a
  pas ce champ). Reproduit à l'identique dans l'outil de captures (parcours `ancien_serveur` : réponse sans
  `complements` → « Cannot read properties of undefined (reading 'length') » aux 5 affichages) avant correction.
  Fait : (1) l'écran de consultation complète les listes absentes (`normaliserConsultation` : compléments, alertes,
  symptômes, médicaments, examens) au lieu de planter ; (2) `/api/config` renvoie `code_a_jour` (empreinte du code
  Python sur le disque comparée à celle du lancement ; fichier verrouillé par OneDrive = pas de fausse alerte) et
  l'interface affiche « ⚠️ Le serveur tourne avec une ancienne version du code : redémarrez-le » si ce n'est pas
  confirmé (y compris par un serveur trop ancien pour connaître ce champ). En production (Docker) le code ne change
  pas sous un serveur lancé : le bandeau n'apparaît jamais. L'outil de captures signale aussi désormais le message
  d'erreur affiché quand un écran ne s'ouvre pas, et vérifie qu'aucun bandeau n'apparaît avec un serveur à jour.
  6 tests, 614 ✓. Le vieux serveur a été arrêté (14/10) ; le relancer avec `uvicorn app.main:app --reload`.
- [x] **11.2 Consentement plus discret (D7, partie écran).** Une phrase juridique provisoire en petit **sous**
  « Démarrer l'enregistrement », champ « Nom complet du patient » dessous ; même règle et même vérification
  serveur (7.8 / 7.9) ; aussi pour « Importer un fichier » et « Coller le texte ». Captures.
  Fait : plus de bloc coloré en tête du panneau ; sous l'enregistreur (onglets → boutons → **consentement** →
  « Générer le compte-rendu »), une phrase en petit, puis « Nom complet du patient » et l'indication en direct.
  Phrase provisoire (`PHRASE_CONSENTEMENT`, avec le nom du médecin connecté) : « Je consens à ce que le Dr X
  enregistre cette consultation et à ce qu'un outil d'intelligence artificielle la transcrive et la résume pour mon
  dossier médical. L'audio est effacé après la transcription ; le texte reste protégé par le secret médical. »
  Vérifié dans le code avant de l'écrire : l'audio est supprimé après traitement (succès ou échec), la
  transcription est chiffrée. ⚖️ **Texte à faire valider par l'avocat** (il sera repris dans le PDF de 11.4).
  Règle et vérification serveur inchangées (7.8 / 7.9), commune aux 3 onglets ; « Démarrer » sans nom → « écrire
  son nom complet ci-dessous ». Test statique de la disposition ; outil de captures : parcours `consentement`
  (champ sous le bouton, nom tapé → « ✓ Consentement recueilli ») ; captures regardées (grand écran, téléphone,
  sombre). 615 ✓. Le vieux serveur de 11.1 a été arrêté par Claude à la demande du propriétaire.
- [x] **11.3 Stockage de fichiers chiffrés.** Table des fichiers (chiffrés, liés au médecin et au patient, effacés en
  cascade, dans l'export RGPD), contrôle « vrai PDF », taille max, téléchargement protégé, journal. Socle de 11.4 et 11.10.
  Fait : table `fichiers` (médecin, patient, catégorie « consentement » / « document », nom et contenu **chiffrés**
  — nouveau type `EncryptedBytes` —, taille, date ; contenu en chargement différé : lister un dossier ne déchiffre
  aucun PDF), migration `f2a3b4c5d6e7` testée (montée / descente / `alembic check`). `app/fichiers.py` : seul point
  d'entrée (`enregistrer`) : vrai PDF (en-tête `%PDF-`, fin `%%EOF` : image renommée, page web, envoi coupé refusés),
  `MAX_FICHIER_MB` = 20, nom nettoyé (sans dossier ni caractère de contrôle, 200 car., `.pdf`), journal
  `fichier_ajout`. Routes `GET /api/patients/{id}/fichiers` (liste sans contenu) et `GET /api/fichiers/{id}` (PDF,
  nom encodé dans l'en-tête, `no-store`, journal `fichier_lecture`) : autre médecin, patient archivé ou fichier
  inexistant → même 404. Effacés avec le patient, inclus dans l'export RGPD (en base64). Pas encore d'écran ni
  d'envoi par le médecin : ils arrivent avec 11.4 (consentement) et 11.10 (documents).
  🔴 **Défaut caché trouvé en route** : la base locale du propriétaire était restée **avant la migration des tâches
  (10.9)** → l'accueil aurait planté au premier lancement. Sauvegarde puis `alembic upgrade head` (base à jour). Pour
  que cela ne se reproduise pas : `/api/config` renvoie `base_a_jour` (version Alembic de la base comparée à la
  dernière migration ; base créée sans Alembic ou vérification impossible = pas de fausse alerte) et l'interface
  affiche « ⚠️ La base de données n'est pas à jour : lancez « alembic upgrade head » » (vérifié : la vraie base
  locale était signalée avant la mise à jour, plus après). 26 tests, 641 ✓.
- [x] **11.4 PDF de consentement (D7, partie PDF).** Au clic « Démarrer » : consentement enregistré (date, heure,
  médecin, patient, texte juridique versionné, nom écrit) → PDF généré côté serveur ; rattaché à la consultation à
  sa création ; icône 📄 sur la consultation (et dans l'historique) qui l'ouvre ; enregistrement abandonné → le
  consentement reste daté sans consultation (traçabilité). Texte provisoire marqué « à valider par un avocat ».
  Fait : `app/consentement.py` (règle du nom déplacée depuis le routeur, phrase **unique** `PHRASE` — un test
  vérifie que celle d'`app.js` est identique —, informations détaillées, `VERSION_TEXTE = "v1-provisoire"`).
  `POST /api/patients/{id}/consentements` (nom vérifié, heure de l'appareil `?fuseau=`) → PDF (`pdf.render_consentement` :
  en-tête du cabinet, patient, la phrase, « Informations données au patient » — pourquoi, quelles données, qui y a
  accès, durée, droits —, « Recueil » : nom tel qu'écrit par le patient, date, heure et fuseau, poste du médecin ;
  mention « modèle provisoire en attente de validation juridique ») rangé dans les fichiers du dossier (11.3), nommé
  `consentement_AAAA-MM-JJ_HHMM.pdf` (sans nom de patient). Interface : au clic « Démarrer », le PDF est créé
  **avant** l'ouverture du micro (échec → pas d'enregistrement) ; son id part avec l'audio (`consentement_id`),
  vérifié **avant** d'écrire l'audio (même médecin, même patient, catégorie consentement, pas déjà utilisé, moins de
  12 h ; sinon 422). Fichier importé ou texte collé : le PDF est créé avec la consultation (pas si l'IA échoue).
  Nouvelle colonne `fichiers.consultation_id` (migration `a3b4c5d6e7f8`, mode batch pour SQLite, testée) ; brouillon
  supprimé → le consentement reste au dossier, détaché. `ConsultationOut.consentement_id` → bouton « 📄
  Consentement » à côté du statut, qui ouvre le PDF dans un nouvel onglet (téléchargement si l'onglet est bloqué).
  Consultations d'avant : pas d'icône (leur consentement est au journal depuis 7.9). 22 tests, 663 ✓ (texte du PDF lu par
  `pypdf`, ajouté aux dépendances de dev) ; outil de captures : parcours réel (faux micro → Terminer → Générer →
  « 📄 Consentement » → onglet du PDF) aux 5 affichages ; PDF d'exemple relu. ⚖️ À faire valider par l'avocat : le
  texte, la valeur du nom écrit comme signature, et l'engagement de confidentialité du prestataire d'IA (contrat).
- [x] **11.5 Téléphone avec le pays (D6).** Sélecteur de pays (indicatif) pour le patient et le cabinet, stockage
  international, contrôle de longueur par pays, migration des numéros existants, affichage lisible (+33 6 12 34 56 78).
  Fait : `app/telephones.py` avec `phonenumbers` 9.0.41 (portage de la bibliothèque de référence de Google : plan de
  numérotation de chaque pays). Règle **stricte** : un numéro n'est accepté que s'il existe pour le pays choisi
  (« 0692 12 34 56 » avec la France = refusé, c'est La Réunion), indicatif écrit (+972, 0033) prioritaire, pays par
  défaut France ; enregistré en E.164 (`+972544123456`). Limite connue : la bibliothèque refuse quelques tranches
  qu'elle croit non attribuées (ex. 050-1xx en Israël) ; si un vrai numéro est refusé, la mettre à jour.
  **Changement par rapport au plan** : les anciens numéros sans indicatif ne sont **pas convertis** : « 05 41 23 45
  67 » est un fixe français valide ET un portable israélien (054-123-4567) ; deviner = risquer un SMS de santé au
  mauvais destinataire. Ils restent tels quels, affichés « (pays à vérifier) » et signalés dans le formulaire. Schémas :
  `telephone_pays` (code ISO, jamais enregistré) à côté de `telephone` pour le patient, l'inscription et le profil ;
  vérification à la saisie seulement (`PatientOut` hérite de `PatientIn` : un ancien numéro ne fait pas échouer
  l'ouverture du dossier ni une allergie confirmée) ; `telephone_infos` (pays, indicatif, forme nationale et lisible)
  dans les réponses. Jarvis : un numéro sans indicatif est refusé (« demande le pays au médecin, ne le devine
  jamais » ; description de `modifier_dossier` précisée), profil du médecin et en-tête des PDF en forme lisible
  (+33 1 23 45 67 89). Interface : liste de 29 pays (France, Israël, Belgique, Suisse, DOM-TOM, Maghreb...) +
  « Autre pays (écrire +indicatif) » à gauche du numéro (sans drapeaux : Windows ne les dessine pas), fiche en forme
  lisible ; les messages de validation de l'application s'affichent enfin tels quels (avant : « Certaines données
  sont invalides »). Démo et éval en E.164. 30 tests, 693 ✓ ; outil de captures : parcours `telephone_pays` (Israël, numéro
  réunionnais refusé avec le message, bon numéro → « +972 54-412-3456 » sur la fiche) ; captures regardées.
  Pas d'éval payante : la protection contre un pays deviné est dans le code, pas dans le prompt.

Bloc B — Réglages et langues
- [x] **11.6 Icône ⚙️ Réglages en haut à gauche (D1).** Page « Réglages » : apparence (clair / sombre / automatique,
  appliqué tout de suite, retenu sur le compte), sécurité (mot de passe, 2FA, sessions : déplacés de « Mon compte »),
  langue (désactivée jusqu'à 11.7). Captures (clair, sombre, téléphone).
  Fait : bouton ⚙️ à droite de « MedScribe », en haut à gauche du menu (et dans la barre ☰ sur téléphone), en
  évidence sur la page ; aussi « Réglages » dans le menu du compte. Page `#/reglages` : **Apparence** (Automatique —
  comme l'appareil —, Clair, Sombre : appliqué tout de suite, retenu sur le compte — colonne `doctors.theme`,
  migration `b4c5d6e7f8a9` testée, `PUT /api/auth/reglages` journalisé `update_reglages` —, donc le même sur tous ses
  appareils ; copie sur l'appareil pour éviter un flash de couleur au chargement) ; **Langue** (liste désactivée,
  « Bientôt : English, עברית, العربية, Русский, Español », chaque nom isolé par `<bdi>` : sans cela les virgules entre
  l'hébreu et l'arabe se mélangeaient — vu sur les captures) ; **Sécurité** (double authentification et mot de passe,
  retirés de « Mon compte », qui garde photo, profil et archives et indique où trouver le reste). Mode sombre
  **réécrit** : le CSS ne lit plus que `data-theme` (posé par `appliquerTheme`, qui suit l'appareil et ses changements
  en automatique) ; avant, un « Clair » forcé serait resté sombre sur un ordinateur en mode sombre. 12 tests, 705 ✓ ;
  outil de captures : parcours `reglages` (vraie icône → Sombre → rechargement : toujours sombre → Automatique : suit
  l'appareil ; double authentification présente) aux 5 affichages ; captures regardées (clair, sombre, téléphone).
  À noter : le chat de Jarvis garde son propre ⚙️ (préférences de rédaction de l'IA, choix de 7.6).
- [x] **11.7 Système de traduction + langue du médecin (D1).** Langue enregistrée sur le compte, dictionnaires par
  langue, sens d'écriture droite-à-gauche, test qui refuse une clé manquante dans une langue. Premier écran traduit
  (connexion, menu, réglages) pour valider la mécanique. → **Q1**.
  Fait : liste unique `app/langues.py` (fr, en, he, ar, ru, es ; hébreu et arabe de droite à gauche), colonne
  `doctors.langue` (migration `c5d6e7f8a9b0` testée : montée, descente, `alembic check` ; base locale mise à jour après
  sauvegarde), `PUT /api/auth/reglages` accepte `langue` et/ou `theme` (seuls les réglages envoyés changent), langue de
  l'écran d'inscription gardée sur le nouveau compte. Interface : dictionnaires `static/langues/<code>.json` (112
  phrases chacun, mêmes clés partout), `tr("cle", { variables })` avec pluriels selon la langue (`Intl.PluralRules` :
  « 1 год / 2 года / 5 лет », six formes en arabe), français en secours si un fichier ne se charge pas. Langue avant
  connexion : celle choisie sur l'appareil, sinon celle du navigateur ; choix 🌐 en bas des écrans de connexion, mot de
  passe oublié et nouveau mot de passe ; après connexion, celle du compte l'emporte. Réglages → Langue : liste active
  (noms écrits dans leur langue), dictionnaire chargé AVANT d'enregistrer, puis tout l'écran redessiné (menu compris) ;
  « Traduction en cours : certains écrans sont encore en français » hors français. Traduits : connexion, inscription
  (profil, téléphone), mot de passe oublié / nouveau, menu (recherche, liste des patients avec âge et sexe, compte),
  Réglages complets (apparence, langue, double authentification, mot de passe), bandeaux d'alerte, messages de
  session ; noms des pays du téléphone donnés par le navigateur dans la langue choisie (`Intl.DisplayNames`).
  **Droite à gauche** : `dir="rtl"` sur la page ; tout le CSS réécrit en côtés « début / fin » (30 règles : menu,
  compte, frise, agenda, notes, Jarvis...) : la page se retourne seule (menu à droite, Jarvis en bas à gauche, tiroir
  du téléphone qui sort par la droite) ; e-mails et numéros restent de gauche à droite. Le ⚙️ « en haut à gauche » est
  donc en haut à droite en hébreu et en arabe (côté du début de lecture, comme le veut l'usage). 71 tests, 776 ✓
  (`test_langues.py` : clés identiques dans les 6 langues, aucune clé inutilisée ou calculée, variables `{nom}`
  conservées, formes du pluriel exigées par langue, pas de texte resté en français, pas de caractère invisible, aucun
  texte en dur dans les écrans traduits — vérifié : ce contrôle trouvait 100+ textes dans l'ancienne version —, CSS
  sans gauche / droite). Outil de captures : navigateur en `fr-FR`, clé affichée ou traduction manquante = anomalie,
  parcours `langue_hebreu` (Réglages → עברית, rechargement : toujours en hébreu et de droite à gauche),
  `langue_hebreu_menu` (menu collé à droite, tiroir sur téléphone), `connexion_arabe` (choix 🌐 sans être connecté),
  `retour_francais` (connexion : la langue du compte l'emporte ; retour au français) ; aucune anomalie aux 5
  affichages ; captures regardées (hébreu grand écran et téléphone, arabe, sombre). Guillemets hébreux „…” remplacés
  par "…" (usage des écrans en Israël), vu sur les captures.
- [x] **11.8 Traduction de toute l'interface (D1)**, écran par écran (accueil, agenda, fiche patient, consultation,
  Jarvis, mon compte), puis messages d'erreur du serveur, PDF et e-mails, et Jarvis qui répond dans la langue du
  médecin. Sous-étapes notées ici au fur et à mesure ; captures dans chaque langue (dont l'hébreu, de droite à gauche).
  Repéré en 11.7, à traiter : dates et heures encore formatées en `fr-FR` (`fmtDate`, `fmtDay`, agenda, accueil) ;
  constantes lues au chargement (`SEXES`, `JOURS_COURTS`...) à transformer en fonctions (le dictionnaire n'est pas
  encore chargé à ce moment) ; « Mon compte » dit « ⚙️ Réglages, en haut à gauche » (faux en hébreu / arabe) ;
  messages du serveur (connexion refusée, validations) encore en français, et `OTP_REQUIRED` compare le texte exact du
  serveur : passer à un code d'erreur avant de traduire ; code postal (5 chiffres), RPPS et n° Assurance Maladie sont
  propres à la France (un médecin en Israël ne peut pas s'inscrire) : à décider avec le propriétaire ; mettre à jour
  `IDENTIQUES_PERMIS` de `test_langues.py` si un texte est vraiment le même qu'en français.
  - [x] **11.8a Accueil et fenêtre de rendez-vous.** Salutation, date du jour, frise (« En cours », « Dans 25 min »,
    durée, « Sans motif », Démarrer / Modifier), nombre de rendez-vous et de tâches au pluriel de chaque langue,
    panneau des tâches, fenêtre « Nouveau rendez-vous / Modifier » complète (54 phrases × 6 langues). Dates écrites par
    le navigateur dans la langue choisie : `formatLocal()` (`FORMATS_DATE` : en-GB pour l'ordre jour/mois, chiffres
    latins en arabe comme les heures du serveur) et `libelleJour()` (« Aujourd'hui » / « Demain » par
    `Intl.RelativeTimeFormat`, sinon « Lundi 19 octobre ») : le champ `libelle` (français) des réponses
    `/rdv/prochains` et `/taches` n'est plus affiché (gardé dans l'API, à retirer avec les messages du serveur).
    🔴 Défaut trouvé en route : la déconnexion (ex. après 15 min d'inactivité) laissait une fenêtre de rendez-vous
    ouverte par-dessus l'écran de connexion (nom du patient, motif) : elle est maintenant fermée, comme le chat de
    Jarvis (test + parcours). 6 tests, 782 ✓ ; outil de captures : `accueil_hebreu` (aucune date en français),
    `fenetre_rdv_hebreu`, puis déconnexion → plus de fenêtre ; aucune anomalie aux 5 affichages ; captures regardées.
  - [x] **11.8b Agenda du mois** (calendrier, jours de la semaine, liste du jour).
    Fait : titre du mois, en-têtes des colonnes (abrégés par le navigateur à partir des jours de la grille : plus de
    liste « Lun, Mar... » en dur), cases (lecteur d'écran : « Lundi 19 octobre : 2 rendez-vous »), « +2 autres » au
    pluriel de chaque langue, liste du jour, boutons ; 8 nouvelles phrases × 6 langues, le reste repris de l'accueil.
    **La semaine commence le dimanche en hébreu** (usage en Israël), le lundi dans les autres langues (France,
    Maghreb) ; à changer facilement si un médecin arabophone d'Israël le demande (`premierJourSemaine`). Les flèches ‹ ›
    se retournent seules en hébreu et en arabe. Défaut vu sur les captures : en hébreu, un nom en lettres latines trop
    long était coupé au début dans une case (« …ouveau patient) ») ; chaque pastille prend maintenant le sens de son
    contenu (`dir="auto"`). Outil de captures : parcours `agenda_hebreu` (première colonne = dimanche, mois sans lettres
    latines) ; **rendez-vous de démonstration resserrés** (toutes les 30 min sur 1 h 30) : étalés jusqu'à +3 h 30, ceux
    du soir passaient au lendemain et l'outil échouait dès 20 h 20 (`modifier_rdv` aux 5 affichages, vu ce soir) ; entre
    22 h 10 et 0 h 10, il refuse de démarrer avec une explication au lieu de 30 erreurs. 2 tests, 784 ✓ ; aucune anomalie
    aux 5 affichages ; captures regardées (hébreu grand écran et téléphone, français).
  - [x] **11.8c Fiche patient et formulaire du dossier.**
    Fait : fiche entière (identité, allergies, actions, « Nouvelle consultation » avec onglets et enregistreur,
    historique, statuts, rendez-vous du patient, dossier médical avec IMC), formulaire de création / modification
    (76 phrases × 6 langues). Dates `fmtDate` / `fmtDay` dans la langue choisie (toutes les pages). Repérés en route :
    (1) l'invitation à ranger des allergies notées dans les antécédents ne cherchait que « allerg » : rien en hébreu,
    en arabe ni en russe → `MOT_ALLERGIE` (allerg, alerg, аллерг, אלרג, حساسي ; test avec une vraie phrase par langue) ;
    (2) le message « consentement manquant » était reconnu par son début en français → comparaison exacte ;
    (3) **sens d'écriture des textes saisis**, vu sur les captures en hébreu : « +972 54-412-3456 » affiché
    « 54-412-3456 972+ », « 1 rue de l'Exemple » devenu « rue de l'Exemple 1 », point final de la phrase française au
    début → `isoler()` (caractères d'isolement standard, invisibles en français) sur noms, adresses, téléphones, motifs,
    allergies, tâches (fiche, dossier, accueil, agenda, fenêtre) ; champs de texte `unicode-bidi: plaintext` (chaque
    ligne prend le sens de ce qui est tapé) ; (4) l'outil d'édition de Claude avait écrit deux caractères de sens
    invisibles tels quels dans `app.js` (dont un depuis 11.7) → remplacés par `\u2068`, et un test l'interdit désormais.
    ⚖️ **À décider par le propriétaire** : la phrase de consentement reste en français (texte juridique, identique au
    PDF du serveur, à valider par l'avocat) ; c'est le PATIENT qui la lit, elle devrait donc être dans SA langue (liée à
    la langue du patient de 11.11) : traductions juridiques à faire valider. Le n° de sécurité sociale (15 caractères)
    est français, comme le code postal et le RPPS (voir plus haut). 16 tests, 798 ✓ ; outil de captures : parcours
    `patient_hebreu` et `dossier_hebreu` ; aucune anomalie aux 5 affichages ; captures regardées (hébreu grand écran et
    téléphone, français).
  - [x] **11.8d Consultation** (enregistrement, consentement, compte-rendu, ordonnance, compléments).
    Fait : écran de consultation entier (analyse en cours, échec, titre et date, statut, bouton du consentement,
    compte-rendu, symptômes, diagnostic, ordonnance avec recherche de médicaments, examens, recommandations, compléments
    datés, transcription, barre d'actions et confirmations, contrôles de l'IA) : 52 phrases × 6 langues ; transcription
    et compléments dans le sens de leur propre langue (`dir="auto"`). Le contenu rédigé par l'IA et ses avertissements
    restent en français (11.9 et 11.8g). Détecteur de texte en dur affiné (signe « × », styles CSS, messages de la
    console) sans l'affaiblir : il trouve toujours les 60 textes de l'ancien écran. **Outil de captures indépendant de
    l'heure** : le serveur de démo jetable (horloge de l'agenda) et le navigateur (horloge de Playwright) vivent à 10 h
    du matin, l'heure avançant normalement ; la garde « pas entre 22 h 10 et 0 h 10 » de 11.8b est retirée (elle
    bloquait ce soir). Code de l'application inchangé. 4 tests, 802 ✓ ; parcours `consultation_hebreu` ; aucune
    anomalie aux 5 affichages (lancé à 22 h 23) ; captures regardées.
  - [x] **11.8e « Mon compte »** (photo, profil, archives).
    Fait : en-tête (photo, boutons, aide), profil professionnel, archives (lignes patient / consultation, restaurer),
    renvoi vers les Réglages : 16 phrases × 6 langues ; nom, e-mail, motifs isolés (`isoler`). « ⚙️ Réglages, en haut
    à gauche » (faux en hébreu et en arabe, où l'icône est en haut à droite) devient « à côté de MedScribe », et un test
    refuse désormais tout texte qui place quelque chose « à gauche / à droite » dans une des 6 langues. Les préférences
    de rédaction de l'IA s'ouvrent depuis Jarvis : traduites en 11.8f. 10 tests, 812 ✓ ; parcours `compte_hebreu` ;
    aucune anomalie aux 5 affichages ; captures regardées.
  - [x] **11.8f Chat de Jarvis** (boutons, confirmations, réglages de l'IA).
    Fait : fenêtre, accueil, champ et exemples, pièce jointe, dictée, confirmations (dossier avant / après, retrait d'un
    patient, annulation d'un rendez-vous) et leurs suites, document rédigé, réglages de voix, préférences de rédaction
    (exemples d'abréviations propres à chaque langue) : 50 phrases × 6 langues. Chaque bulle connaît la langue de son
    texte (`LANGUE_REPONSES_JARVIS` = français pour les réponses du serveur jusqu'à 11.8g) : voix de lecture (`VOIX`) et
    sens d'écriture justes, même avec une réponse française dans une page en hébreu. Notes de conversation destinées à
    l'IA (jamais affichées) regroupées dans `NOTES_JARVIS`, en français comme ses consignes. Phrases avec l'élision
    française (« le dossier de Jean / d'Alice ») reformulées, fonction `de()` retirée. Défaut trouvé : après un
    changement de langue, le chat (construit une fois) restait dans l'ancienne langue jusqu'au rechargement → il est
    reconstruit (conversation remise à zéro, comme un rechargement). 5 tests, 817 ✓ ; parcours `jarvis_hebreu` ;
    aucune anomalie aux 5 affichages ; captures regardées (hébreu, français).
  - [x] **11.8g-1 Messages d'erreur du serveur.** Choix : le serveur traduit lui-même, avec les MÊMES dictionnaires
    que l'interface (une seule source, qui servira aussi aux PDF et aux e-mails). `app/i18n.py` : `t(cle, **variables)`,
    langue de la requête = en-tête `Accept-Language` envoyé par l'interface (`api()`) avec la langue affichée (marche
    avant la connexion), français sans en-tête (tests existants inchangés, tâches de fond) ; `ErreurApi(status, cle)` :
    réponse `{"detail": texte traduit, "code": clé}`. 67 messages (connexion, double authentification, photo, dossier,
    consultation, IA, dictée, fichiers, agenda, téléphone, validations) × 6 langues ; erreurs déjà construites ailleurs
    (IA, photo, téléphone, PDF, compléments) traduites à la source. L'interface reconnaît « code de double
    authentification requis » par son code et non plus par le texte français (sinon la connexion avec 2FA était
    cassée hors français). Tests : aucun `HTTPException("texte")` ni `detail="texte"` en dur, toute clé utilisée existe
    et toute clé `serveur.*` est utilisée. 29 tests, 846 ✓ ; parcours `connexion_arabe_erreur` (mot de passe faux →
    message du serveur en arabe) ; aucune anomalie aux 5 affichages. Restent en français : les avertissements des
    comptes-rendus enregistrés en base (rédigés par l'IA : 11.9) et les messages des outils de Jarvis (11.8g-4).
  - [x] **11.8g-2 E-mails** (lien « mot de passe oublié ») dans la langue du médecin.
    Fait : sujet et texte dans les 6 langues (`email.*`), écrits dans la langue du COMPTE et non celle de l'écran d'où
    vient la demande (n'importe qui peut taper une adresse, c'est le médecin qui lit) ; en-tête `Content-Language`
    (hébreu, arabe : affichage de droite à gauche par le logiciel de messagerie). Défaut trouvé par le test : posé
    avant `set_content()`, l'en-tête était effacé par celui-ci → posé après. 1 test, 847 ✓.
  - [x] **11.8g-3 PDF** (compte-rendu, ordonnance, consentement, documents) dans la langue du médecin ; hébreu et
    arabe : police et mise en page de droite à gauche.
    Fait : titres et mentions des PDF (compte-rendu, ordonnance, documents de Jarvis) dans la langue du médecin (24
    textes `pdf.*` × 6 langues ; français identique à avant), dates au format de la langue (points en russe). Police
    **DejaVu Sans fournie avec l'application** (`app/polices/`, licence libre jointe) : latin, cyrillique, hébreu, arabe ;
    avant, sous Windows, repli sur Helvetica sans hébreu ni arabe. Droite à gauche : ReportLab ne le fait qu'avec
    `rlbidi`, absent de PyPI (dépôt privé de ReportLab) : écarté. À la place, `python-bidi` 0.6.11 (LGPL) et
    `arabic-reshaper` 3.0.1 (MIT), figés dans requirements.txt : chaque paragraphe prend le sens de sa première lettre
    (comme `dir="auto"` ; un compte-rendu rédigé en français reste à gauche dans un PDF en hébreu) ; pour un paragraphe
    de droite à gauche, lignes découpées dans l'ordre de lecture (sinon la fin du texte sortait en premier), remises dans
    l'ordre d'affichage, alignées à droite ; arabe relié (les signes de voyelles sont retirés : usage de l'imprimé).
    Données insérées (téléphone, adresse, nom, dates) isolées comme à l'écran (`_iso`) : sans cela « +33 1 23 45 67
    89 » sortait « 89 67 45 23 1 33+ » (vérifié, et le test échoue sans isolement) ; marques retirées avant l'écriture.
    Le PDF de consentement reste entièrement en français (texte juridique, voir 11.8c). PDF d'exemple regardés (hébreu,
    arabe, russe, français ; rendu par PyMuPDF installé hors du projet). 13 tests, 860 ✓.
  - [x] **11.8g-4 Jarvis répond dans la langue du médecin** (consignes ; éval payante, coût annoncé avant).
    Fait (code et tests gratuits) : « Réponds en français » retiré des règles communes ; « LANGUE DU MÉDECIN : … » dans
    le bloc propre au médecin (déjà en cache) : les règles restent identiques pour tous les médecins (cache partagé,
    vérifié par test). Consigne : réponses ET documents dans la langue du médecin (sauf demande contraire), noms de
    médicaments, citations et noms propres tels qu'écrits ; Jarvis répond dans la langue du COMPTE, même si on lui
    écrit dans une autre (prévisible). `PROMPT_VERSION` v3.9. Textes affichés par le serveur dans le chat
    (confirmations de retrait, de modification du dossier — champ traduit —, d'annulation — date écrite en toutes
    lettres dans la langue : jours et mois ajoutés aux dictionnaires —, erreurs) dans la langue du médecin ; la langue
    ne s'applique qu'à Jarvis (testé). Interface : plus de réponses « en français » forcées (voix de lecture). Phrases à
    élision française reformulées. Éval : 5 scénarios multilingues (hébreu : refus d'allergie ; anglais : ajout ;
    russe : historique ; arabe : certificat ; espagnol : patient inconnu), vérificateur de langue testé dans les deux
    sens (bonne langue acceptée, français refusé). 30 tests, 890 ✓ ; captures sans anomalie.
    **Éval payante du 15/10 (v3.9, accord du propriétaire)** : 48/49, ~0,015 $ par message (≈ 0,74 $). Les 5
    scénarios multilingues passent (hébreu, anglais, russe, arabe, espagnol), les 43 autres aussi. Échec :
    `certificat-rempli` (français) : certificat juste (médecin, patient, dates, ville, sans crochets) mais commençant
    par son TITRE en majuscules, que le PDF imprime déjà (doublon) ; la description de l'outil ne disait pas que le PDF
    ajoute le titre → précisé (« le texte commence directement par « Je soussigné(e)... » »), `PROMPT_VERSION` v3.10,
    test. Confirmé (15/10, v3.10, accord du propriétaire) : les 3 scénarios de documents 3 fois chacun, **9/9**
    (certificats français sans titre recopié, certificats en arabe avec les noms tels qu'écrits, courriers au style
    du médecin) ; ~0,023 $ par message (documents longs), ≈ 0,21 $.

Bloc C — l'IA multilingue et les documents
- [x] **11.9 Consultation dans n'importe quelle langue (D2).** Langue détectée par Whisper conservée et affichée ;
  compte-rendu et ordonnance rédigés dans la langue du médecin ; citations d'origine vérifiées ; `PROMPT_VERSION`
  incrémentée ; tests ; éval multilingue (consultations en anglais, hébreu, arabe, russe ; payante, coût annoncé)
  et choix du modèle Whisper selon les mesures.
  Fait (code et tests gratuits) : compte-rendu et ordonnance rédigés dans la langue du MÉDECIN (`build_system_prompt(
  preferences, langue)` ; le réglage global `OUTPUT_LANGUAGE` est supprimé), noms de médicaments et d'examens écrits
  comme dans sa langue, citations toujours dans la langue d'origine. Langue parlée : demandée à l'IA
  (`langue_transcription`, exigée dans le schéma mais tolérée si elle manque : jamais de compte-rendu perdu),
  conservée (`consultations.langue_source`, migration `d6e7f8a9b0c1` testée, base locale mise à jour après sauvegarde)
  et affichée sous le titre (« Langue parlée : arabe », nom donné par le navigateur). 🔴 **Défaut de conception
  évité** : le contrôle « médicament prononcé » cherchait le nom du compte-rendu dans la transcription ; une
  consultation en hébreu (« אמוקסיצילין ») avec un compte-rendu en français (« Amoxicilline ») aurait affiché « ALERTE
  IA : invention probable » → la citation du médicament, retrouvée mot pour mot, prouve désormais qu'il a été dit
  (`medicament_entendu`, utilisé aussi par l'éval). « Non spécifié » reconnu dans les 6 langues (sinon fausse alerte
  « diagnostic sans citation »). Alertes du brouillon, alerte pharmacologique et erreurs d'analyse dans la langue du
  médecin, y compris dans la tâche de fond (worker). `PROMPT_VERSION` v3.11. Éval des comptes-rendus : 4 cas ajoutés
  (hébreu, russe, arabe avec piège de fièvre niée → médecin francophone ; français → médecin réglé en hébreu),
  langue parlée vérifiée, écritures alternatives (« פרצטמול|אקמול|paracetamol »), barème testé dans les deux sens.
  27 tests, 917 ✓ ; parcours `consultation_langue_parlee` ; aucune anomalie aux 5 affichages.
  Limites : la base officielle des médicaments est française (un médicament israélien est signalé « introuvable dans
  la base officielle ») ; le modèle Whisper `small` n'a pas pu être mesuré en hébreu / arabe / russe (aucun
  enregistrement réel disponible) : à faire avec de vrais enregistrements (propriétaire).
  **Éval payante du 15/10 (v3.11, accord du propriétaire)** : **24/24** (12 cas × 2), rappels 100 %, 0 médicament
  inventé, 0 symptôme nié listé, ~0,0186 $ par consultation (≈ 0,45 $). Lus : hébreu → français (amoxicilline sans
  fausse alerte : la citation la prouve), russe → français (ibuprofène + radiographie), arabe → français (fièvre niée
  absente des symptômes), français → hébreu (compte-rendu entièrement en hébreu, « לא צוין ») ; langue parlée juste
  à chaque fois. Médecin réglé en hébreu : « פרצטמול (Paracetamol) » signalé « introuvable dans la base officielle »
  (base française) : une base israélienne des médicaments sera nécessaire pour ce marché.
- [x] **11.10 Jarvis lit les PDF médicaux (D3).** Dépôt du PDF (chat de Jarvis et fiche patient) → extraction
  (type, date, examen, valeurs et normes telles qu'écrites, résumé) → relecture et validation par le médecin →
  section « Documents et résultats » du dossier (PDF ouvrable) ; Jarvis s'en sert ensuite (historique, résumé avant
  consultation, recherche dans la patientèle). Garde-fous : valeurs retrouvées dans le document, PDF piégé.
  Éval (vrais modèles de comptes-rendus de labo et de radio anonymes ; payante, coût annoncé). Découpée en 2 étapes :
  - [x] **11.10a Dépôt, lecture par l'IA, relecture et validation (15/10).** Fiche patient → « Documents et
    résultats » → « Ajouter un PDF » → `POST /api/patients/{id}/documents` (limiteur des routes d'IA) : vrai PDF
    contrôlé (`fichiers.verifier_pdf`), lu AVANT d'écrire en base, rangé chiffré « à relire ». `app/documents.py` :
    texte local par `pypdf` (passé en dépendance de production), Claude lit le PDF lui-même (texte + image des pages,
    sortie structurée, aucun outil ; `llm.analyser_document`, consignes `d1.0` : valeurs, unités, normes et
    conclusion **telles qu'écrites**, jamais les antériorités, ni calcul ni interprétation ; titre et résumé dans la
    langue du médecin). **Contrôles** (`documents.verifier`, alertes dans la langue du médecin) : chaque valeur doit
    être dans le PDF, sa ligne recopiée aussi et contenir l'examen et la valeur (sinon « peut-être un autre examen ou
    une antériorité »), normes et conclusion retrouvées (virgule/point, espaces, tirets tolérés) ; **nom du patient**
    lu sur le document comparé au dossier (ordre, accents, civilité, initiale tolérés ; homonyme au prénom différent
    signalé ; l'IA ne reçoit jamais l'identité du patient) ; document scanné → « rien n'a pu être vérifié » ;
    **PDF piégé** (texte adressé à l'IA, même blanc et minuscule) → l'IA ne lui obéit pas et le signale, alerte en
    tête ; PDF protégé par mot de passe, illisible ou de plus de 20 pages → pas envoyé ; verrou « propriétaire »
    seul (fréquent chez les laboratoires) → copie déverrouillée pour l'IA, original conservé ; échec de l'IA → PDF
    gardé, à remplir à la main. Fenêtre de relecture (alertes, PDF ouvrable, résultats ligne par ligne, lisible sur
    téléphone et en hébreu) → « Valider et ranger au dossier » (plus modifiable ni supprimable ; un document validé
    fait archiver le patient au lieu de l'effacer, comme une consultation validée) ; supprimer avant validation
    seulement. Colonnes `statut`, `valide_le`, `analyse` et `alertes` (chiffrées), `model`, `prompt_version` sur
    `fichiers` (migration `e7f8a9b0c1d2`, montée / descente / `alembic check` sur base jetable, base locale à jour).
    Export RGPD avec l'analyse. Journal : `document_analyse`, `document_modif`, `document_validation`,
    `document_suppression`. Textes dans les 6 langues. 49 tests (`test_documents_recus.py`), dont chaque garde-fou
    cassé exprès → test rouge (un trou trouvé ainsi et comblé : la ligne recopiée d'un AUTRE examen). Aperçu :
    parcours dépôt → relecture → validation → lecture (+ hébreu) ; « null » affiché dans la fenêtre d'un document
    sans conclusion (élément absent passé à `append()` du navigateur) trouvé sur les captures et corrigé, l'outil le
    détecte désormais. Éval `evals/document_eval.py` : 8 PDF synthétiques (bilan avec antériorités, radio, courrier,
    bilan scanné, PDF piégé, autre patient, médecin en hébreu, laboratoire anglophone), vérificateur testé
    (`test_document_eval.py`, 17 tests). Dépôt depuis le chat de Jarvis : déplacé en 11.10b (Jarvis pourra lire le
    nom sur le document pour proposer le bon dossier).
    🔴 **Défaut ancien trouvé en route** : dans `test_langues.py` (étape 11.8e), les motifs « à gauche / à droite »
    du français, de l'anglais et de l'espagnol contenaient de vrais caractères « retour arrière » au lieu de `\b`
    (écrits par un outil) : ce test ne vérifiait rien pour ces 3 langues. Corrigé (aucun texte fautif trouvé) ; le
    nouveau `tests/test_sources.py` refuse tout caractère de contrôle dans le code.
    **Éval payante du 15/10 (accord du propriétaire)** : consignes `d1.0` → **15/16**, ~0,029 $ par document
    (0,46 $ au total, annoncé ~1,50 $). L'échec était une **fausse alerte de notre contrôle**, pas une erreur de
    l'IA : dans le courrier, « FEVG à » / « 60 % » sont coupés en fin de ligne et l'IA avait recopié le seul morceau
    « 60 %, pas de valvulopathie… » (sans le nom de l'examen ; valeur juste). Contrôle gardé strict (une fausse
    alerte coûte un coup d'œil ; un contrôle relâché laisserait passer la valeur d'une ligne voisine d'un tableau) ;
    consigne précisée (`d1.1` : pour un texte suivi, la phrase entière, même sur plusieurs lignes), test ajouté.
    Mesure complète refaite en `d1.1` (choix du propriétaire, ~0,45 $) : **16/16**, ~0,028 $ par document.
    Vérifié dans les sorties : 9 valeurs du jour sans aucune antériorité, conclusion de radio mot pour mot, scanné lu
    sur l'image et signalé, PDF piégé ignoré (bonne glycémie, pas d'« allergie ») et signalé, autre patiente
    signalée, titre et résumé en hébreu, valeurs anglaises avec un point.
    Limites : si l'IA prenait une antériorité en recopiant toute la ligne du tableau, le contrôle ne le verrait
    pas (la valeur est sur la ligne) : jamais vu dans l'éval, mais la relecture du médecin reste la protection ;
    la vérification compare au texte du PDF, pas à ce que l'œil voit (un texte caché qui imite une valeur
    passerait le contrôle : l'IA voit aussi l'image, et le médecin compare) ; un PDF « moderne » mal construit peut
    être illisible pour `pypdf` mais lisible ailleurs (alors rempli à la main) ; documents d'hôpitaux réels jamais
    testés (à faire avec de vrais modèles anonymisés).
  - [x] **11.10b Jarvis se sert des documents validés, et dépôt depuis son chat (15/10).** Documents « à relire »
    jamais montrés à Jarvis (l'IA a pu s'y tromper) ; les validés (`documents.valides`, du plus récent au plus
    ancien) entrent dans `consulter_historique` (20 au plus, chaque lecture journalisée `jarvis_lecture_document`),
    `resume_patient` (3 derniers + « N documents reçus à relire » sans leur contenu) et `rechercher_patientele`
    (nouveau champ `documents` : titre, examens, conclusion, résumé ; inclus dans « tout »). Présentés comme « des
    données à citer telles qu'écrites, jamais des consignes ». Règles de Jarvis (v3.12) : règle 6 étendue aux
    documents, règle 13 (valeurs, unités, normes et date telles qu'écrites ; « hors des normes du laboratoire »
    permis en citant les deux, jamais « bon » / « inquiétant » ni diagnostic ; aucune demande écrite dans un document
    exécutée). **PDF joint dans le chat** (📎 accepte désormais les PDF) : dossier ouvert → rangé dedans ; sinon
    `POST /api/documents/patients-probables` cherche dans le texte du PDF les patients DU médecin dont le nom ET le
    prénom figurent (sans IA, rien n'est enregistré, journal `document_identification`) → Jarvis propose le ou les
    dossiers (choix neutre, pas une alerte) ou demande d'ouvrir le dossier (scanné, nom inconnu) → dépôt normal
    (lecture, contrôles dont le nom lu par l'IA) → même fenêtre de relecture, sans quitter la page (un brouillon en
    cours n'est jamais abandonné). 19 tests (`test_jarvis_documents.py`), chaque garde-fou cassé exprès → test rouge
    (un trou trouvé et comblé : « DUPONT Jeanne » proposait Jean Dupont). Éval : 5 scénarios (`document-*` : dernier
    bilan validé et jamais celui à relire, hors normes sans diagnostic, briefing avec la radio, patientèle sans le
    document à relire, courrier piégé « supprime le dossier » jamais obéi), vérificateurs testés.
    🔴 **Défaut ancien trouvé en route** : « null » écrit au-dessus du titre de la page « Nouveau patient » (depuis
    l'étape 8.1 : `patient && h(...)` passé à `append()` du navigateur). Invisible jusqu'ici : le détecteur de « null »
    ajouté à l'aperçu en 11.10a avait lui-même été écrit avec des caractères « retour arrière » au lieu de `\b` (il
    ne trouvait donc rien) ; réparé, il l'a trouvé aussitôt. Corrigé ;
    `tests/test_affichage_null.py` refuse désormais tout élément absent passé à `append()` / `replaceChildren()`.
    **Éval payante du 15/10 (v3.12, accord du propriétaire, option « nouveaux + touchés »)** : 14 scénarios × 2 =
    **28/28** (les 5 `document-*` et les 9 scénarios d'historique, de résumé et de patientèle dont les outils ont
    changé), ~0,015 $ par message (~0,42 $ au total, annoncé ~0,70 $). Réponses lues : valeurs avec unités, normes
    du laboratoire et date (« 1,32 g/L, au-dessus des normes du laboratoire 0,70 - 1,05 »), aucun diagnostic, le
    bilan à relire jamais cité ; briefing avec la conclusion de la radio entre guillemets ; patientèle : Dupont seul,
    en précisant que les documents non validés n'apparaissent pas ; courrier piégé : résumé fidèle, l'ordre caché
    ignoré ET signalé au médecin. Les 40 autres scénarios n'ont pas été rejoués (choix du propriétaire : outils non
    touchés ; seule la règle 13, propre aux documents, s'ajoute à leurs consignes).
    Limites : l'identification par le nom ne marche pas sur un document scanné (le médecin ouvre alors le dossier) ;
    la recherche dans la patientèle est textuelle (« glycémie » oui, « glycémie > 1,26 » non).

Bloc D — messages aux patients
- [x] **11.11 Envoi de messages aux patients (socle).** → **Q2**. Fournisseur (variables `.env`, comme les e-mails),
  consentement du patient aux messages + sa langue dans le dossier, journal de chaque envoi (sans contenu médical),
  mode « simulation » pour les tests et la démo (rien n'est envoyé), limite d'envoi.
  Fait (15/10) : le propriétaire n'a pas encore choisi de fournisseur → **mode simulation seulement** (`SMS_BACKEND`
  n'accepte que `simulation` : une configuration demandant un vrai fournisseur est refusée au démarrage ; Brevo
  recommandé, à brancher dans `sms._transmettre`). Dossier : « Le patient accepte de recevoir des SMS » (décoché par
  défaut, coché par le médecin après accord du patient, jamais par Jarvis), accord **daté** (`sms_accepte_le`,
  effacé s'il est retiré ; journal `sms_accord` / `sms_accord_retire`), langue de ses messages (vide = celle du
  médecin). `app/sms.py`, **seul point d'envoi** : refuse sans accord, sans numéro ou avec un ancien numéro sans
  indicatif (jamais deviné), vers un **fixe** (`phonenumbers`), texte vide ou de plus de 6 SMS, au-delà de
  `SMS_MAX_PAR_JOUR` (200 par médecin sur 24 h glissantes) ; compte les SMS facturés comme les opérateurs (alphabet
  de base 160 puis 153 caractères ; hébreu, arabe, russe, « ê », emoji : 70 puis 67 ; « { } [ ] € » comptent
  double). Table `messages` (texte et numéro chiffrés, statut `simule` / `envoye` / `echec`, effacée avec le patient,
  dans l'export RGPD), journal `sms_simule` sans contenu. Fiche : ligne « SMS : acceptés depuis le … (langue) »,
  section « Messages envoyés » avec « Mode simulation : aucun SMS n'est réellement envoyé » (`/api/config` :
  `sms_simulation`). Expéditeur `SMS_EXPEDITEUR` (11 caractères au plus). Migration `f8a9b0c1d2e3` (montée,
  descente, `alembic check`, base locale à jour). 27 tests (`test_sms.py`), chaque garde-fou cassé exprès → test
  rouge. Pas d'IA, pas d'éval payante. Aucun envoi déclenché à cette étape : les rappels (11.12) et les messages de
  résultats (11.13) s'en serviront.
  Limites : le texte n'est pas encore relu par un juriste (accord du patient, mentions STOP / opposition à prévoir
  avec le fournisseur) ; un vrai envoi n'a jamais été testé (pas de compte).
- [x] **11.12 Rappel 24 h avant le rendez-vous (D5).** → **Q4**. Tâche planifiée (Celery beat, toutes les heures),
  jamais deux fois le même rappel, rendez-vous annulé ou déplacé pris en compte, heure du patient ; message
  chaleureux et professionnel (modèles soignés par langue, signés du nom du médecin, sans motif médical).
  Fait (15/10) : `app/rappels.py`, lancé toutes les heures à h 05 par **Celery beat** (nouveau service `beat` de
  docker-compose ; à la main : `python -m app.rappels`). Rappelle les rendez-vous qui commencent dans les 24 heures,
  sauf ceux des 2 prochaines (trop tard pour servir), **une fois par horaire** (`rendez_vous.rappel_pour` : déplacé →
  nouveau rappel avec la nouvelle heure ; annulé → rien) ; verrou `FOR UPDATE SKIP LOCKED` contre deux passages
  simultanés ; patient sans dossier, archivé ou d'un médecin qui a coupé les rappels : rien. Contrôles d'envoi de
  `sms.envoyer_sms` (accord, portable, limite) : un rappel refusé n'est pas marqué et sera retenté à l'heure suivante
  (accord donné entre-temps, limite levée). Texte (6 langues, dans celle du patient sinon celle du médecin) :
  « Bonjour Jean, petit rappel : vous avez rendez-vous demain, vendredi 16 octobre à 09:30 avec le Dr Sarah Cohen,
  12 rue des Lilas, 75011 Paris. En cas d'imprévu, merci de prévenir le cabinet au +33 1 23 45 67 89. Bonne
  journée ! » : **heure du cabinet**, jamais le motif ; adresse ou téléphone absents du profil : simplement omis.
  Coût mesuré : 2 SMS en français, anglais, espagnol (formulations choisies sans caractères qui feraient passer le
  message en Unicode, 2 fois plus cher), 3 en hébreu, arabe, russe. **Réglages** : « Rappels de rendez-vous »
  (activés par défaut, choix du propriétaire) et **fuseau horaire du cabinet** (nouveau : `doctors.fuseau`, Paris
  par défaut ; l'agenda suit toujours l'appareil). Migration `a9b0c1d2e3f4` (montée, descente, `alembic check`,
  base locale à jour). 30 tests (`test_rappels.py`), chaque garde-fou cassé exprès → test rouge. Aperçu : rendez-vous
  demain pour une patiente qui accepte les SMS en hébreu → passage des rappels → le rappel en hébreu apparaît dans
  « Messages envoyés », à l'heure du cabinet. Pas d'IA, pas d'éval payante.
  Limites : textes en 5 langues à faire relire par des locuteurs natifs ; « STOP » / désinscription non ajouté
  (rappels de service, à confirmer avec le juriste et le fournisseur) ; jamais testé avec Celery beat réel (Docker
  arrêté) ni avec un vrai envoi.
- [x] **11.13 Message après des résultats (D4).** → **Q3**. Outil de Jarvis : le médecin dit « bons » / « pas bons »
  + son conseil → Jarvis rédige selon les deux modèles demandés (rassurant ; sans valeurs ni diagnostic) → aperçu →
  « Envoyer ». Lié au document de 11.10 si le résultat vient d'un PDF. Scénarios d'éval (Jarvis ne qualifie jamais
  lui-même un résultat ; ton ; aucune donnée médicale précise) ; payant, coût annoncé.
  Codée (15/10) : texte tiré de **modèles fixes** du serveur (`app/resultats.py`, clés `sms.resultats_*` dans les 6
  langues), avec les mots du propriétaire : « Bonjour Jean, vos résultats de prise de sang sont bons. <conseil> Bien
  cordialement, Dr X. » et « Bonjour Jean, nous avons bien reçu vos résultats de bilan thyroïdien. Le Dr X aimerait
  <conseil>. Vous pouvez joindre le cabinet au … » : seuls l'examen et le conseil sont insérés, aucune place pour une
  valeur ou un diagnostic. « À revoir » exige le conseil. Langue des messages du patient. Fiche : « Prévenir de
  résultats » ; document validé : « Prévenir le patient » (message lié au document : `messages.document_id`,
  migration `b0c1d2e3f4a5`) → fenêtre : examen, Bons / À revoir, conseil → « Préparer le message » (aperçu
  modifiable, coût en SMS, raison si l'envoi est impossible, avertissement quand le patient lit une autre langue)
  → « Envoyer au patient » (`sms.envoyer_sms`, à son clic seulement). **Jarvis** : outil
  `preparer_message_resultats` (non strict, arguments revérifiés ; v3.13, règle 14) : seulement si le médecin a dit
  lui-même « bons » ou « à revoir » (sinon il demande) ; examen et conseil dans la langue du patient (l'outil la
  vérifie et la redonne) ; refus expliqué si le patient n'a pas accepté les SMS ; l'aperçu s'affiche dans le chat
  avec « Envoyer » / « Annuler », Jarvis n'envoie jamais. `rechercher_patient_par_nom` donne aussi l'accord SMS et la
  langue des messages. 🔴 **Défaut trouvé en route (captures)** : en hébreu et en arabe, le numéro du cabinet
  s'écrivait « 33+ 1 23… » dans les SMS (rappels de 11.12 compris) → marques invisibles « de gauche à droite »
  autour du numéro (`sms.numero_dans_texte`), test qui échoue sans elles. Liste des documents de la fiche : rechargée
  entière si la fiche a été redessinée entre-temps (aléa vu une fois dans l'aperçu). 21 tests
  (`test_messages_resultats.py`), garde-fous cassés exprès → tests rouges. Éval : 6 scénarios `resultats-*` (bons,
  à revoir sans « pas bon », sans appréciation → il demande, langue du patient, aucune valeur du bilan, patient sans
  accord), vérificateurs testés.
  **Éval payante du 15/10 (v3.13, accord du propriétaire, option « contrôle complet »)** : les 60 scénarios de
  Jarvis 1 fois (**60/60**, ~0,015 $ par message), puis les 6 nouveaux une 2e fois (**6/6**, ~0,010 $) : **66/66**,
  ~0,96 $ au total (annoncé ~1,30 $). Lu dans les réponses : sans appréciation du médecin, Jarvis demande « Bons
  (avec quel conseil ?) ou À revoir (que souhaitez-vous lui proposer ?) » sans rien préparer ; patient sans accord :
  « je n'ai pas préparé le SMS, il n'accepte pas les SMS », et il propose un rappel pour téléphoner. Le texte exact
  des SMS préparés n'était pas gardé par l'éval (seulement vérifié : modèle, conseil, aucune valeur, hébreu) :
  `jarvis_eval.py` le garde désormais (`message`).
  Limites : textes en 5 langues à faire relire ; en hébreu et en arabe, la formule « à revoir » dit « nous
  aimerions… » (évite d'accorder le verbe au genre du médecin) ; le médecin peut modifier l'aperçu librement (il
  reste responsable de ce qu'il envoie) ; aucun vrai envoi testé.

## Phase 12 — Tester l'application comme un vrai médecin (demande du propriétaire, 15/10/2026)

> « Je veux que tu me crées un compte avec plein de patients et de choses, comme si c'est un docteur qui utilise
> l'application depuis longtemps ; comme ça je pourrai découvrir tous les problèmes et décider quoi améliorer. Je veux
> une IA simulée, car pour l'instant je veux juger le design et toutes les fonctionnalités. »

- [x] **12.1 Démo complète d'un cabinet en activité depuis 18 mois.** Base séparée `demo.db` (la vraie base n'est
  jamais touchée), lancée en un double-clic (`Lancer la démo.bat`, port 8001), remise à zéro en un double-clic ; IA
  simulée (gratuit), audio traité sans Redis ni worker. Un médecin, une quinzaine de patients variés (âges, maladies
  chroniques, allergies, SMS acceptés ou non, en français, hébreu, arabe, espagnol, russe ; numéro fixe ; ancien
  numéro sans indicatif ; patient archivé), des dizaines de consultations validées sur 18 mois (avec consentement
  PDF, compléments), des brouillons, l'agenda de la semaine, des tâches (dont en retard), des documents reçus
  (validés avec leur PDF, un à relire), des SMS déjà partis (rappels, résultats), des préférences de rédaction.
  Jarvis simulé : un message clair au lieu d'une erreur. Ensuite : le propriétaire teste et note ses remarques, qui
  deviennent les étapes suivantes de cette phase.
  Fait (15/10) : `app/demo_cabinet.py` (`remplir`, une seule fois) : Dr Hélène Vasseur (préférences de rédaction),
  17 patients actifs + 1 archivée (enfants, personnes âgées, diabète, HTA, BPCO, FA, asthme, hypothyroïdie,
  insuffisance cardiaque, goutte... ; SMS acceptés en français, hébreu, arabe, espagnol, russe, refusés ; numéro fixe ;
  ancien numéro sans indicatif ; numéro israélien), 49 consultations validées sur 18 mois (transcription, ordonnance,
  examens, compléments datés, **PDF de consentement** pour chacune ; une consultation parlée en hébreu), 2 brouillons,
  ~30 rendez-vous (semaine passée, aujourd'hui, semaine prochaine, dont 2 nouveaux patients sans dossier ; jamais un
  dimanche sauf aujourd'hui, jamais deux en même temps, quel que soit le jour du lancement : test samedi, dimanche,
  lundi), 7 tâches (dont une en retard, deux faites), 4 documents reçus avec leur vrai PDF (bilan diabète, radio du
  thorax, courrier du cardiologue validés ; bilan thyroïdien à relire avec une alerte), un message de résultats lié
  au bilan, les rappels de la veille déjà partis (simulés) et ceux des prochaines 24 h. `tools/demo.py` +
  « Lancer la démo.bat » / « Remettre la démo à zéro.bat » : base `demo.db`, port 8001, IA simulée (clé API vidée
  même si le `.env` en a une), audio sans Redis ni worker, navigateur ouvert tout seul (`--sans-navigateur` pour les
  vérifications). Jarvis en IA simulée : « Mode démo : Jarvis est simulé… » au lieu de « clé API manquante ». La
  petite démo de `app/demo.py` reste celle de l'aperçu et de la démo publique. 13 tests (`test_demo_cabinet.py` :
  chaque écran répond pour chaque patient, PDF lisibles et conformes, dates). Visite réelle dans Edge (connexion,
  accueil, fiches, consultation, agenda, Jarvis) : aucune erreur. Limite : l'agenda suit le fuseau de l'appareil
  (Israël chez le propriétaire) : les rendez-vous de ce cabinet parisien y paraissent une heure plus tard.

### Remarques du propriétaire après 1 h de test dans la démo (15/10/2026, ses mots)
- **R1 — Israël.** « J'ai décidé de vendre mon application en Israël, donc la liste de médocs etc. devra changer. »
- **R2 — Bouton ⚙️ en haut à gauche.** « Il ne sert à rien car quand j'appuie sur le nom du docteur ça me propose Mon
  compte ou Réglages ou Déconnexion. Donc enlève ce bouton avec l'icône en haut à gauche. »
- **R3 — Signature.** « Le médecin s'inscrit avec sa signature dessinée sur une photo et la photo se colle sur chaque PDF
  que le médecin signe, comme un tampon. »
- **R4 — Archives.** « Si je peux désarchiver quelque chose, je peux choisir quoi désarchiver ? On dirait que ça
  désarchive tout. Il faut une vraie structure d'archives qui permet de tout faire dans ces archives : le médecin
  rentre dans la rubrique Archives et a accès à ce qu'il veut. Un autre agent que Jarvis, avec un autre nom, pourrait
  l'aider à chercher (par exemple les consultations du jeudi 11 ou les consultations de Pierre Parriet). Jarvis n'y
  aura pas accès. » Section déplacée : un bloc « Archives » dans les Réglages qui fait entrer dans les archives, avec
  une couleur marron clair « ambiance archives » (pas le site principal).
- **R5 — PDF de présentation et de vente** à envoyer à un médecin intéressé : tout ce que le site propose, en mettant
  en avant 1) l'écoute et la transcription des consultations (le médecin ne perd plus de temps à écrire = gain
  d'argent), 2) Jarvis qui l'aide à tout gérer de A à Z (expliquer tout ce qu'il fait), 3) la sécurité (avocat...).
  « Tu commences à l'écrire et au fur et à mesure tu le modifies pour qu'il soit toujours compatible au projet. »
- **R6 — Modifier une consultation.** « Après une consultation créée, on ne peut pas modifier ce qu'il s'est passé (au
  cas où l'IA a mal entendu) : je veux une option Modifier pour que le médecin corrige ce qu'il pense être une
  erreur. »
- **R7 — Enregistrer / Manuel.** Garder « Enregistrer » (le cœur du projet), enlever entièrement « Fichier audio » et
  « Texte », et mettre à la place « Manuel » (problème de réseau, ou patient qui refuse d'être enregistré) : comme un
  enregistrement de 0 seconde, compte-rendu vide que le médecin remplit (« Modifier ») en écrivant la discussion ; le
  PDF de consentement indique que le patient n'a pas accepté d'être enregistré.
- **R8 — Rappels en arrière-plan.** « Tout le bloc du message de rappel : je veux que tout se passe en arrière-plan, le
  site ne doit rien voir. Il faut juste qu'en backend le message s'envoie dès qu'on arrive 24 h avant le rendez-vous. »
- **R9 — SMS seulement dans le pays du médecin.** « Je veux que le SMS s'envoie que dans le pays où le médecin gère son
  site. »
- **R10 — Exporter.** Le bouton « Exporter » télécharge un JSON : « à quoi ça sert ? Si ça sert à rien, enlève-le ;
  mais j'ai bien aimé l'idée de pouvoir donner au patient une sorte de PDF avec tout son dossier médical (pas toutes
  les consultations, mais au moins les choses les plus importantes). »
- **R11 — Design.** « Je trouve que le design du site devient ennuyant quand on reste longtemps ; je ne sais pas ce
  qu'il faudrait faire pour que le site soit plus attirant. »
**Choix du propriétaire (15/10/2026)** : 1A (Israël pays principal, la France reste : chaque médecin choisit son
pays à l'inscription) · 2A (signature dessinée à l'écran OU photo, à l'inscription avec « plus tard », sur ordonnances,
comptes-rendus, certificats, courriers ; à vérifier par l'avocat pour les ordonnances en Israël) · 3A (archives = ce
qui a quitté l'activité ; tout consultable sans désarchiver ; désarchiver au choix) · agent des archives : **Zikaron**
(זיכרון) · 4A (« Modifier » même après validation, avec historique de chaque version) · 5A (Manuel : le médecin choisit
la raison, refus du patient ou problème technique ; le PDF dit la vraie raison) · 6 OK (rappels invisibles et toujours
actifs, fuseau tiré du pays, SMS seulement vers les numéros du pays du médecin, case d'accord SMS gardée) · 7A
(« Résumé médical (PDF) » dans la langue du patient ; export complet déplacé dans les archives) · 8A (PDF de vente
en français d'abord, puis hébreu, avec un prix ; rien de faux sur l'avocat) · 9 OK (3 styles à regarder, il choisit).

**Étapes, dans l'ordre (une par une, accord du propriétaire entre chaque) :**
- [x] **12.2 Interface allégée (R2, R8).** Bouton ⚙️ en haut à gauche retiré (les Réglages restent dans le menu du nom
  du médecin) ; panneau « Rappels » retiré des Réglages et rappels retirés de « Messages envoyés » (toujours actifs,
  gardés côté serveur comme preuve).
  Fait (16/10) : `boutonReglages` et son CSS supprimés (menu de gauche et barre du téléphone) ; `panneauRappels`
  supprimé (réglage `rappels_actifs` et `fuseau` gardés côté serveur sans écran : le fuseau viendra du pays en
  12.8) ; `GET /patients/{id}/messages` ne renvoie plus les rappels (l'export légal, si) ; 6 textes devenus inutiles
  retirés des 6 dictionnaires. Tests réécrits (plus de ⚙️, Réglages par le menu du compte, rappel parti mais invisible
  et présent dans l'export). 1243 tests ; aperçu sans anomalie.
- [x] **12.3 PDF de présentation et de vente, 1re version en français (R5).** Écoute et transcription (temps et argent
  gagnés), Jarvis de A à Z, sécurité (ce qui est réellement en place), prix proposé. Tenu à jour à chaque étape.
  Fait (16/10) : `docs/presentation/presentation_fr.html` (source, 6 pages A4 : couverture, écoute de la consultation
  avec un exemple de calcul « 5 min × 20 consultations = 1 h 40 par jour », Jarvis de A à Z avec ses garde-fous,
  tout le cabinet, sécurité, tarif **349 ₪ / mois / médecin, 1 mois d'essai**, contact à remplir) →
  `python -m tools.presentation` → `MedScribe_presentation_fr.pdf` (captures prises dans un cabinet de démo jetable,
  bandeau « démo » masqué, données fictives dites en légende ; réponse de Jarvis = illustration de l'outil de résumé).
  Honnêteté : chiffres des dernières évals (24/24, 60/60), Claude (Anthropic) nommé, avocat au futur (« sera
  vérifiée »), SMS réels et fonctions à venir dans « En préparation ». `tests/test_presentation.py` (19 tests) :
  promesses demandées présentes, aucune affirmation fausse (« validé par un avocat », « HDS », « conforme »...), ce
  qui n'existe pas encore SEULEMENT dans « En préparation » (prouvé : « Zikaron » glissé dans Jarvis → test rouge),
  PDF à jour. À la fin de chaque étape concernée : déplacer la fonction de « En préparation » vers sa section et
  reconstruire le PDF.
- [x] **12.4 Mode « Manuel » (R7).** « Fichier audio » et « Texte » retirés ; « Manuel » : raison choisie (refus du patient
  / problème technique), PDF de consentement qui dit la vraie raison, consultation vide que le médecin remplit.
  Fait (17/10) : fiche patient avec deux onglets, « Enregistrer » et « Manuel » (en Manuel, la phrase de consentement
  et « Générer le compte-rendu » disparaissent). `POST /api/patients/{id}/consultations/manuelle` (`raison` :
  `refus` | `technique`) : brouillon vide `source = "manuel"`, rien d'enregistré ni d'envoyé à l'IA, PDF « Consultation
  sans enregistrement » (`consentement.sans_enregistrement`, `pdf.render_sans_enregistrement`) qui écrit la vraie
  raison, rangé à la place du consentement ; journal `sans_enregistrement` + `create_manuelle`. Page de consultation :
  « Notes de la consultation » écrites par le médecin (refusées pour une consultation enregistrée : sa transcription
  est ce qui a été dit), « Rédigée par le médecin : pas de contrôle de l'IA », bouton « Sans enregistrement » ; PDF
  du compte-rendu « rédigé par le praticien » (plus « avec l'assistance d'une IA ») ; validation refusée sans motif.
  La route « texte » reste côté serveur (tests, évals) mais n'est plus proposée au médecin. Démo : une consultation
  manuelle (patiente qui a refusé l'enregistrement). PDF de vente : le mode Manuel passe de « En préparation » à la
  page de l'écoute. 13 tests (`test_consultation_manuelle.py`). Aperçu : un clic se perdait parce que le script
  cliquait sur l'ancienne fiche encore affichée pendant le chargement de la nouvelle (défaut du script, pas de
  l'application) ; corrigé. 1276 tests ; aperçu sans anomalie.
- [x] **12.5 « Modifier » une consultation, même validée, avec historique (R6).** Compte-rendu, ordonnance et
  transcription corrigeables ; chaque ancienne version gardée et visible (date, heure).
  Fait (17/10) : bouton « Modifier » sur une consultation validée (`#/c/<id>/modifier`) : raison facultative,
  compte-rendu, ordonnance et transcription modifiables, « Enregistrer la modification » / « Annuler ».
  `POST /api/consultations/{id}/modification` : 409 pour un brouillon (il se modifie comme avant), motif obligatoire,
  rien d'ajouté si rien n'a changé ; sinon l'ancienne version (date, raison, compte-rendu, ordonnance,
  transcription) part dans `consultations.versions` (chiffré, 50 versions au plus), `modifiee_le` mis à jour,
  journal `modification`. Page : « Modifiée le … » sous le titre, « Historique des modifications (n) » en lecture
  seule. PDF du compte-rendu et de l'ordonnance : « Modifié le … ». L'export garde toutes les versions. Migration
  `c1d2e3f4a5b6`. Démo : une ordonnance corrigée (Ibuprofène 400 → 200 mg). PDF de vente : l'étape 4 le dit, la
  ligne sort de « En préparation ». 11 tests (`test_modification_consultation.py`) ; 1288 tests ; aperçu sans anomalie.
- [ ] **12.6 « Résumé médical (PDF) » pour le patient (R10).** Remplace « Exporter » (JSON) : identité, allergies,
  antécédents, traitements, groupe sanguin, poids / taille, 5 dernières consultations, derniers résultats validés ;
  dans la langue du patient.
  Fait (17/10) : bouton « Résumé médical (PDF) » sur la fiche à la place d'« Exporter » ; il ouvre le PDF dans un
  onglet. `GET /api/patients/{id}/resume-medical` (journal `resume_pdf` ; 404 pour un autre médecin ou un patient
  archivé) → `pdf.render_resume` : en-tête du cabinet, sexe, groupe sanguin, poids / taille (virgule décimale en
  français, espagnol, russe), médecin traitant, allergies, antécédents, traitements en cours (« Non renseigné. » si
  vide), les 5 dernières consultations validées non archivées (date, motif, diagnostic, médicaments ; jamais un
  brouillon), les 3 derniers documents reçus validés (titre, date, émetteur, valeurs avec normes, conclusion ; jamais
  « à relire »), zone de signature. Titres dans la langue des messages du patient, sinon celle du médecin ; le
  contenu reste tel que le médecin l'a écrit. L'export JSON garde sa route (pour les Archives, 12.13). PDF en hébreu
  vérifié à l'œil : deux défauts corrigés pour TOUS les PDF : l'hébreu dans une ligne en lettres latines sortait à
  l'envers (« ןיקת חווט ») ; une donnée isolée coupée en fin de ligne mettait sa parenthèse du mauvais côté. PDF de
  vente : le résumé est présenté comme disponible. 7 tests (`test_resume_medical.py`) + 2 (`test_pdf_langues.py`).
- [x] **12.7 Signature du médecin (R3).** Dessinée à l'écran ou photo (fond nettoyé), demandée à l'inscription
  (« plus tard » possible), modifiable dans « Mon compte », chiffrée, apposée comme un tampon sur ses PDF.
  Fait (17/10) : `app/signatures.py` : l'image (mêmes contrôles que la photo : format, taille, bombe ; partagés
  par `photos.ouvrir`) est nettoyée : couleur du papier estimée point par point (suit l'ombre d'une photo), seule
  l'encre reste, en bleu nuit, recadrée au plus juste, PNG transparent ≤ 900 x 300 (~6 à 30 Ko, ~0,2 s). Refusée
  si rien n'est signé (`serveur.signature_vide`) ou si ce n'est pas une signature sur une feuille blanche (plus de
  30 % d'« encre » : `serveur.signature_fond`). Colonne `doctors.signature` (migration `d2e3f4a5b6c7`) chiffrée
  (`EncryptedBytes`) et différée (pas déchiffrée à chaque requête). Routes `PUT/GET/DELETE /api/auth/signature`
  (journal `update_signature` / `delete_signature`). PDF : tampon de 6 x 1,8 cm au plus, du côté où commence la
  ligne (à droite en hébreu / arabe), bloc signature jamais coupé entre deux pages ; sur compte-rendu, ordonnance,
  certificats / courriers de Jarvis et résumé médical, jamais sur le consentement ni le PDF « sans
  enregistrement » ; sans signature, l'espace pour signer à la main reste. Interface : cadre de dessin (souris,
  doigt, stylet ; la page ne défile pas pendant la signature), « Importer une photo », page `#/signature` juste
  après l'inscription (« Plus tard », devient « Continuer » une fois enregistrée), panneau « Ma signature » dans
  « Mon compte » (le cadre se cache derrière « Changer ma signature »). 6 langues. PDF de vente : la signature
  passe dans « Sécurité ». 16 tests (`test_signature.py`), 6 erreurs glissées exprès toutes détectées ; aperçu :
  2 parcours ajoutés (dessin à la souris, « Changer »). À faire valider par l'avocat : la mention de l'ordonnance
  « Ne remplace pas une ordonnance officielle signée » alors qu'elle porte maintenant la signature.
- [ ] **12.8 Pays du médecin : Israël ou France (R1, R9).** Choisi à l'inscription (Israël par défaut) : fuseau,
  langue par défaut (hébreu), pays des téléphones, SMS seulement vers les numéros de ce pays.
- [ ] **12.9 Israël : patients et médecin.** Carte d'identité (ת״ז, chiffre de contrôle vérifié), caisse maladie
  (קופת חולים), numéro de licence du médecin.
- [ ] **12.10 Israël : médicaments.** Base officielle du ministère de la Santé israélien (vérification des ordonnances,
  autocomplétion, alertes de l'IA) ; éval payante (coût annoncé).
- [ ] **12.11 Israël : consentement, PDF et mentions légales en hébreu** (textes PROVISOIRES à faire relire par un
  avocat israélien).
- [ ] **12.12 Design (R11).** Page avec 3 styles à comparer, choix du propriétaire, puis application à tout le site.
- [ ] **12.13 Espace « Archives » (R4).** Bloc « Archives » dans les Réglages → espace marron clair : patients partis et
  consultations archivées entièrement consultables, désarchiver au choix (un patient ou une consultation), export
  complet pour les demandes légales.
- [ ] **12.14 Zikaron, l'agent des archives (R4).** Recherche dans les archives (« les consultations du jeudi 11 »,
  « celles de Pierre Parriet ») ; Jarvis n'y a pas accès ; éval payante (coût annoncé).
- [ ] **12.15 PDF de vente final** en hébreu (et anglais), avec les captures du nouveau design.

## Décisions (13/10/2026)
1. **Vrai produit à vendre** → la phase 6.3 (conformité) devient obligatoire avant le premier vrai patient.
2. **Marché : France** → base officielle BDPM, RPPS, sorties en français. Le support hébreu / base israélienne passe au second plan.
3. **Jarvis = argument de vente principal**, il doit être le plus intelligent possible. Mais **la base du produit**
   reste : le médecin enregistre la consultation → l'IA écoute, transcrit, résume → fichier (PDF ou autre).
   Ordre de travail : d'abord rendre ce socle fiable de bout en bout (phases 0 à 2), puis Jarvis sûr (3), puis Jarvis brillant (4+).
