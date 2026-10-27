# MedScribe — plan de travail

On coche au fur et à mesure. Une étape = un commit propre. **Ce fichier est la source de vérité de l'avancement** :
une nouvelle session commence par le lire (avec `CLAUDE.md` pour la méthode de travail).

## Où on en est (mis à jour le 28/10/2026, au matin, après la nuit en autonomie)

- **Fait** : phases 0 à 14 (sauf 12.15e, 14.8), 16 (sauf 16.5h), 17 (sauf 17.1b, 17.9, 17.10), **18 sauf 18.6 et la suite
  de 18.7** (architecture exemplaire : 18.5a-f), **phase 19** (améliorations de 18.3 : renouveler l'ordonnance, aussi par
  Jarvis, médicaments fréquents, envoi expliqué, menu « ⋯ », pastille des rendez-vous en ligne, accueil calme, export en
  arrière-plan). GitHub à jour. ~2 950 tests gratuits verts.
- **Vidéo, 2ᵉ version (20.5)** : `docs/video/medscribe_presentation_he.mp4` (4 min 24), à regarder.
- **En attente de toi** : choix faits pour toi (sections ⏳ et 🌙 ci-dessous) ; 17.9 espace patient (+ avocat) ; 18.7 compte Apple ; essayer 17.5 avec ton vrai micro ; fermer les vieux serveurs 8001-8003.
- **iPhone (absence du 28/10)** : 18.7a site installable, 18.7b écoute en direct sur Safari, 18.7g notifications : faits.
  **Essai du 28/10 au soir** : site installé sur ton iPhone par un tunnel Cloudflare (la « vérification VPN » venait d'une
  adresse mal tapée : sites d'arnaque, sans lien avec MedScribe). Corrigés après l'essai : la page remonte en haut au
  changement d'écran ; pages et scripts revérifiés à chaque ouverture (hors ligne : vraie page « pas de connexion ») ;
  barre d'actions de la consultation sur deux colonnes (26 % → 17 % de l'écran), rond de Jarvis dans sa case vide.
  Vérifié en Chrome « iPhone » (WebKit introuvable sur ce réseau). Reste ✋ : notifications et écran verrouillé sur le
  vrai iPhone ; puis 18.7c (compte Apple, Mac) avant l'application.
- **Docker (28/10)** : testé en réel, sain (API :8000, worker, beat, PostgreSQL, Redis) ; il reste à créer un compte
  sur http://localhost:8000 (2FA). Anciens conteneurs du prototype « medscribe-core » supprimés (volume gardé).
- **Ensuite** : 18.7c-f (application), 17.9, 17.10 ; la vente (17.1b, 14.8, phase 15,
  12.15e) quand tu la décides. Aucun vrai patient avant la fin de la phase 14.

## Quel modèle pour chaque étape (demande du propriétaire, 24/10/2026)

Chaque étape ouverte porte **🤖 Sonnet** ou **🤖 Opus** : le propriétaire choisit le modèle (`/model sonnet` ou
`/model opus`) avant de lancer l'étape. Toute nouvelle étape écrite ici reçoit sa marque (règle dans `CLAUDE.md`,
« Méthode de travail »).

## ⏳ Pendant ton absence du 28/10 (« continue tout seul ») : choix faits pour toi, à confirmer
- Argent dépensé : **0 $** (aucune IA payante).
- Vidéo 20.2 : textes de la carte « sécurité » limités à ce qui est vrai (« אבטחת מידע בכל שכבה », journal « חתום — כל
  שינוי מתגלה » au lieu de « impossible à modifier » ; jamais « conforme ») ; boîte mail du médecin de la vidéo
  `dr.gibli@…` ; la vidéo n'est pas dans git (13 Mo à chaque version ; une commande la refait).
- Trouvés en tournant la vidéo : 20.3 (faux avertissement de la démo, corrigé) et 20.4 (couleur de la page de
  rendez-vous, faite avec ton accord).
- 20.5 : les agents montrés sont seulement les 6 qui existent ; « סוכן התרופות » décrit ce qu'il fait vraiment
  (allergies, interactions dangereuses, doublons ; pas un contrôle des doses).

