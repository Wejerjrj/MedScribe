# MedScribe — notes pour Claude

Assistant de documentation médicale : le praticien dicte/enregistre la consultation → transcription (Whisper local)
→ Claude rédige un **brouillon** de compte-rendu + ordonnance → le praticien corrige et **valide** (verrouillage) → PDF.
Plus un copilote conversationnel « Jarvis » qui agit sur la base via tool use.

Langue du projet : **français** (code, commentaires, messages d'erreur, commits). Le plan de travail est dans `ROADMAP.md`.

## Stack
- FastAPI + SQLAlchemy 2 + Alembic ; SQLite en local, PostgreSQL en Docker.
- `app/llm/` (paquet, 18.5c : un module par sujet, liste dans `app/llm/__init__.py`) : transcription faster-whisper,
  compte-rendu via API Anthropic, Jarvis (`executer_commande_copilot`), audit pharmacologique. `from app import llm`
  puis `llm.nom(...)` marche ; une fonction qu'un test remplace se lit et se remplace dans SON module
  (`llm.transcription.transcrire_audio`, `llm.client._ask_claude`). `LLM_BACKEND=stub` = IA simulée (démo/tests sans clé). Tout appel à Claude passe par
  `_ask_claude()` (modèle `ANTHROPIC_MODEL`, défaut `claude-opus-5-5`, repli `fallbacks="default"`, erreurs → `LLMError`)
  et le texte se lit avec `_text()` (jamais `content[0]` : les réponses commencent par des blocs de réflexion).
  SDK `anthropic` 1.x : pas de `temperature`/`top_p`/`top_k`.
- `app/worker.py` : Celery + Redis traite l'audio en arrière-plan (statut `processing` → `draft` | `error`).
- `app/security.py` : scrypt, JWT HS256, limiteur de débit Redis (fail-open). Jeton (14.3e) : `ver` (révocation),
  `auth` = heure de la connexion, gardée au renouvellement (`/auth/refresh`) → session de `SESSION_MAX_HEURES` (12)
  au plus ; un jeton sans `auth` est refusé. Documentation de l'API fermée sauf `DOCS_API=true` ; derrière un
  proxy, `FORWARDED_ALLOW_IPS` (sinon HSTS jamais envoyé, limites de débit pour une seule adresse). En-têtes dans
  `main.security_and_logging` (CSP, COOP / CORP same-origin).
- `app/crypto.py` : colonnes `EncryptedText` / `EncryptedBytes` / `EncryptedJSON` (Fernet) pour toutes les données
  de santé. Rotation (14.3f) : `ENCRYPTION_KEY` chiffre, `ENCRYPTION_OLD_KEYS` relit ; `python -m app.rotation_cles`
  rechiffre (toute nouvelle colonne chiffrée est prise d'office). Audio en attente du worker (14.3f2) : chiffré sur le
  disque (`FichierChiffre` / `lire_chiffre`), déchiffré en mémoire seulement ; jamais de son en clair sur le disque. E-mail du patient (16.5b) : `email` chiffré + `email_empreinte` (HMAC « médecin|adresse », clé tirée de `ENCRYPTION_KEY`, posée par l'événement de `models.Patient`, jamais à la main) ; recherche par `routers.patients.patients_par_email` (toutes les clés connues : marche pendant une rotation, que `rotation_cles` termine en recalculant les empreintes, liste `rotation_cles.EMPREINTES`). E-mails reçus (16.5c) : `courriels.recevoir` est le SEUL point d'entrée (ne jamais créer un `Courriel` ailleurs) ; aucun HTML gardé ni affiché. Fournisseur SES (16.5h, `app/ses_reception.py`, `COURRIEL_BACKEND=ses`, guide `docs/messagerie_ses_fr.md`) : notification SNS crue seulement si signée (certificat téléchargé UNIQUEMENT de `sns.<région>.amazonaws.com`), de NOTRE rubrique et récente ; e-mail relu dans NOTRE seau S3 (jamais cru d'après la notification) puis effacé ; S3 en panne = 502 (AWS réessaie) ; un autre fournisseur = un adaptateur qui remplit `CourrielEntrant`. Envoi (16.5e1) : `courriels.envoyer` est le SEUL point d'envoi (adresse active du médecin, jamais de « Répondre à », limites 24 h par médecin et par destinataire via `destinataire_empreinte`, `COURRIEL_ENVOI` = simulation | smtp | ses ; `app/ses.py` = API SESv2 signée AWS v4 à la main, vérifiée sur les exemples officiels) ; `envoi` = simule / envoye / echec (échec gardé, jamais levé) ; réponse du médecin (16.5d) : `courriels.repondre` (expéditeur vérifié, à son « De : » seulement) passe par lui ; un e-mail de patient archivé n'est ni rattaché ni listé. E-mails aux patients (16.5e2, `app/courriels_patients.py`) : accord e-mail exigé (`adresse_du_patient`), AUCUNE donnée médicale ; PDF par lien sécurisé (16.5e3, `app/liens.py`, `routers/liens.py`) : jeton gardé HACHÉ seulement (l'historique « Envoyés » garde le lien masqué, `texte_garde`), ת״ז + 5 essais, 14 jours, révocable, page publique `/document/<jeton>` + `static/document.js` ; le jeton ne doit jamais entrer dans un journal (`journaux.masquer_jetons`, appliqué aux journaux d'accès). Jarvis et la boîte (16.5f) : `lire_messagerie` seul (lecture, jamais les pourriels, ne marque pas lu) ; après lui, la boucle de `_executer_commande_copilot` refuse tout outil hors `llm.OUTILS_LECTURE` pendant le même tour (un e-mail ne fait jamais agir Jarvis) : un nouvel outil qui ne change rien doit y être ajouté. Prise de rendez-vous en ligne (16.7, `app/prise_rdv.py`, `routers/prise_rdv.py`, pages `static/rdv.html` + `rdv.js`) : lien public au hasard ; créneaux = heures d'ouverture − TOUS les rendez-vous du médecin − demandes tenues (code à 6 chiffres, 10 min, 5 essais) ; rendez-vous `source = « en_ligne »`, jamais rattaché seul à un dossier ; jetons de demande et d'annulation hachés et masqués dans les journaux ; dates SQLite : `database.pour_requete` convertit en UTC AVANT d'ôter le fuseau (18.5d : toute date lue en base passe par `database.en_utc`, toute date comparée en SQL par `pour_requete`). Écoute en direct (14.3g) : `flux.verrou` = verrou local + verrou Redis (SET NX EX, rendu seulement si c'est le nôtre) ; les tests ont un Redis injoignable instantané (`conftest.verrou_sans_redis`, une vraie connexion refusée coûte ~2 s sous Windows). Journal des accès (14.4a) : `audit.log` ; scellé par une chaîne HMAC (`audit.sceller` / `verifier` / `purger`, tâche horaire du worker) ; une nouvelle colonne ou action n'a rien à faire. Sauvegardes (14.4c) : `app/sauvegarde.py`, copie chiffrée + relue chaque nuit si `BACKUP_DIR`. Incidents (14.6) : `app/alertes.py` détecte toutes les 15 min (accès en masse, rafale d'échecs, journal altéré) → journal + `ALERT_WEBHOOK_URL` ; procédure `docs/securite/incident_*.md`. 2FA (14.3e2) : `DOUBLE_AUTH_OBLIGATOIRE` (vrai par défaut, faux dans les tests, démo exemptée) : `security.current_doctor` refuse (403 `serveur.double_auth_requise`) tout sauf `ROUTES_SANS_2FA` tant que `totp_enabled` est faux ; le front montre alors le seul écran `renderDoubleAuthObligatoire` (`me.double_auth_requise`). Journaux : `app/journaux.py` (installé par
  `app/__init__.py`) retire les messages d'exception et les paramètres d'adresse : ne jamais journaliser une donnée.
- Dossier patient **permanent** (allergies, antécédents, traitements de fond, mesures, ת״ז) ≠ consultation (le jour
  même). L'IA lit le dossier via `llm.dossier_medical(patient)` (audit pharmaco, Jarvis) ; ne pas remettre de champ
  « antécédents » dans le compte-rendu (`historique_medical` ne subsiste que pour les anciens comptes-rendus).
- Mémoire patient de Jarvis : **pas de base vectorielle** (décision du 13/10/2026). L'historique est relu dans PostgreSQL
  (consultations validées, déjà chiffrées, isolées, effacées en cascade) et donné à Claude. Ne pas réintroduire ChromaDB/torch.
- `app/routers/medicaments.py` : **le registre israélien est la seule base** (étape 13.5a, `REGISTRE`) :
  `app/data/medicaments_il.txt` (~11 000 noms : marques anglaises et hébraïques + substances actives du registre du
  ministère de la Santé, `python -m app.data.maj_israel`) ; ne jamais l'éditer à la main. Autocomplétion et
  `est_medicament_valide(nom)` : alertes du brouillon (`check_grounding(ex)`), outils de Jarvis, ajout à la main dans
  l'ordonnance (`GET /api/medicaments/verifier`, 18.3b), pour TOUS les
  comptes (plus de paramètre `pays`). `ETRANGERES` = listes d'autres pays seulement RECONNUES, jamais proposées ni
  acceptées : `app/data/marques_francaises.txt` = BDPM figée le 18/10/2026 (choix du propriétaire, plus de mise à
  jour ni d'autocomplétion) → `marque_etrangere(nom)` (« Doliprane » → Jarvis propose « Paracetamol »). Avant
  elle, `ETRANGERES["Israël"]` = marques RETIRÉES du registre (13.8b, `medicaments_il_retires.txt`, fiches annulées,
  même script) : « Prozac » → « Fluoxetine » ; texte du refus dans `PROVENANCES`. `maj_israel` refuse une liste trop
  courte OU sans un `ESSENTIELS` (13.8a) et contrôle tout avant d'écrire ; fichiers écrits en fins de ligne Unix.
  Mise à jour automatique (13.8c) : tâche Celery `maj_registre_israel` (dimanche 1 h UTC) → `maj_israel.mettre_a_jour`
  dans `MEDICAMENTS_MAJ_DIR` (volume Docker `medicaments`, API + worker) ; l'API lit la plus récente des listes
  (`medicaments.plus_recente`, date de l'en-tête) et la relit seule (`rafraichir`, au plus toutes les 10 min ; dans un
  test, `rafraichir(force=True)` et remettre la liste livrée à la fin). Ne jamais tenir une copie de `REGISTRE.index`. Le prompt
  du compte-rendu (`CONSIGNE_MEDICAMENTS_ISRAEL`) et la règle 15 de `JARVIS_REGLES` demandent les noms du registre
  en lettres latines (« Acamol », « Amoxicillin »). Marques dites en hébreu : leur forme latine exacte
  vient de `app/data/medicaments_il_marques.txt` (même fiche du registre, `marques_entendues`, bloc après la
  transcription, étape 13.1f3b). Le dossier du patient (`dossier_medical`) va aussi au compte-rendu et aux notes, APRÈS
  la transcription (`bloc_dossier`, 13.1f3c) : reconnaître un nom déformé par Whisper, jamais une source de faits. Chaque ligne de ces listes porte aussi les
  molécules du médicament après une tabulation (étape 12.10c : substances du registre ; `CIS_COMPO_bdpm.txt`
  pour la liste française figée) ; `medicaments.substances(nom)` = molécules communes à TOUS les produits qui commencent
  par ce nom ; `app/doublons.py` signale la même molécule deux fois (alerte du brouillon, résultat des outils
  ajouter / modifier un médicament de Jarvis) avec la dose totale par jour seulement si elle se lit sans doute.
- Cache de prompt de Jarvis (`llm.JARVIS_REGLES`, `JARVIS_TOOLS`) : **aucun contenu variable** (patient, médecin, date)
  dans les règles ni dans les outils, ordre des outils fixe ; ce qui change va dans le dernier bloc système. Sinon le
  cache casse et le coût par message est multiplié par ~4 (`tests/test_cache_jarvis.py` le vérifie).
- Front : `app/static/js/*.js` (18.5b : un fichier par écran, scripts classiques chargés dans l'ordre de `index.html`,
  variables partagées ; `noyau.js` d'abord, `demarrage.js` en dernier ; un nouveau fichier s'ajoute à `index.html`),
  JS sans dépendance, **jamais d'innerHTML** (helper `h()`), CSP stricte. Les tests lisent ces scripts bout à bout
  (`tests/interface.py`, `source_js()`).
- Enregistrement continu (17.5) : une écoute en direct survit au changement de page (`enregistrementGlobal` = le
  panneau `recorderPane` vivant + patient) ; la fiche quittée ne fait `reset()` que si `!rec.actif()` ; la fiche
  rouverte reprend ce panneau et le `rebrancher()` (callbacks de la nouvelle page, jamais ceux d'une page détachée) ;
  barre `majBarreEnregistrement` (toutes les 500 ms) ; déconnexion = `arreterEnregistrementGlobal()`. Un seul
  enregistrement à la fois. Écoute en direct en WebM (Chrome, Safari ≥ 18.4) ou en MP4/AAC fragmenté (Safari d'iPhone
  plus ancien, 18.7b : `flux.debuts_de_morceaux` choisit Clusters ou fragments `moof` d'après l'en-tête) ; autre
  format : ancien mode d'un seul fichier, coupé en quittant la fiche.
- Site installable et notifications (18.7a, 18.7g) : `/manifest.webmanifest` et `/sw.js` servis à la racine ; le
  service worker ne met RIEN en cache sauf la page hors ligne (jamais l'API). Notifications : `app/push.py` (Web Push
  RFC 8291 + VAPID écrits à la main, vérifiés sur la RFC) ; `push.prevenir(doctor_id, sujet)` APRÈS le commit, sujets
  fixes de `push.SUJETS` (texte sans nom ni donnée médicale) ; seuls les services de `adresse_permise` sont appelés.
- Fermeture du compte du médecin (18.7h, `app/fermeture.py`, `POST /api/auth/fermeture`, panneau `panneauFermeture`) : accès
  coupé tout de suite (connexion refusée par `login` et `current_doctor`, pages / liens / espaces patients fermés, plus de
  rappels) ; **rien n'est effacé** (délai `COMPTE_GRACE_JOURS`, puis avis de l'avocat) : ne jamais ajouter d'effacement
  ailleurs que dans ce module (un test lit son code). Rouvrir : `python -m app.fermeture --rouvrir <e-mail>`.
- Espace patient (17.9, `app/espace_patient.py`, `routers/espace_patient.py`, `llm/jarvis_patient.py`, page `static/patient.html` +
  `patient.js` + `patient.css`, écran du médecin `static/js/espace.js`) : **éteint par défaut** (`ESPACE_PATIENT`, la démo
  l'allume ; avocat d'abord, `docs/lancement_fr.md` question 11). Le patient entre par `/patient/<lien>` (lien au hasard, remplaçable,
  n'ouvre rien seul) avec **son ת״ז + un code à 6 chiffres** envoyé aux coordonnées DU DOSSIER (jamais à une adresse tapée) ;
  session JWT à **clé séparée** (`espace_patient.cle_session`, `typ = patient`) : un jeton de médecin n'ouvre aucune route du
  patient ni l'inverse. Ce qu'il voit = la **liste blanche** `espace_patient.vue_dossier` (validé seulement : jamais transcription,
  brouillons, alertes IA, notes, tâches, e-mails) : toute nouvelle information du dossier n'apparaît chez lui que si elle y est
  ajoutée. Lecture seule (un test lit l'OpenAPI : seules les routes `demandes`, `session`, `deconnexion`, `jarvis` écrivent) ;
  « demander une modification » = `DemandePatient` pour le médecin. Jarvis du patient : **aucun outil**, règles fixes « expliquer,
  jamais conseiller », dossier en données, quota, échanges chiffrés lisibles du médecin. Routes `/api/patient/...` : isolation
  par la session du patient (testée dans `tests/test_espace_patient_dossier.py`, exclues de l'énumération de `test_isolation`).
  Fixtures `facteurs` / `invite` / `session` dans `tests/espace.py` (plugin de `conftest`). Aperçu : `python -m tools.apercu_espace`.
- Agenda (`app/routers/agenda.py`) : rendez-vous stockés en **UTC** ; le navigateur envoie son fuseau (`?fuseau=`,
  le PC de dev est à l'heure d'Israël !) et des heures exactes (`toISOString`) ; « aujourd'hui » se calcule dans ce
  fuseau (Israël par défaut : `config.FUSEAU` = Asia/Jerusalem depuis 13.5b, aussi pour la date des PDF). Ne jamais comparer des heures sans fuseau. « Maintenant » passe toujours par
  `agenda.maintenant(fuseau)` (agenda, tâches `app/routers/taches.py`, date du jour de Jarvis) : une seule horloge,
  fixée dans les tests.
- Outils de Jarvis : le mode `strict` est réservé à `llm.OUTILS_STRICTS` (écriture de contenu médical). L'API
  limite les outils stricts (20 au plus ET une grammaire compilée de taille bornée : erreurs 400 le 14/10) et le faux
  serveur des tests ne le voit pas : tout ajout à `OUTILS_STRICTS` se vérifie par UNE requête réelle (refusée = non
  facturée). Les arguments de tous les outils sont revérifiés par `llm._arguments_invalides`.
- Réponses de Jarvis : jamais d'identifiant interne (« ID 3 », « n°12 ») écrit au médecin (règle 12) ; l'éval le
  refuse dans tous les scénarios (`IDENTIFIANT_INTERNE`). Une action de Jarvis qui porte `patient_id` dans son payload
  emmène le médecin sur ce dossier : ne pas en mettre pour une action qui ne doit pas naviguer (tâche, recherche).

## Carte du projet
Dans `docs/CARTE_PROJET.md` (ce que fait l'application et dans quels fichiers) : **ne pas la lire en entier**,
y chercher (grep) le module ou l'écran de l'étape, puis lire seulement ces lignes.

## Nouvelles demandes du propriétaire
**Décision du 18/10/2026 (phase 13 de la ROADMAP)** : le produit est vendu en **Israël seulement** ; la France
(cabinet de démo, RPPS, NIR, consentement français, colonne du pays…) est retirée du produit (13.2 à 13.5d ; les
évals en 13.6) : ne plus rien ajouter pour la France. Les **6 langues** de l'interface restent (médecins israéliens francophones,
russophones, arabophones…). Évals : accord du propriétaire quel que soit le coût, mais **toujours le prévenir
du coût AVANT** (il vérifie le solde du compte).
**Modèles d'IA (choix du 18/10)** : pour la vente, le MEILLEUR modèle quel que soit le coût (il augmentera le prix) ;
pour tout ce qui est essai / mise au point, presque rien à payer. Donc tout modèle est un réglage (`ANTHROPIC_MODEL`,
`NOTES_MODEL`...), jamais écrit en dur ; tests = faux serveur, démo = IA simulée, essais réels et mise au point des
évals = Haiku 5.5, vérification finale seulement sur le modèle de vente (coût annoncé avant). Fable 5.1 (le plus
capable) exige 30 jours de rétention chez Anthropic : choix final avec l'avocat en 14.5.
**Carte graphique (phase 15, demandée le 20/10, « très important »)** : tout ce qui a été réglé pour le portable sans
carte graphique (modèles turbo, `base` pour la langue, seuils, 8 cœurs, paquets de 30 s, son effacé tout de suite...)
est listé dans la phase 15 de la ROADMAP avec les chiffres à battre : la refaire vers la fin, avant de clôturer. Tout
nouveau réglage choisi « parce que le portable est lent » doit y être ajouté.
**Sécurité (phase 14, demandée le 18/10, « très important »)** : niveau exigé par la loi israélienne (amendement 13,
règlements de 2017 sur la sécurité des données, circulaires du ministère de la Santé) ; **aucun vrai patient avant la
fin de la phase 14** ; ne jamais écrire « conforme » ou « validé par un avocat » tant que ce n'est pas vrai.
Les écrire d'abord dans `ROADMAP.md` (nouvelle phase, étapes numérotées, en reprenant ses mots), poser une question
seulement si un choix lui revient vraiment (avec une option recommandée), puis les faire **une par une** avec la
méthode ci-dessous. Il veut un résultat soigné (« parfait ») plutôt que rapide, et des explications en français simple.

## Invariants à respecter
- Isolation par médecin : tout accès passe par `get_patient_or_404` / `_get_consultation` (même 404 qu'un id inexistant).
- Aucune donnée médicale en clair en base, dans les logs ou dans `audit_logs`.
- Une consultation `validated` ne se modifie plus par le PATCH ; PDF seulement si validée. Deux exceptions : des
  **compléments datés** s'y ajoutent (`POST /consultations/{id}/complements`), jamais modifiés ni supprimés ; et une
  **correction** (`POST /consultations/{id}/modification`, étape 12.5) qui range d'abord l'ancienne version dans
  `consultations.versions` (chiffré). Rien n'est jamais effacé du dossier médical.
- Chaque action métier écrit une ligne d'audit (`app.audit.log`, commit par l'appelant).
- `prompt_version` ≤ 10 caractères, `model` ≤ 60 (contrainte PostgreSQL).
- L'IA ne doit rien inventer : citations mot pour mot vérifiées par `check_grounding`.

## Commandes
```bash
pip install -r requirements-dev.txt
ruff check .
pytest --cov=app
python -m pip_audit -r requirements.txt -r requirements-dev.txt   # failles connues des bibliothèques (14.3a)
alembic upgrade head && uvicorn app.main:app --reload
docker compose up --build          # api + worker + postgres + redis
python -m evals.run_eval --repeat 3                     # comptes-rendus (vraie API, payant)
python -m evals.jarvis_eval --repeat 3 --only <ids...>    # Jarvis (vraie API, payant)
python -m evals.document_eval --repeat 2                 # documents reçus (vraie API, payant)
python -m evals.zikaron_eval --repeat 2                  # Zikaron, agent des archives (vraie API, payant)
python -m evals.ecoute_eval [--modele claude-haiku-5-5]  # écoute en direct : notes + compte-rendu (vraie API, payant)
python -m evals.ecoute_eval --son --sans-ia [--whisper <modèle>]  # vrai son → vrai Whisper, sans Claude (gratuit, lent)
python -m evals.ecoute_eval --comparer                    # modèles de Whisper côte à côte (evals/ecoute_son_comparaison.md)
python -m app.modeles                                   # télécharge les modèles de Whisper (~3 Go, une fois)
python -m tools.demo [--reset]                          # démo complète du cabinet israélien (demo.db, IA simulée, :8001)
python -m tools.video                                   # vidéo de présentation en hébreu → docs/video/ (~10 min, gratuit)
```
Sous Windows, préfixer les scripts Python qui affichent des accents par `PYTHONIOENCODING=utf-8`.

## Méthode de travail (demandée par le propriétaire)
- **Commencer chaque session par `ROADMAP.md`** : état, actions en attente côté propriétaire, prochaine étape.
  Toutes les étapes faites sont dans `ROADMAP_archive.md` (~390 Ko) : ne jamais la lire, y chercher (grep) un
  numéro d'étape seulement si le code ou une question y renvoie.
- **Économiser les tokens** (demande du propriétaire, 17/10 puis 24/10) : une session par étape (il fait `/clear`
  après le résumé) ; lire seulement les parties utiles des gros fichiers (modules de `app/llm/` et de `static/js/`,
  `docs/CARTE_PROJET.md` : grep puis lecture ciblée) ; ruff + tests de l'étape d'abord, la suite complète **une
  seule fois** à la fin ; ne regarder que 2 ou 3 captures de l'aperçu (l'écran modifié, une en hébreu ou sur
  téléphone) et le PDF seulement s'il a changé.
- **Garder `ROADMAP.md` court (~25 Ko au plus)** : la note d'une étape cochée tient en 2 à 4 lignes ; quand une
  étape ou une phase est terminée, son détail part **tel quel** dans `ROADMAP_archive.md` (il n'en reste qu'une
  ligne). « Où on en est » reste un résumé de quelques lignes, jamais un historique.
- **Modèle conseillé pour chaque étape** (demande du propriétaire, 24/10) : toute étape écrite dans la ROADMAP
  porte **🤖 Sonnet** ou **🤖 Opus**, et la proposition de l'étape suivante le rappelle (« prochaine étape : 14.3g,
  🤖 Sonnet ») : il change de modèle avant de la lancer. **Opus** : chiffrement, sécurité, risque de perte de
  données, architecture, concurrence, prompts de Jarvis / des comptes-rendus, revue complète, textes de vente ou
  juridiques, défaut que Sonnet n'a pas su corriger. **Sonnet** : tout le reste (étape bien décrite, écran, tests,
  documentation, mesures, changements mécaniques). Si, en cours d'étape sur Sonnet, elle se révèle plus délicate
  que prévu : s'arrêter et le dire (« passe sur Opus pour la suite »).
- **Une étape de la ROADMAP à la fois** : coder → tester → cocher l'étape dans ROADMAP.md avec une note (ce qui a
  été fait, chiffres, limites) → **un commit** en français expliquant le pourquoi → résumé au propriétaire →
  proposer l'étape suivante (avec son 🤖 modèle) et attendre son accord.
- Prouver un bug par un test qui échoue avant de le corriger ; un bug connu non corrigé = `xfail(strict=True)`.
  Pour une fonctionnalité aussi : écrire les tests, **les voir échouer**, puis coder.
- Un échec d'éval se lit avant d'être corrigé : vérifier si c'est Jarvis ou le vérificateur qui se trompe (faux
  négatif déjà vu le 14/10), et le dire honnêtement au propriétaire.
- **Les évaluations appellent la vraie API et coûtent de l'argent : toujours annoncer le coût et demander l'accord**
  avant de les lancer (`--only` pour ne rejouer que quelques cas). Les tests, eux, n'appellent jamais la vraie API
  (faux serveur Claude : fixture `claude` de `tests/conftest.py`).
- Toute modification du prompt d'extraction → incrémenter `PROMPT_VERSION` puis re-mesurer.
- **PDF de vente** (`docs/presentation/presentation_{fr,he,en}.html` + `presentation.css` →
  `python -m tools.presentation [fr|he|en]`, étapes 12.3 et 12.15) : **GELÉS jusqu'à 12.15e** (décision du
  propriétaire, 20/10 : « finir le projet et après construire le PDF de vente », trop de changements d'ici là). Ne
  plus les modifier ni les reconstruire à chaque étape ; ne pas réparer `tools.presentation` s'il casse, ni ses
  tests liés aux données de la démo : tout est refait en une fois en 12.15e. Ils décrivent encore l'ancien produit
  (France comprise) : à ne pas envoyer aux médecins d'ici là. En 12.15e : les trois langues, n'y écrire que ce qui
  est vrai, même plan et mêmes listes (test), une page qui déborde est refusée à la construction et par les tests.
- Nouvelle colonne → migration Alembic écrite à la main, testée en montée/descente + `alembic check` sur une base
  jetable, puis appliquée à la base locale (`alembic upgrade head`).
- Front : `tests/test_frontend.py` vérifie la syntaxe des scripts de `static/js` ; **après toute modification de l'interface, lancer
  `python -m tools.apercu_ui`** (démo jetable, IA simulée, gratuit) puis **regarder les captures** (`apercu_ui/`,
  4 largeurs) : l'outil signale texte cassé, débordement horizontal et erreurs JS, mais pas un écran laid ou confus.
  Le micro, le vrai téléphone (2FA) et l'envoi d'e-mails restent à valider par le propriétaire.

## Pièges connus de cet environnement (Windows + OneDrive)
- Pour modifier du code contenant `\n` ou des antislashs, utiliser l'outil d'édition, **pas** un script Python dans
  un heredoc bash (les `\n` y deviennent de vrais retours à la ligne et cassent les chaînes).
- La console peut être en page de codes hébraïque (cp1255) : un `print` d'accent (« é ») y plante. Lancer les
  outils (`tools.apercu_ui`, `tools.presentation`) avec `PYTHONIOENCODING=utf-8` (vu le 18/10 en 12.15b).
- OneDrive peut verrouiller un fichier pendant un test (`OSError: [Errno 22]`) : relancer.
- Le port 6379 peut être tenu par Docker Desktop sans répondre : les tests ne dépendent d'aucun Redis réel.
- Avant d'arrêter un processus par son port, vérifier son nom (un `Stop-Process` a déjà tué Docker Desktop).
- Un serveur `uvicorn` lancé pour un test (sans `--reload`) doit être **arrêté à la fin** : resté ouvert, il garde
  l'ancien code Python mais sert l'interface à jour → écrans cassés (bug 11.1 : serveur du 13/10 encore actif le 14/10).
  L'interface l'annonce désormais (bandeau « redémarrez-le », `code_a_jour` dans `/api/config`).
- Pendant `tools.apercu_ui`, ne modifier **aucun fichier .py de `app/`** : l'empreinte du code change et l'aperçu signale à
  tort « redémarrez le serveur » (vu le 26/10) ; pas de nouvelle migration non plus (la base paraît « pas à jour », vu le 27/10). Pour lancer la suite complète en travaillant à côté : une copie par
  `git -c core.longpaths=true worktree add --detach <dossier> HEAD` (noms de fichiers longs sous Windows).
- Après une nouvelle migration, **mettre à jour la base locale** (`alembic upgrade head`) : elle était restée avant
  la table des tâches (10.9) jusqu'au 14/10. L'interface le signale aussi (`base_a_jour` dans `/api/config`).
