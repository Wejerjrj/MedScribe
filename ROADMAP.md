# MedScribe — plan de travail

On coche au fur et à mesure. Une étape = un commit propre. **Ce fichier est la source de vérité de l'avancement** :
une nouvelle session commence par le lire (avec `CLAUDE.md` pour la méthode de travail).

## Où on en est (mis à jour le 29/10/2026 au matin, après la nuit du 28 au 29/10 en autonomie)

- **Fait** : phases 0 à 20, sauf ce qui attend un achat, un compte ou un avis (✋ ci-dessous). Cette nuit : **16.5h** (e-mails par
  Amazon SES), **17.9** (espace patient, éteint jusqu'à l'avocat), **17.10** (grand résumé : **`docs/fonctionnalites_fr.md`**, à lire
  en premier), **15.1** (`docs/etude_gpu_fr.md`), **12.15e** (PDF de vente refaits), **6.2** (README), **18.7f** préparée
  (`docs/app_store_fr.md`), **18.7h** (fermeture du compte). ~3 250 tests gratuits verts, aperçu de tous les écrans sans anomalie.
- **Essayer l'espace patient** : `Lancer la démo.bat` affiche son adresse (patiente מרים כהן, ת״ז 208660241, code affiché à l'écran).
- **En attente de toi** : relire les choix de cette nuit (section 🌙 ci-dessous) ; l'avocat (questions de `docs/lancement_fr.md`,
  surtout la 11 sur l'espace patient et la 12 sur la conservation) ; domaine + AWS pour les e-mails (`docs/messagerie_ses_fr.md`) ;
  fournisseur SMS ; compte Apple + Mac ; ton vrai micro et ton iPhone ; fermer les vieux serveurs 8001-8003.