## 🌙 Nuit du 27 au 28/10 (tu dormais, « fais ce que tu recommandes ») : choix faits pour toi, à confirmer
- Argent dépensé cette nuit : **≈ 0,002 $** (une éval de Jarvis sur Haiku pour 19.1b), sur tes 0,10 $.
- 18.5c : `tests/__init__.py` ajouté (correction d'un vieux défaut des tests, aucun effet sur le site).
- 18.7 : étude écrite sans rien acheter ; je conseille le site installable puis une application « coque » (Capacitor).
- Phase 19 créée : les améliorations de 18.3 sans ✋, faites dans l'ordre de valeur (liste plus bas).
- 18.5d : seuls les vrais doublons ont été rassemblés ; laissés tels quels car différents en réalité : l'empreinte des
  demandes de rendez-vous (jeton + code : la changer rendrait illisibles les demandes en cours), les messages
  « introuvable » de Zikaron, la consultation manuelle de la démo.

## 🌙 Nuits du 26 et du 27/10 (phase 16 et phase 18) : choix faits pour toi, à confirmer
Texte mot pour mot : `ROADMAP_archive.md`, « Nuits du 26 et du 27/10 » (messagerie et e-mails, page de rendez-vous,
`docs/BUSINESS.md` retiré, vieux serveurs 8001-8003 à fermer, ≈ 0,13 $ dépensés en tout).

## Choix faits pour toi avant le 26/10 (à confirmer ; texte complet : `ROADMAP_archive.md`, « Choix faits pour toi »)
- 24-25/10 : **2FA obligatoire** pour tous les vrais comptes (`DOUBLE_AUTH_OBLIGATOIRE=false` pour revenir en arrière) ; session
  de **12 h** au plus ; clé de l'audio gardé sur le poste tirée au hasard par médecin ; journal des accès gardé **7 ans** et
  scellé chaque heure ; sauvegardes chiffrées avec la même clé, 14 copies ; alertes à 30 dossiers ouverts / 20 échecs de
  connexion en 15 min ; textes juridiques en brouillon seulement (aucun point de droit inventé).
- 20-21/10 : documents de Jarvis dans la **langue du compte** sauf demande ; marques retirées du registre (« Prozac »)
  reconnues comme « Doliprane » ; écoute coupée : audio gardé 48 h sur le poste, 7 jours sur le serveur ; niveau de sécurité
  visé : **élevé** (à confirmer par l'avocat).

## Phase 16 — demandes du 26/10/2026 (faite sauf 16.5h ; détail mot pour mot : `ROADMAP_archive.md`)
Messagerie du médecin (adresse MedScribe), envois aux patients (PDF par lien sécurisé), Jarvis qui lit la boîte, page
publique de prise de rendez-vous : tout tourne **en simulation** tant qu'aucun fournisseur n'est branché.
- [x] **16.5h Adaptateur du fournisseur** 🤖 Opus (fait la nuit du 28/10, fournisseur **Amazon SES à Tel-Aviv** = ma
  recommandation) : `app/ses_reception.py`, `COURRIEL_BACKEND=ses` ; notification SNS vérifiée (certificat d'AWS seulement,
  notre rubrique, âge), e-mail relu dans notre seau S3 puis effacé, 58 tests (faux AWS, vrai RSA ; signature S3 = exemple
  officiel d'AWS). ✋ Reste à toi : domaine + compte AWS + essai réel, pas à pas dans **`docs/messagerie_ses_fr.md`**.
- ✋ **Mode (b), Gmail / Outlook du médecin trié par Jarvis** : bloqué jusqu'à l'avis de l'avocat. Messagerie entre médecins : plus tard.

## 🆕 Phase 17 — demandes du 27/10/2026 (au réveil ; à faire une par une, avec ton accord)

Tes mots (extraits) : « je veux un résumé complet de tous les prix avant de m'engager » ; « un calendrier qui apparaît et
chaque jour que le client appuie apparaissent les heures disponibles » ; « chaque client aura lui aussi un compte avec
toutes ses informations… le docteur n'a rien à cacher… Jarvis qui connaît tout sur lui… le patient ne peut changer aucune
information, un bouton modifier envoie un message au docteur » ; fiche du patient « en désordre », « plein de lignes qui
ne servent à rien » ; « l'enregistrement en continu jusqu'à ce que le docteur l'arrête » ; « un résumé hyper long de toutes
les fonctionnalités… tu testes que tout marche en vrai… les étapes pour vérifier moi-même ».
Ordre conseillé : 17.1 d'abord (tu as besoin des prix pour décider), puis les retouches d'écran, puis les gros morceaux.
**Tes réponses du 27/10 = décisions** : le patient voit **tout ce que tu as validé** (jamais les brouillons ni les notes en
direct de l'IA) ; **tu l'invites** (lien par SMS ou e-mail, code SMS à la connexion) ; son Jarvis explique **tout son
dossier, sans avis médical** (« demandez à votre médecin ») ; consultation manuelle : **plus de question ni de PDF**.

- [x] **17.1 à 17.8 faites** (prix `docs/couts_fr.md`, calendrier de rendez-vous, fiche rangée avec photo, consultation
  manuelle simplifiée, enregistrement continu, date de l'accueil, petites lignes allégées, Jarvis qui lit la
  transcription ; détail mot pour mot : `ROADMAP_archive.md`). ✋ 17.5 à essayer avec ton vrai micro.
- [ ] ⏸ **17.1b Décider du prix de vente et du modèle d'IA** (reportée : le propriétaire ne lance pas la vente pour l'instant, 27/10) 🤖 Opus (avec toi, d'après `docs/couts_fr.md` §6) : prix mensuel,
  forfait de consultations, Sonnet pour les notes en direct (à remesurer), SMS en option.
- [ ] **17.9 Espace patient (« côté client »)** 🤖 Opus — plan écrit la nuit du 28/10 (tu m'as laissé trancher) ; **éteint par
  défaut** (`ESPACE_PATIENT=false`, allumé en démo) tant que l'avocat n'a pas répondu (✋, questions dans `docs/lancement_fr.md`).
  Décisions : le patient voit **ce que tu as validé** (identité, dossier permanent, consultations validées avec ordonnance et
  PDF, documents du dossier, rendez-vous à venir) ; **jamais** transcription, brouillons, notes en direct, alertes de l'IA,
  tâches, e-mails ; il ne modifie rien. Page à son adresse `/patient/<lien>` (lien au hasard, un par médecin, remplaçable ;
  il n'ouvre rien tout seul) ; connexion = **ת״ז + code reçu par SMS** (ou e-mail), 5 essais par code, session de 30 min
  (8 h au plus), séparée de celle du médecin ; invitation par toi (SMS ou e-mail, accord déjà coché), révocable.
  « Demander une modification » = message au médecin (écran du dossier + pastille + notification sans contenu).
  Jarvis du patient : explique son dossier, **aucun avis médical** (« demandez à votre médecin »), aucune écriture, quota
  par jour ; ses échanges sont gardés chiffrés et **visibles du médecin**.
  - [x] **17.9a-c** (accès : invitation, ת״ז + code, session à part, blocage ; dossier en lecture seule + PDF + demandes ;
  Jarvis du patient sans outil) · [x] **17.9d** page du patient (6 langues, hébreu et arabe de droite à gauche, couleurs du
  cabinet ; aperçu `python -m tools.apercu_espace`) · [x] **17.9e** écrans du médecin (page `#/p/<id>/espace` : inviter, fermer,
  changer l'adresse, messages, échanges avec Jarvis ; panneau de l'accueil ; démo : l'espace de מרים כהן est déjà ouvert,
  `python -m tools.demo` en donne l'adresse) · [x] **17.9f** questions pour l'avocat (`docs/lancement_fr.md` §11), carte des
  données FR / HE (R19), CLAUDE.md. ✋ **Reste à toi** : l'avis de l'avocat avant d'allumer `ESPACE_PATIENT=true` ; une éval
  payante de Jarvis du patient (qualité des réponses, ≈ 0,05 $ sur Haiku : à ton accord) ; l'essayer sur ton téléphone.
- [ ] **17.10 Le grand résumé de toutes les fonctionnalités** 🤖 Sonnet (en plusieurs parties) : chaque fonction décrite,
  essayée en vrai par moi, avec les étapes pour que tu la vérifies toi-même ; à la fin, pour inclure tout ce qui précède.

## 🆕 Phase 18 — demandes du 27/10/2026 (soir) : préparer le lancement sans payer, démo, qualité exemplaire

Tes mots (extraits) : « je ne démarre pas l'étape de la vente pour l'instant, mais je veux que toutes les informations
restent ensemble : tout ce qu'il faut acheter, leur prix, tes conseils (hébergeur, carte graphique…), à qui demander avis
(avocat, docteur…) et quoi leur demander… dès que je décide, je sais quoi faire, où, et combien ça coûte » ; « une démo avec
masse de données partout, en hébreu, pour voir si mon site est assez beau » avant la vidéo ; « après la vidéo, l'application
iOS » ; « teste toutes les fonctionnalités de A à Z sans en sauter aucune et cherche tout ce que tu améliorerais pour que mon
produit soit le meilleur au monde » ; « vérifie qu'aucun dossier n'a de fichiers qui ne servent à rien, de code en trop,
même la ROADMAP » ; « une architecture exemplaire pour qu'un vrai software engineer soit bluffé ».
Ordre conseillé (ton ordre, avec le nettoyage et l'architecture avant la vidéo pour que la vidéo montre le produit final) :

- [x] **18.1 à 18.5 faites** (détail mot pour mot : `ROADMAP_archive.md`, « Phase 18 ») : dossier de lancement
  `docs/lancement_fr.md`, démo riche en hébreu, essai complet `docs/essai_complet_fr.md`, nettoyage, **architecture
  exemplaire** (tests 3,5× plus rapides, `app.js` et `llm.py` découpés, doublons rassemblés, ruff plus strict,
  **`docs/architecture.md`**).
- [x] **18.6 Vidéo du site en hébreu** : faite en 20.2 (ton contenu du 28/10).
- [ ] **18.7 Application iOS** 🤖 Opus — **étude faite** (nuit du 27/10) : **`docs/etude_ios_fr.md`**. Conseil : site
  installable tout de suite (gratuit), puis application « coque » Capacitor (le site + 3 modules natifs : micro écran
  verrouillé, Face ID, notifications) ; pas de réécriture native. ✋ Compte Apple en organisation (99 $/an, D-U-N-S) et
  un Mac (ou loué). Plan en 6 sous-étapes au §7 de l'étude.
  - [x] **18.7a Site installable (PWA)** 🤖 Sonnet (fait, absence du 28/10) : « Partager → Sur l'écran d'accueil » ouvre
    MedScribe en plein écran avec son icône (« M » sur le dégradé, `python -m tools.icones`) ; page hors ligne en 6
    langues ; le service worker (`/sw.js`) ne garde AUCUNE donnée ; plus de zoom de Safari sur les champs ; boutons
    écartés de l'encoche et de la barre d'accueil. Aperçu sans anomalie. ✋ À essayer sur ton iPhone (en HTTPS).
  - [x] **18.7b Écoute en direct sur Safari d'iPhone** 🤖 Opus (fait, absence du 28/10) : Safari avant 18.4 enregistre
    en MP4/AAC, pas en WebM → avant, un seul fichier à la fin. Le serveur lit maintenant les fragments MP4 (`moof`)
    comme les Clusters WebM (`flux.debuts_de_morceaux`) ; le navigateur envoie ses paquets de 30 s dans les deux
    formats. Vrai son AAC encodé puis décodé dans les tests (75 mots, ni perdu ni doublé). ✋ À essayer sur ton iPhone.
  - [x] **18.7g Notifications sur l'iPhone (site installé), Android, ordinateur** 🤖 Opus (fait, absence du 28/10) :
    Réglages → « התראות במכשיר זה » ; rendez-vous pris en ligne, nouvel e-mail, compte-rendu prêt ; texte fixe, jamais
    de nom ni de donnée médicale. Web Push écrit avec `cryptography` (vérifié sur l'exemple officiel RFC 8291), seuls
    Apple / Google / Mozilla / Microsoft appelés. Clé `VAPID_CLE_PRIVEE` ajoutée à ton `.env` (à garder). ✋ Essai réel :
    il faut le site en HTTPS (hébergeur, phase 14) puis l'iPhone.
  - [ ] **18.7c** ✋ compte Apple (organisation) + D-U-N-S, accès à un Mac ; **18.7d** 🤖 Opus coque Capacitor (écran verrouillé, Face ID,
    notifications APNs : **impossible sans le Mac**, plan dans `docs/app_store_fr.md` §6) ; **18.7e** ✋ essai TestFlight ; **18.7f** 🤖 Opus fiche
    App Store : **textes prêts** (hébreu et anglais à faire relire, confidentialité à valider par l'avocat) : **`docs/app_store_fr.md`**.
  - [ ] **18.7h Fermeture du compte du médecin** 🤖 Opus (trouvée en préparant 18.7f : la règle 5.1.1(v) d'Apple exige de pouvoir demander la
    suppression du compte dans l'application ; c'est aussi un droit) : Réglages → « Fermer mon compte » (mot de passe + 2FA, export proposé
    d'abord, effet immédiat, **délai de grâce de 30 jours**, puis effacement). ✋ **Pas d'effacement automatique avant la réponse de l'avocat**
    sur la conservation du dossier médical (risque de perte de données). À faire avec ton accord.

## Phase 19 — améliorations de 18.3 (faite le 28/10 ; détail mot pour mot : `ROADMAP_archive.md`, « Phase 19 »)
Renouveler l'ordonnance (bouton et Jarvis), médicaments fréquents, envoi expliqué, menu « ⋯ », pastille des rendez-vous en ligne,
accueil calme, export du cabinet en arrière-plan (limite mémoire à mesurer en phase 15).

## Phase 20 — demandes du 28/10/2026 (faite ; détail mot pour mot : `ROADMAP_archive.md`, « Phase 20 »)
Retouches d'écran, vidéo de présentation en hébreu (`docs/video/medscribe_presentation_he.mp4`, 2ᵉ version),
faux avertissement de la démo corrigé, page de rendez-vous à la couleur du médecin.

## ✋ Le jour où tu lances la vente : **`docs/lancement_fr.md`**
Tout y est réuni (18.1) : les 4 décisions, les 10 personnes ou sociétés à consulter et leurs questions (comptable, avocat, dispositifs
médicaux, ministère, Anthropic, test d'intrusion, assurance, médecins pilotes, IMA, SMS), les achats dans l'ordre avec mon conseil et
le prix, ce que je fais ensuite, le budget. Ancienne liste de ce chapitre : `ROADMAP_archive.md`.

## ✋ À faire par le propriétaire du projet (pas par Claude)
- [x] **Choix (14.3e2)** : double authentification obligatoire : fait par défaut la nuit du 25/10 (réversible, voir « Nuit du 25 au 26/10 »).
- [x] **`.env`** : `ACCESS_TOKEN_MINUTES=20` et `REDIS_PASSWORD` ajouté (fait par Claude le 27/10, à ta demande).
- [ ] **Copie de secours de la clé** (14.3f) : recopier `ENCRYPTION_KEY` de ton `.env` en deux lieux hors de
  l'ordinateur (gestionnaire de mots de passe + papier sous enveloppe), jamais avec une sauvegarde de la base :
  `docs/securite/cles_fr.md`, section 2. Perdue = toutes les données illisibles.
- [x] **GitHub** (0.2) : dépôt privé `Wejerjrj/MedScribe` relié et poussé le 27/10 (tout l'historique).
- [x] **Docker** : testé en réel le 28/10 (`docker compose up --build`) : 1er essai en échec (`httpx` et `requests`
  absents de l'image : corrigé dans `requirements.txt`, test `tests/test_dependances.py`) ; fausses alertes « unhealthy »
  du worker et de beat corrigées ; API, worker, beat, PostgreSQL, Redis sains. Reste ✋ : créer un compte sur
  http://localhost:8000 (2FA obligatoire) pour essayer.
- [ ] **Service d'e-mails** : en choisir un (Brevo, Mailjet, SES...) et remplir les lignes `SMTP_*` du `.env` (6.3e).
- [ ] **Messagerie (16.5)** : acheter le domaine des adresses des médecins et choisir le fournisseur qui REÇOIT les e-mails
  (recommandé : Amazon SES à Tel-Aviv, voir `docs/etude_messagerie.md`) ; donner à l'avocat ses 6 questions (§5).
  Les mêmes comptes (e-mails + SMS) permettront d'essayer **pour de vrai** la page de rendez-vous (codes à 6 chiffres)
  et l'envoi des PDF par lien sécurisé : aujourd'hui tout est simulé (en démo, le code s'affiche à l'écran).
- [ ] **Phase 11** : choisir le fournisseur SMS (Brevo recommandé : le même compte que les e-mails ; sinon
  Twilio) puis ouvrir un compte : d'ici là, tout fonctionne en simulation (rien n'est envoyé) ; faire relire par
  un avocat le texte de consentement (11.4) et par des locuteurs natifs les traductions (11.8) et les PDF de vente en hébreu et en anglais (12.15).
- [ ] **Tester dans le navigateur** (`uvicorn app.main:app --reload` puis http://localhost:8000) — jamais vérifié à l'œil :
  confirmation de suppression par Jarvis (3.2), documents rédigés affichés (3.5), surlignage jaune des actions de
  Jarvis, mise en forme gras/listes du chat (5.7), page « Mon compte » (préférences, mot de passe, 2FA avec un vrai
  téléphone : 6.3b, 6.4, 6.3f), déconnexion après 15 min d'inactivité (6.3c), « Mot de passe oublié » (6.3e),
  compléments sur une consultation validée (7.1), profil à l'inscription et dans « Mon compte » (7.4), document
  de Jarvis modifiable et téléchargé en PDF (7.3), consentement par saisie du nom du patient (7.8), bouton ⚙️
  du chat de Jarvis (7.6), formulaire et fiche du dossier patient (7.2).
- [ ] **Enregistrer un faux rendez-vous joué à voix haute** (pour l'éval 13.1f1c : sa vraie voix, un vrai micro, si
  possible deux personnes, un peu de bruit, médicaments et doses dits) : le texte à lire est prêt dans
  **`docs/faux_rendez_vous.md`** (~4 min, en français) ; enregistrer avec le **magnétophone de Windows** (fichier
  .m4a), PAS avec l'application : elle efface le son dès qu'il est transcrit, il n'y aurait rien à rejouer. Ensuite,
  gratuit : `python -m evals.ecoute_eval --audio <fichier> --only proprietaire-fr --sans-ia` (13.1f1c).
- [ ] **Pour la vente : la meilleure technologie existante** (demande du 19/10 : « le meilleur logiciel qui fait que
  tout marche parfaitement et à une vitesse fulgurante ») : pendant le développement on garde le meilleur choix
  GRATUIT qui tient sur ton portable (13.1f1e : Whisper sur processeur, petit modèle `base` pour reconnaître la
  langue) ; avant la vente, choisir : serveur avec carte graphique (Whisper ~10 à 30 fois plus rapide : turbo peut
  alors reconnaître la langue de chaque passage, 96 % juste au lieu de 90 %), meilleurs modèles de transcription
  disponibles à ce moment-là (à remesurer avec `--comparer`), hébergement en Israël (phase 14). Claude préparera la
  comparaison chiffrée (coût par mois, vitesse, qualité) quand tu le demanderas. → **tout est écrit dans la phase 15** (20/10 : à faire vers la fin
  du projet, avant de clôturer ; « très important »).
- [ ] **Hors code** (phase 14, remplace 6.3d) : avocat israélien (vie privée + santé), hébergeur, contrats, assurance cyber, société de test d'intrusion.

---

## Encore ouvert dans les phases 0 à 11 (copie ; le détail est dans `ROADMAP_archive.md`)
- [x] **0.2** — Dépôt GitHub **privé** + push : fait le 27/10 (`git push` après chaque commit).
- [x] **6.2** 🤖 Sonnet — README final (fait le 29/10 : espace patient, messagerie, `docs/fonctionnalites_fr.md`) et vidéo (20.2) faits. ✋ Reste : la **démo en ligne** (mode `stub`) : il faut l'hébergeur (14.5) ; le jour venu, `DEMO_MODE=true LLM_BACKEND=stub` suffit.
- [ ] ~~**6.3**~~ Checklist française de `docs/BUSINESS.md` (HDS…) → **remplacée par la phase 14** (loi israélienne, 18/10).
- [ ] ~~**6.3d**~~ Hors code (hébergeur HDS…) → **remplacée par la phase 14** (hébergeur, contrats, avocat israélien, assurance).

Toutes les étapes faites (phases 0 à 14) sont dans **`ROADMAP_archive.md`** (mot pour mot, avec leurs notes) : ne
la lire que pour une question précise (chercher le numéro d'étape, par ex. « 11.8c », cité dans le code).

## Phase 12 — Tester l'application comme un vrai médecin (demande du propriétaire, 15/10/2026)

Faite sauf les deux étapes ci-dessous (détail des étapes faites : `ROADMAP_archive.md`).

- [x] **12.15e PDF de vente en hébreu et en anglais** 🤖 Opus (refait la nuit du 28/10 ; PDF français, hébreu et anglais reconstruits et
  regardés) : plus rien sur la France ; écoute d'une heure, notes en direct, examen et mesures, double authentification obligatoire, journal
  scellé, sauvegardes, « Vos données vous appartiennent » ; **« En préparation »** : envoi réel des SMS, messagerie et rendez-vous en ligne
  (fournisseurs), espace patient (avocat), application iPhone. `tools.presentation` réparé (les consultations ont leur page depuis 17.3).
  ✋ **À toi** : faire relire l'hébreu et l'anglais par des locuteurs natifs ; les chiffres « 24 sur 24 » (comptes-rendus) et « 60 sur 60 »
  (Jarvis) viennent des dernières évals (13.6) : à remesurer avant d'envoyer le PDF si tu veux les garantir sur la version finale ; le prix
  349 ₪ reste celui du PDF (17.1b non décidée). Ne pas l'envoyer avant l'avis de l'avocat.
- [ ] **12.16 Revue complète** → découpée en **18.4** (nettoyage) et **18.5** (architecture) ; texte d'origine : archive.

## Phase 13 — Israël seulement, langues, consultations d'une heure (terminée le 21/10/2026)

Tout est fait ; le détail est dans `ROADMAP_archive.md`.

## Phase 14 — Sécurité de toutes les données, au niveau exigé par la loi israélienne (demande du propriétaire, 18/10/2026)

Ses mots (18/10) : « est-ce qu'on a dans la ROADMAP une partie qui s'occupe de la sécurité de toutes les
informations de mon projet ? Sinon ajoute ça, c'est très important. Je veux un stade de sécurité passable par la
loi israélienne pour héberger des données confidentielles telles que ça. »

Résumé de la loi, rôles et 14.1 / 14.2 faites : dans `ROADMAP_archive.md` et dans `docs/securite/`
(carte des données, documents réglementaires, en français et en hébreu).

- [x] **14.3 à 14.7 faites** (21-25/10) : revue de sécurité complète (14.3a à 14.3g : 2FA obligatoire, clés et rotation,
  audio chiffré, verrou partagé…), journal scellé, sauvegardes chiffrées, alertes et procédure d'incident, brouillons
  juridiques (✋ avocat), aide au choix de l'hébergeur (✋ toi). Texte complet : `ROADMAP_archive.md`.
- [ ] **14.8 Test d'intrusion par une société extérieure** (dossier de préparation prêt le 25/10 : `docs/securite/test_intrusion_fr.md` ; reste ✋ à toi : société et contrat) 🤖 Opus avant le premier vrai patient, failles corrigées puis
  retestées ; ✋ société choisie par le propriétaire. Plus tard, si des cliniques ou des caisses le demandent :
  certification ISO 27001 / 27799.

✋ Pour le propriétaire : un **avocat israélien** (vie privée + santé) dès 14.1 ; une **assurance cyber** ; le choix de
l'hébergeur (14.5) et de la société de test d'intrusion (14.8). **Aucun vrai patient avant la fin de la phase 14.**

## Phase 15 — Tout refaire avec une carte graphique, avant de clôturer le projet (demande du propriétaire, 20/10/2026)

**Ses mots (20/10)** : « on a fait notre max pour avoir les meilleurs résultats possibles sans payer de carte
graphique, et bientôt on recommencera tout avec carte graphique ? Je veux faire ça vers la fin du projet avant de
tout clôturer — note tout ce qu'il faut faire pour ne rien oublier. N'oublie pas que ceci est très important dans ce
projet ! » + le 19/10 : « pour la vente je veux le meilleur logiciel qui fait que tout marche parfaitement et à une
vitesse fulgurante ». **Place** : après la phase 14 (l'hébergeur, en Israël, y est choisi), avant 12.15e (les PDF de
vente décrivent le produit FINAL, ses vraies vitesses) et 12.16 (la revue finale). Chaque étape ci-dessous se fait
comme les autres : une à la fois, tests d'abord, coût annoncé avant chaque mesure payante.

**Ce qui dépend de la carte graphique, et ce qui n'en dépend pas** : seule la TRANSCRIPTION (Whisper) est limitée par
le processeur du portable ; les notes en direct et le compte-rendu (Claude, sur les serveurs d'Anthropic) ne le sont
pas : déjà mesurés sur Opus (13.1f3 : 138/138 faits dans les notes, 131/132 dans le compte-rendu). On refait donc
toute la partie son, puis toute la chaîne de bout en bout, puis les évals sur le modèle de vente.

**Ce qui a été réglé pour le portable SANS carte graphique (à revoir un par un)** :
- `WHISPER_MODEL` = large-v3-turbo, `WHISPER_MODEL_HEBREU` = ivrit.ai turbo (13.1f1e2) : les modèles « turbo » sont
  plus rapides mais un peu moins précis que les grands (large-v3, ivrit.ai large-v3) ;
- `WHISPER_MODEL_LANGUE` = `base` pour reconnaître la langue de chaque passage (13.1f1e1) : 0,9 s par passage, juste à
  ~90 % ; turbo y serait juste à ~96 % mais prenait 12 s par passage sur le portable ;
- seuils de la langue : 2 passages sûrs à 90 % d'au moins 3 s (`flux.choisir_langues`) — réglés sur ce que `base`
  donnait ;
- `WHISPER_CPU_THREADS` = 8 ; `WHISPER_TEMPERATURES` = (0, 0.4) : une seule nouvelle tentative, pour le temps ;
- paquets de 30 s, notes toutes les 150 s (`NOTES_INTERVALLE_S`) : choisis pour que le portable suive ;
- `VOCABULAIRE_WHISPER` ≤ 223 jetons, sans chiffre (13.1f1e3) ;
- le son est effacé dès qu'il est transcrit : pas de 2e transcription plus précise à la fin ;
- l'API (dictée à Jarvis) ET le worker chargent chacun leurs modèles (~3 Go chacun : remarque de 13.1f1e4).

**Chiffres à battre (mesurés sur le portable i7-1355U, gratuit)** — 13.1f1d à 13.1f1e4 et 13.1f3 :
| Mesure | Portable (processeur) |
|---|---|
| Mots mal entendus, 7 scénarios en voix de synthèse | 10 % (hébreu simple 4 %, russe / hébreu 10 %, arabe 26 %) |
| Mots mal entendus, l'heure en hébreu | 6 % |
| Médicaments de la liste bien écrits | 11/13 |
| Vitesse de Whisper (temps de calcul / durée du son) | 0,87 en moyenne, 1,05 pendant la parole (pas tout à fait le temps réel) |
| Retard des notes sur le direct (1 h) | jusqu'à 2 min 49 |
| Attente après « Terminer » avant la rédaction (1 h) | 1 min 46 (+ ~50 s de rédaction par Opus) |
| Dictée à Jarvis | 15 à 20 s |
| Langue d'un passage juste | ~90 % (`base`) |
| Défauts restants de Whisper | « 100 על 60 » → « מעל 60 » ; noms déformés (« וסק » pour Norvasc) ; langues mêlées dans un paquet |

- [x] **15.1 Comparaison chiffrée avant d'acheter** 🤖 Sonnet (faite la nuit du 28/10, gratuite) : **`docs/etude_gpu_fr.md`** : carte à
  Tel-Aviv (ivrit.ai, ≈ 30 $ par médecin à 10 médecins) contre services en ligne (≈ 35 à 50 $, hébreu non confirmé, son hors
  d'Israël) ; conseil : voie carte, service en ligne seulement pour comparer pendant 15.2. ✋ Choix à toi après 15.2 et 15.9.
- [ ] **15.2 Essai d'un jour sur une carte graphique louée** 🤖 Sonnet (quelques dollars, coût annoncé) avant tout engagement :
  installer, jouer le vrai son, mesurer — on ne s'engage que si le gain est réel.
- [ ] **15.3 Faire tourner l'application sur la carte** 🤖 Sonnet : réglages `WHISPER_DEVICE` (cuda) et `WHISPER_COMPUTE_TYPE`
  (float16) à la place des seuls cœurs du processeur, image Docker avec la carte (pilotes NVIDIA), service `modeles`,
  le mode processeur gardé en secours (si la carte tombe, l'écoute continue, plus lentement, avec une alerte) ;
  tests.
- [ ] **15.4 Quel Whisper avec la carte ?** 🤖 Sonnet (`python -m evals.ecoute_eval --comparer`, gratuit sauf la location) :
  large-v3, ivrit.ai large-v3 (non turbo), les turbo actuels, et les meilleurs modèles sortis d'ici là ; mesurer
  mots mal entendus par langue, langues mêlées, médicaments, chiffres, la tension « 100 על 60 », la vitesse. ✋ Choix.
- [ ] **15.5 Revoir chaque réglage fait pour le portable** 🤖 Sonnet (liste ci-dessus) : langue de chaque passage par un grand
  modèle (et seuils remesurés sur de VRAIS passages), plus de nouvelles tentatives, paquets / notes plus fréquents si
  le temps réel est large (notes toutes les 60 s ?), vocabulaire plus riche, langues mêlées dans un même paquet,
  dictée à Jarvis confiée au worker (une seule copie des modèles en mémoire). Aussi (19.7) : mesurer l'export d'un
  cabinet de 2 000 patients sur le serveur de vente (durée, mémoire du worker : `donnees.json` encore construit en
  mémoire ; l'écrire au fil de l'eau si besoin).
- [ ] **15.6 Deuxième transcription, plus précise, après « Terminer »** 🤖 Opus (idée de 13.1f3c) : le compte-rendu rédigé sur
  une transcription refaite avec le plus grand modèle ; il faut garder le son jusque-là → décision de la phase 14
  (durée de conservation, chiffrement) ; mesurer le gain contre l'attente ajoutée.
- [ ] **15.7 Tout rejouer de bout en bout sur la carte** 🤖 Sonnet (coût annoncé) : `--son` sur les 10 scénarios dont l'heure
  en hébreu, l'enregistrement du propriétaire (`--audio`), avec les notes et le compte-rendu sur le modèle de vente ;
  tableau « portable → carte graphique » pour chaque chiffre à battre ci-dessus.
- [ ] **15.8 Évals complètes sur le modèle de vente final** 🤖 Sonnet (coût annoncé ; Opus 5.5 ou Fable 5.1 selon l'avocat en
  14.5) : `ecoute_eval`, `run_eval`, `jarvis_eval`, `document_eval`, `zikaron_eval` ; 2 passages pour la variabilité.
- [ ] **15.9 Charge : plusieurs médecins en même temps** 🤖 Opus : N consultations d'une heure simultanées sur une carte, file
  d'attente du worker, mémoire, retard des notes ; combien de médecins par serveur → coût réel par médecin.
- [ ] **15.10 Mettre à jour tout ce qui en parle** 🤖 Sonnet : `CLAUDE.md`, `.env.example`, README, docker-compose, et les PDF de
  vente (12.15e : n'y écrire une vitesse que si elle est mesurée en 15.7).

## Décisions (13/10/2026)
1. **Vrai produit à vendre** → la phase 6.3 (conformité) devient obligatoire avant le premier vrai patient.
2. **Marché : France** → base officielle BDPM, RPPS, sorties en français. Le support hébreu / base israélienne passe au second plan.
   **Remplacée le 18/10/2026 (phase 13) : marché = Israël SEULEMENT**, toutes les langues de l'interface gardées.
3. **Jarvis = argument de vente principal**, il doit être le plus intelligent possible. Mais **la base du produit**
   reste : le médecin enregistre la consultation → l'IA écoute, transcrit, résume → fichier (PDF ou autre).
   Ordre de travail : d'abord rendre ce socle fiable de bout en bout (phases 0 à 2), puis Jarvis sûr (3), puis Jarvis brillant (4+).