- **Il ne reste à Claude que ce qui dépend de toi** : 18.7d (Mac), la phase 15 (louer une carte), 17.1b (prix), 14.8 (société de
  test d'intrusion), l'effacement des comptes fermés (avocat), une éval payante de Jarvis du patient (≈ 0,01 $ sur Haiku, à ton accord).
  Aucun vrai patient avant la fin de la phase 14.

## 🌙 Nuit du 28 au 29/10 (« fais toutes tes recommandations, confiance à 100 % ») : choix faits pour toi, à confirmer
- Argent dépensé : **0 $** (aucune éval payante ; l'éval de Jarvis du patient est écrite et testée, pas lancée).
- E-mails : **Amazon SES à Tel-Aviv** (la recommandation de l'étude 16.5a), mais branché seulement quand tu auras le domaine et AWS.
- Espace patient : connexion **ת״ז + code par SMS ou e-mail** à chaque fois (pas de mot de passe à retenir), session de 30 min (8 h au
  plus), blocage après 15 essais faux ; il voit tout ce que tu as validé **et le diagnostic présumé** (ta décision du 27/10 ; question 11a
  à l'avocat : faut-il un délai ?) ; ses questions à Jarvis sont **visibles par toi** ; 40 questions par jour ; **éteint par défaut**.
- PDF de vente : messagerie, rendez-vous en ligne, espace patient et application iPhone mis dans « En préparation » (prêts mais pas ouverts) ;
  plus rien sur la France ; prix 349 ₪ laissé tel quel (17.1b non décidée).
- Fermeture du compte : ajoutée (Apple l'exigera) ; **aucun effacement** codé avant l'avocat.
- Carte graphique : conseil = carte à Tel-Aviv avec le modèle ivrit.ai, plutôt qu'un service de transcription en ligne.
- Choix des nuits et absences précédentes (26 au 28/10), toujours à confirmer : rangés mot pour mot dans `ROADMAP_archive.md`, « Rangé le 29/10 ».

## Quel modèle pour chaque étape (demande du propriétaire, 24/10/2026)

Chaque étape ouverte porte **🤖 Sonnet** ou **🤖 Opus** : le propriétaire choisit le modèle (`/model sonnet` ou
`/model opus`) avant de lancer l'étape. Toute nouvelle étape écrite ici reçoit sa marque (règle dans `CLAUDE.md`,
« Méthode de travail »).

## Choix faits pour toi avant le 26/10 (à confirmer ; texte complet : `ROADMAP_archive.md`, « Choix faits pour toi »)
- 24-25/10 : **2FA obligatoire** pour tous les vrais comptes (`DOUBLE_AUTH_OBLIGATOIRE=false` pour revenir en arrière) ; session
  de **12 h** au plus ; clé de l'audio gardé sur le poste tirée au hasard par médecin ; journal des accès gardé **7 ans** et
  scellé chaque heure ; sauvegardes chiffrées avec la même clé, 14 copies ; alertes à 30 dossiers ouverts / 20 échecs de
  connexion en 15 min ; textes juridiques en brouillon seulement (aucun point de droit inventé).
- 20-21/10 : documents de Jarvis dans la **langue du compte** sauf demande ; marques retirées du registre (« Prozac »)
  reconnues comme « Doliprane » ; écoute coupée : audio gardé 48 h sur le poste, 7 jours sur le serveur ; niveau de sécurité
  visé : **élevé** (à confirmer par l'avocat).

## Phase 16 — demandes du 26/10/2026 (faite ; détail mot pour mot : `ROADMAP_archive.md`)
Messagerie du médecin (adresse MedScribe), envois aux patients (PDF par lien sécurisé), Jarvis qui lit la boîte, page
publique de prise de rendez-vous : tout tourne **en simulation** tant qu'aucun fournisseur n'est branché.
- [x] **16.5h Adaptateur du fournisseur** 🤖 Opus (fait la nuit du 28/10, fournisseur **Amazon SES à Tel-Aviv** = ma
  recommandation) : `app/ses_reception.py`, `COURRIEL_BACKEND=ses` ; notification SNS vérifiée (certificat d'AWS seulement,
  notre rubrique, âge), e-mail relu dans notre seau S3 puis effacé, 58 tests (faux AWS, vrai RSA ; signature S3 = exemple
  officiel d'AWS). ✋ Reste à toi : domaine + compte AWS + essai réel, pas à pas dans **`docs/messagerie_ses_fr.md`**.
- ✋ **Mode (b), Gmail / Outlook du médecin trié par Jarvis** : bloqué jusqu'à l'avis de l'avocat. Messagerie entre médecins : plus tard.

## Phase 17 — demandes du 27/10/2026 (faite ; détail mot pour mot : `ROADMAP_archive.md`, « Rangé le 29/10 »)
Prix (`docs/couts_fr.md`), calendrier de rendez-vous, fiche rangée, consultation manuelle, enregistrement continu,
**espace patient (17.9, éteint jusqu'à l'avis de l'avocat)**, **grand résumé `docs/fonctionnalites_fr.md` (17.10)**.
- [ ] ⏸ **17.1b Décider du prix de vente et du modèle d'IA** 🤖 Opus (reportée : tu ne lances pas la vente pour l'instant).

## Phase 18 — lancement sans payer, démo, qualité (faite sauf l'iPhone ; détail : `ROADMAP_archive.md`, « Rangé le 29/10 »)
Dossier de lancement, démo riche, essai complet, nettoyage, architecture, vidéo, site installable, notifications,
fiche App Store prête (`docs/app_store_fr.md`), fermeture du compte (18.7h).
- [ ] **18.7c** ✋ compte Apple (organisation) + D-U-N-S, accès à un Mac ; puis **18.7d** 🤖 Opus coque Capacitor (plan :
  `docs/app_store_fr.md` §6) ; **18.7e** ✋ essai TestFlight ; envoi de la fiche (18.7f, textes prêts) après l'avocat.

## Phase 19 — améliorations de 18.3 (faite le 28/10 ; détail mot pour mot : `ROADMAP_archive.md`, « Phase 19 »)
Renouveler l'ordonnance (bouton et Jarvis), médicaments fréquents, envoi expliqué, menu « ⋯ », pastille des rendez-vous en ligne,
accueil calme, export du cabinet en arrière-plan (limite mémoire à mesurer en phase 15).

## Phase 20 — demandes du 28/10/2026 (faite ; détail mot pour mot : `ROADMAP_archive.md`, « Phase 20 »)
Retouches d'écran, vidéo de présentation en hébreu (`docs/video/medscribe_presentation_he.mp4`, 2ᵉ version),
faux avertissement de la démo corrigé, page de rendez-vous à la couleur du médecin.

## Phase 21 — demande du 29/10/2026 : la vidéo avec une voix
Ses mots : « les sous-titres ne se voient pas, je préfère les enlever et mettre à la place une voix qui explique tout ! je veux
une femme, attractive, vendeuse, qui attire les gens [...] maintenant en 20 secondes ça t'ennuie déjà ».
- [x] **21.1 Vidéo courte avec voix off féminine en hébreu, sans sous-titres** 🤖 Opus — fait le 29/10 : **1 min 42** au lieu
  de 4 min 23 (`docs/video/medscribe_presentation_he.mp4` ; l'ancienne : `ancienne_version_sous_titres.mp4`). Voix **Hila**
  (Microsoft, gratuite, choix du propriétaire « gratuit gratuit »), 13 phrases générées d'abord : leur durée règle chaque scène ;
  accroche dès la 1ʳᵉ seconde, connexion hors caméra, zooms au montage, musique composée par le script (aucun droit) qui baisse
  sous la voix. Prononciation vérifiée par ivrit.ai (« מֶד-סְקְרַייבּ » avec tiret, sinon « מאץ קרייב »), aucun blanc > 2,6 s.
  14 tests (`tests/test_video.py`). ✋ Reste : relecture du texte hébreu par le propriétaire (`NARRATION` dans `tools/video.py`).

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

## Phases 0 à 11 : faites (6.2 : reste ✋ la démo en ligne avec l'hébergeur ; 6.3 remplacée par la phase 14)

## Phase 12 — faite (12.15e : PDF de vente refaits le 29/10 ; ✋ relecture native hébreu / anglais, chiffres à remesurer
avant envoi, pas d'envoi avant l'avocat ; détail : `ROADMAP_archive.md`)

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
