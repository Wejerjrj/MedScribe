# MedScribe — plan de travail

On coche au fur et à mesure. Une étape = un commit propre. **Ce fichier est la source de vérité de l'avancement** :
une nouvelle session commence par le lire (avec `CLAUDE.md` pour la méthode de travail).

## Où on en est (mis à jour le 27/10/2026)

- **Fait** : phases 0 à 13, phase 12 sauf 12.15e et 12.16, phase 14 sauf 14.8, **phase 16 entière** sauf 16.5h (✋ fournisseur
  d'e-mails) : messagerie du médecin, envois aux patients (PDF par lien sécurisé), Jarvis qui lit la boîte, page publique de
  prise de rendez-vous. ~2 700 tests gratuits, `ruff` vert. Détail : `ROADMAP_archive.md` (y chercher un numéro d'étape).
- **Prochaine étape** : **14.8** (test d'intrusion : ✋ société à choisir par toi), puis **phase 15** (carte graphique) →
  12.15e (PDF de vente) → 12.16 (revue complète). Aucun vrai patient avant la fin de la phase 14.
- **En attente de toi** : la liste ✋ plus bas, et les choix faits pour toi (nuits du 20/10, 24/10, 25/10, 26/10) à confirmer.

## Quel modèle pour chaque étape (demande du propriétaire, 24/10/2026)

Chaque étape ouverte porte **🤖 Sonnet** ou **🤖 Opus** : le propriétaire choisit le modèle (`/model sonnet` ou
`/model opus`) avant de lancer l'étape. Toute nouvelle étape écrite ici reçoit sa marque (règle dans `CLAUDE.md`,
« Méthode de travail »).

## 🌙 Nuit du 26 au 27/10 : choix faits pour toi (à relire et confirmer)
Tes consignes (26/10 au soir) : enchaîner toutes les étapes, une par une, sur Opus ; une question → l'option recommandée,
écrite ici ; budget des évals **0,30 $** ; à la fin, ouvrir la démo.
- 16.5e1 : **aucune bibliothèque d'AWS** (boto3 ~80 Mo) : la signature AWS v4 est écrite à la main et vérifiée sur 3 exemples
  officiels d'AWS. Limites choisies : **200 e-mails envoyés par médecin et par 24 h, 10 par destinataire** (réglables, `.env`).
  Un envoi qui échoue reste dans « Envoyés » marqué en échec (le médecin le voit), il n'est jamais retenté seul.
- 16.5e2 : la **confirmation** de rendez-vous part seulement quand tu cliques (jamais toute seule à la création : un patient
  ne doit pas recevoir un e-mail pour un rendez-vous noté par erreur) ; le **rappel** de la veille part par e-mail
  **seulement si le SMS ne peut pas partir** (jamais deux rappels) ; un rappel par e-mail en échec est retenté l'heure suivante.
- 16.5e3 : le patient doit avoir son **ת״ז dans le dossier** (sinon pas d'envoi, message clair) ; l'e-mail ne dit même pas
  quel document (ni « ordonnance » ni « compte-rendu ») ; le lien gardé dans « Envoyés » est **masqué** (seule son
  empreinte est en base) ; au-delà de 5 numéros faux le lien est bloqué pour toujours (le cabinet renvoie un nouveau
  lien) ; 20 essais par appareil et par 15 min, tous liens confondus ; un e-mail en échec révoque son lien.
- 16.5f : après avoir lu des e-mails, Jarvis **ne peut plus rien modifier pendant le même tour** (le serveur bloque toute
  écriture) : il propose, tu dis oui au message suivant. Un e-mail piégé n'a donc aucun pouvoir, même si l'IA se trompait.
  Lire un e-mail par Jarvis **ne le marque pas lu** (tu ne l'as pas vu). 10 e-mails au plus par lecture, 2 000 caractères
  chacun ; jamais les pourriels. Défaut vu à l'éval et corrigé : Haiku disait « non vérifié » d'un expéditeur vérifié.
- 16.5e4 : sur une consultation validée, le document proposé par défaut est l'**ordonnance** (ce que le patient emporte
  le plus souvent) ; la page publique s'affiche dans la **langue des messages du patient** (sinon celle du médecin).
- 16.5g : 3 nouvelles alertes, seuils choisis par moi (réglables dans `app/alertes.py`) : **100 e-mails reçus en 15 min**
  par boîte, **50 envoyés en 15 min** par médecin, **15 ת״ז faux en 15 min** sur les liens (tous confondus).
- 16.7 (page de rendez-vous) : lien **au hasard** et non le nom du médecin (on ne peut pas deviner les pages des autres
  médecins ; un lien qui a fuité se change) ; page **éteinte par défaut** ; heures d'ouverture par défaut dim.–jeu. 8 h–13 h
  et 16 h–19 h ; créneaux de 20 min, jusqu'à 21 jours, au moins 2 h avant ; le patient donne prénom, nom, portable, e-mail
  facultatif et **aucun motif** ; un **code à 6 chiffres** (SMS ou e-mail) prouve que le numéro est le sien ; le rendez-vous
  arrive dans ton agenda marqué « pris en ligne », jamais rattaché seul à un dossier.
- 16.7d : les e-mails **automatiques** (rappels, codes et confirmations de la page de rendez-vous) sont gardés mais **pas
  montrés** dans « Envoyés » (ta règle du 15/10 : « tout se passe en arrière-plan ») ; un dossier créé depuis un rendez-vous
  pris en ligne est pré-rempli (nom, portable, e-mail) mais les **accords SMS / e-mail ne sont pas cochés** (le patient n'a
  accepté que pour ce rendez-vous) ; alerte à 30 demandes en 15 min sur une page.
- 16.8 : défaut de l'interface trouvé grâce à l'aperçu (notes en direct perdues après « Reprendre » quand la fiche avait été
  quittée) : corrigé. Les e-mails ne sont envoyés à personne cette nuit : tout reste **en simulation**.
- Évals payantes : Jarvis lit la boîte, 3 scénarios dont un e-mail piégé : Haiku 3/3 puis 2/2 (≈ 0,005 $), **Opus 3/3
  (≈ 0,12 $)** → **≈ 0,125 $ dépensés** sur tes 0,30 $.
- Défaut trouvé et corrigé (tests seulement) : des tests de la messagerie échouaient au hasard sous Windows (deux e-mails de
  test reçus dans la même milliseconde avaient le même identifiant) ; l'application, elle, était juste.

## Choix faits pour toi avant le 26/10 (à confirmer ; texte complet : `ROADMAP_archive.md`, « Choix faits pour toi »)
- 24-25/10 : **2FA obligatoire** pour tous les vrais comptes (`DOUBLE_AUTH_OBLIGATOIRE=false` pour revenir en arrière) ; session
  de **12 h** au plus ; clé de l'audio gardé sur le poste tirée au hasard par médecin ; journal des accès gardé **7 ans** et
  scellé chaque heure ; sauvegardes chiffrées avec la même clé, 14 copies ; alertes à 30 dossiers ouverts / 20 échecs de
  connexion en 15 min ; textes juridiques en brouillon seulement (aucun point de droit inventé).
- 20-21/10 : documents de Jarvis dans la **langue du compte** sauf demande ; marques retirées du registre (« Prozac »)
  reconnues comme « Doliprane » ; écoute coupée : audio gardé 48 h sur le poste, 7 jours sur le serveur ; niveau de sécurité
  visé : **élevé** (à confirmer par l'avocat).

## 🆕 Phase 16 — demandes du 26/10/2026 (détail des étapes faites, mot pour mot : `ROADMAP_archive.md`)

Tes réponses (26/10) gardées comme décisions : messagerie en **deux modes** — (a) adresse MedScribe du médecin (fait) ;
(b) Gmail / Outlook privé trié par Jarvis : ✋ d'abord l'avocat ; messagerie entre médecins : plus tard. Rendez-vous et PDF
aux patients par e-mail d'abord ; page de rendez-vous partageable voulue « à tout prix » (faite) ; Jarvis « tout-puissant »
peut lire et résumer la boîte quand tu le demandes (fait). Effort : Sonnet en medium, Opus en high.

- [x] **16.1 à 16.4** (25/10) : étude import / export, import et export complet, Zikaron robot flottant, Jarvis propose la suite.
- [x] **16.5 Messagerie du médecin, mode (a)** (25-27/10, sauf 16.5h) : 16.5a étude (`docs/etude_messagerie.md`) ; 16.5b adresse
  e-mail du patient + accord ; 16.5c recevoir ; 16.5d écran « Messagerie » ; 16.5e envoyer (SMTP ou API d'Amazon SES, limites,
  confirmation / rappel de rendez-vous, **PDF par lien sécurisé** : ת״ז, 5 essais, 14 jours, révocable) ; 16.5f Jarvis lit la
  boîte (lecture seule, aucune action après un e-mail) ; 16.5g revue de sécurité + alertes. Tout tourne **en simulation**.
  - [ ] **16.5h Adaptateur du fournisseur choisi** 🤖 Opus (après ✋ ton choix du fournisseur) : traduire sa notification
    en `CourrielEntrant` (SES : vérifier la signature SNS d'AWS, lire l'e-mail dans S3 puis l'y effacer) ; essai réel avec
    ton domaine (MX, SPF, DKIM, DMARC) ; régler `COURRIEL_ENVOI=ses`.
  - ✋ **Mode (b), Gmail / Outlook du médecin trié par Jarvis** : bloqué jusqu'à l'avis de l'avocat (autorisation Google /
    Microsoft, texte des e-mails envoyé à Anthropic) ; étude à écrire ensuite. Messagerie entre médecins : plus tard.
- [x] **16.6 Vérifications** (26-27/10) : 5a registre du ministère de la Santé ; 5b liste des changements de sécurité donnée
  dans le résumé du matin du 27/10.
- [x] **16.7 Page de prise de rendez-vous** (27/10, nuit) : réglages (lien au hasard, heures d'ouverture), créneaux libres,
  réservation avec un code à 6 chiffres (SMS ou e-mail), annulation par lien, rendez-vous « pris en ligne » dans l'agenda.
  Reste : ✋ un vrai SMS / e-mail (fournisseur) pour l'essayer en vrai.
- [x] **16.8** (27/10, nuit) : notes en direct perdues après « Reprendre » quand la fiche avait été quittée (vu par l'aperçu).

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

- [x] **17.1 Tous les prix avant de s'engager** 🤖 Sonnet (fait le 27/10 ; `docs/couts_fr.md` ; constat : à 349 ₪ l'IA Opus + les serveurs coûtent plus que le prix, décision du propriétaire en attente ; avocat, assurance, SMS israéliens, test d'intrusion israélien : pas de prix public, devis à demander) : domaine, e-mails (Amazon SES, Brevo),
  SMS (Brevo, Twilio, fournisseurs israéliens), hébergeur en Israël, avocat vie privée / santé, test d'intrusion, assurance
  cyber, carte graphique (phase 15), API de l'IA ; prix mensuel pour 1, 10 et 50 médecins ; sources datées.
  → `docs/couts_fr.md`.
- [ ] **17.1b Décider du prix de vente et du modèle d'IA** 🤖 Opus (avec toi, d'après `docs/couts_fr.md` §6) : prix mensuel,
  forfait de consultations, Sonnet pour les notes en direct (à remesurer), SMS en option.
- [ ] **17.2 Page de rendez-vous en calendrier** 🤖 Sonnet : un mois affiché, les jours libres mis en avant, un clic sur un
  jour montre ses heures libres ; téléphone et hébreu compris.
- [ ] **17.3 Fiche du patient rangée** 🤖 Sonnet : (a) bloc « rendez-vous » retiré (l'agenda suffit) ; (b) en-tête (nom, âge,
  ville…) remis en ordre ; (c) dossier médical rangé en cases claires ; (d) historique des consultations et messages
  envoyés : un bouton chacun vers une page à part ; (e) **photo du patient** ; (f) plus de « non renseigné » : une case vide
  ne s'affiche pas (une allergie, elle, se voit en grand).
- [ ] **17.4 Consultation manuelle** 🤖 Sonnet : plus de question « pourquoi sans enregistrement » ; plus de mentions
  inutiles (« Consultation sans enregistrement, rédigée par le médecin », « Sans enregistrement ») ; **la même fiche** que
  pour un enregistrement, avec le plus de cases possible.
- [ ] **17.5 Enregistrement continu dans tout le site** 🤖 Opus (risque de perte d'audio) : il ne s'arrête plus quand le
  médecin ouvre une autre page (agenda, autre patient, Jarvis…), seulement quand il clique « Terminer » ; une barre visible
  partout montre qu'on enregistre.
- [ ] **17.6 Date de l'accueil** 🤖 Sonnet : plus grande, à un meilleur endroit.
- [ ] **17.7 Tour complet du site : les petites lignes inutiles** 🤖 Sonnet : liste de chaque petite ligne d'aide ou
  d'information, écran par écran ; pour chacune, ton choix (garder / enlever / raccourcir) ; puis je fais tes choix.
- [ ] **17.8 Jarvis du médecin sait-il vraiment tout ?** 🤖 Opus : vérifier tout ce qu'il peut lire (consultations,
  transcriptions, compléments, documents, SMS, e-mails, rendez-vous, tâches, archives) et combler les trous.
- [ ] **17.9 Espace patient (« côté client »)** 🤖 Opus : compte du patient, tout son dossier, son Jarvis qui ne connaît
  que lui, bouton « demander une modification » → message au médecin. **À détailler avec toi** (questions du 27/10) et
  ✋ avec l'avocat (loi sur les droits du patient, IA face au patient) avant de coder.
- [ ] **17.10 Le grand résumé de toutes les fonctionnalités** 🤖 Sonnet (en plusieurs parties) : chaque fonction décrite,
  essayée en vrai par moi, avec les étapes pour que tu la vérifies toi-même ; à la fin, pour inclure tout ce qui précède.

## ✋ Quelles personnes consulter avant de lancer (demande n° 2, 26/10/2026 ; à vérifier chaque point avec elles)
1. **Avocat israélien en vie privée et santé numérique** (pas un généraliste) : droit de la protection de la vie privée et des
   bases de données de santé, règlements de 2017 sur la sécurité des données, modification n° 13. Questions utiles : voir
   `docs/securite/hebergement_fr.md` §4 (5 questions) + `carte_des_donnees_fr.md` (12 questions) + textes de `docs/clients/`.
   Lui demander aussi : suis-je « détenteur » ou « sous-traitant » ? transfert du texte vers Anthropic (États-Unis) permis ?
   conservation du dossier médical ? faut-il m'enregistrer / nommer un responsable de la vie privée ?
2. **Avocat ou conseil en réglementation des dispositifs médicaux** (ministère de la Santé, département des dispositifs
   médicaux « אמ״ר ») : un logiciel qui aide à la décision (alertes de médicaments, interactions) peut compter comme
   **dispositif médical** et demander un enregistrement : à demander AVANT la vente. À vérifier, je ne tranche pas.
3. **Ministère de la Santé (directives sur le dossier médical numérique / hébergement dans le cloud)** et l'**Autorité de
   protection de la vie privée** : poser la question par écrit, souvent gratuit ; l'avocat 1 sait par où passer.
4. **Conseiller en sécurité de l'information** (type RSSI externe) ou la société du test d'intrusion (14.8) : confirme que le
   niveau de sécurité répond aux règlements de 2017.
5. **Courtier en assurance** : assurance cyber + responsabilité professionnelle (erreur de logiciel médical).
6. **Expert-comptable / conseiller fiscal** : forme de la société, TVA, facturation.
7. **2 ou 3 médecins pilotes** (de confiance, idéalement 1 généraliste + 1 spécialiste) : pas pour le droit mais pour dire
   « je l'utiliserais » ; et un **représentant d'une caisse maladie (קופת חולים) ou d'une clinique** si tu vises ce marché.
8. **Ordre des médecins (Histadrut harefuah / IMA)** : avis sur l'enregistrement des consultations et le consentement.
Pour ne pas payer dans le vide : envoyer d'abord à l'avocat 1 les documents de `docs/securite/` et `docs/clients/` (déjà
écrits), avec une liste de questions fermées ; il estime alors le temps.

## ✋ À faire par le propriétaire du projet (pas par Claude)
- [x] **Choix (14.3e2)** : double authentification obligatoire : fait par défaut la nuit du 25/10 (réversible, voir « Nuit du 25 au 26/10 »).
- [x] **`.env`** : `ACCESS_TOKEN_MINUTES=20` et `REDIS_PASSWORD` ajouté (fait par Claude le 27/10, à ta demande).
- [ ] **Copie de secours de la clé** (14.3f) : recopier `ENCRYPTION_KEY` de ton `.env` en deux lieux hors de
  l'ordinateur (gestionnaire de mots de passe + papier sous enveloppe), jamais avec une sauvegarde de la base :
  `docs/securite/cles_fr.md`, section 2. Perdue = toutes les données illisibles.
- [ ] **GitHub** (0.2) : créer un dépôt **privé** vide, puis donner son adresse à Claude pour le relier et pousser.
- [ ] **Docker Desktop** : le relancer (il ne démarrait plus ; son processus a été arrêté par erreur le 13/10).
  Puis tester `docker compose up --build` (jamais testé en réel : 2.3, 5.4).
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
- [ ] **0.2** 🤖 Sonnet — Dépôt GitHub **privé** + push (sauvegarde, et la CI existe déjà).
- [ ] **6.2** 🤖 Sonnet — Démo en ligne (mode `stub` ou clé limitée), vidéo de 2 minutes, README final.
- [ ] ~~**6.3**~~ Checklist française de `docs/BUSINESS.md` (HDS…) → **remplacée par la phase 14** (loi israélienne, 18/10).
- [ ] ~~**6.3d**~~ Hors code (hébergeur HDS…) → **remplacée par la phase 14** (hébergeur, contrats, avocat israélien, assurance).

Toutes les étapes faites (phases 0 à 14) sont dans **`ROADMAP_archive.md`** (mot pour mot, avec leurs notes) : ne
la lire que pour une question précise (chercher le numéro d'étape, par ex. « 11.8c », cité dans le code).

## Phase 12 — Tester l'application comme un vrai médecin (demande du propriétaire, 15/10/2026)

Faite sauf les deux étapes ci-dessous (détail des étapes faites : `ROADMAP_archive.md`).

- [ ] **12.15e PDF de vente en hébreu et en anglais** 🤖 Opus (→ faite APRÈS la phase 13, voir sa fin) : captures prises dans le cabinet israélien, réponse de
  Jarvis de la capture réécrite pour une patiente israélienne, PDF reconstruits et regardés (captures + Jarvis déjà
  faits en 13.3). **PDF gelés jusque-là** (propriétaire, 20/10 : « finir le projet et après construire le PDF de
  vente ») : aucune mise à jour étape par étape ; en 12.15e, TOUT ce qui a changé depuis 12.15 est décrit en une
  fois (écoute en direct d'1 h, examen clinique, Israël seulement, sécurité de la phase 14…), `tools.presentation`
  et ses tests réparés s'ils ont cassé entre-temps.
- [ ] **12.16 Revue complète du projet par un œil d'ingénieur logiciel** 🤖 Opus (demande du propriétaire, 18/10/2026 :
  « repasser le projet entier et faire en sorte qu'il possède une architecture solide et parfaite, qu'aucun fichier ou
  fonction ne soit en trop, qu'aucune chose n'ait un algorithme lent ou un algorithme qui pompe l'espace… je veux que
  mon projet soit parfait pour la vue d'un software engineer »). À découper en sous-étapes au moment de la faire
  (un module ou un thème par étape, chacune avec ses tests et son commit) : (a) **inventaire** : carte des modules,
  dépendances entre eux, taille des fichiers (`app.js` ~165 Ko, `llm.py`) → plan de découpage écrit dans la ROADMAP
  avant de toucher au code ; (b) **code mort** : fichiers, fonctions, routes, textes de langue, CSS, scripts et
  dépendances de `requirements*.txt` que plus rien n'utilise (outil `vulture` + vérification à la main) ;
  (c) **doublons** : logique répétée entre routeurs, entre PDF, entre `app.js` et le serveur → une seule fonction ;
  (d) **performance** : requêtes SQL en boucle (N+1), index manquants, listes de médicaments relues ou parcourues en
  entier à chaque appel, fichiers / PDF / audio chargés entièrement en mémoire, regex recompilées, mesurées avant et
  après (chiffres dans la note) ; (e) **architecture** : découpage des très gros fichiers (`app.js`, `llm.py`) en
  modules clairs, responsabilités nettes (routeurs minces, logique métier à part), nommage cohérent ; (f) **tests et
  outillage** : tests en double ou trop lents (la suite prend ~14 min), couverture, `ruff` plus strict, typage
  (`mypy`) si utile. Règle : **aucun changement de comportement** (la suite complète et l'aperçu doivent rester verts
  à chaque sous-étape), Jarvis et le cache de prompt intacts, rien de supprimé sans preuve qu'il est inutilisé.

## Phase 13 — Israël seulement, langues, consultations d'une heure (terminée le 21/10/2026)

Tout est fait ; le détail est dans `ROADMAP_archive.md`.

## Phase 14 — Sécurité de toutes les données, au niveau exigé par la loi israélienne (demande du propriétaire, 18/10/2026)

Ses mots (18/10) : « est-ce qu'on a dans la ROADMAP une partie qui s'occupe de la sécurité de toutes les
informations de mon projet ? Sinon ajoute ça, c'est très important. Je veux un stade de sécurité passable par la
loi israélienne pour héberger des données confidentielles telles que ça. »

Résumé de la loi, rôles et 14.1 / 14.2 faites : dans `ROADMAP_archive.md` et dans `docs/securite/`
(carte des données, documents réglementaires, en français et en hébreu).

- [ ] **14.3 Revue de sécurité complète du code** (type OWASP, par groupes de fichiers) : authentification, droits et
  isolation, injections, chiffrement (clés, rotation, sauvegarde des clés), en-têtes et TLS, dépendances (failles
  connues), secrets, limites de débit, journaux sans donnée médicale ; chaque faille = test qui échoue, puis
  correction. Défauts déjà notés à y traiter : audio gardé dans le navigateur (IndexedDB, 13.1c2) non chiffré et
  conservé après la déconnexion ; audio d'une écoute coupée jamais reprise gardé sans fin (13.1c) ; verrou « un tour
  à la fois » valable pour un seul processus (13.1b) ; `.env` (durée du jeton, mot de passe Redis).
  **Découpée le 21/10** (une sous-étape à la fois, chaque faille = test qui échoue puis correction) :
  - [x] 14.3a à 14.3e faites (21/10 et 24/10) : détail dans `ROADMAP_archive.md`.
  - [x] **14.3e2 Double authentification obligatoire** (25/10, Sonnet, nuit ; ton choix recommandé, pris à ta place) : un compte sans
    2FA ne peut rien ouvrir (403 `serveur.double_auth_requise`) sauf s'y mettre (`/auth/me`, `/auth/2fa/setup`, `/auth/2fa/enable`,
    déconnexion, renouvellement) ; l'écran d'activation seul s'affiche à la connexion (6 langues) ; démo et tests exemptés
    (`DOUBLE_AUTH_OBLIGATOIRE=false` dans les tests) ; essayé dans un vrai Chrome : connexion → écran → QR → code →
    codes de secours → application ; 7 tests. Un médecin qui perd son téléphone et ses codes de secours : à toi de le
    débloquer (aucune procédure de récupération automatique : à décider en 14.7 / avec l'avocat).
  - [x] **14.3f Chiffrement et clés** (24/10) : clé changeable sans perte (`ENCRYPTION_OLD_KEYS`,
    `python -m app.rotation_cles`), copie de secours (`docs/securite/cles_fr.md` + he), journaux sans recherche ni
    message d'erreur, Redis vérifié ; détail dans `ROADMAP_archive.md`.
  - [x] **14.3f2 Audio envoyé chiffré sur le disque en attendant le worker** (25/10) : `crypto.FichierChiffre` (clé
    AES-256 neuve par fichier, chiffrée par `ENCRYPTION_KEY`, morceaux AES-GCM numérotés : modifié / coupé / déplacé
    = refusé, consultation en erreur), relu en mémoire par le worker ; dictée à Jarvis plus jamais sur le disque ;
    vrai son vérifié identique au décodage ; 19 tests (`test_audio_chiffre.py`), docs fr/he à jour.
  - [x] **14.3g Verrou de l'écoute en direct valable pour plusieurs processus** (25/10) : `flux.verrou` ajoute un verrou
    Redis partagé (20 min au plus, rendu seulement s'il est le nôtre) au verrou local ; Redis injoignable = verrou local
    seul (comme le limiteur) ; 9 tests (`test_verrou_direct.py`).
- [x] **14.4 à 14.7 faites la nuit du 25/10 (Sonnet ; texte complet dans `ROADMAP_archive.md`, à relire)** : 14.4a journal des accès
  scellé (chaîne HMAC, 7 ans), 14.4b audio oublié effacé après 24 h, 14.4c sauvegardes chiffrées relues chaque nuit
  (PostgreSQL à essayer pour de vrai) ; 14.5 aide à la décision hébergeur / Anthropic (`docs/securite/hebergement_*.md`,
  ✋ à toi) ; 14.6 alertes de sécurité + procédure d'incident + exercice (`ALERT_WEBHOOK_URL`) ; 14.7 brouillons juridiques
  hébreu / français (`docs/clients/`, ✋ avocat).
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

- [ ] **15.1 Comparaison chiffrée avant d'acheter** 🤖 Sonnet (gratuit, Claude) : serveurs avec carte graphique HÉBERGÉS EN
  ISRAËL (contrainte de la phase 14 : amendement 13, circulaire 2/2021 du ministère de la Santé), types de carte,
  coût par mois, combien de consultations en même temps par carte, coût par médecin et par mois (pour le prix de
  349 ₪) ; et l'autre voie : services de transcription en ligne (qualité de l'hébreu médical, prix par heure, mais le
  son des patients part chez un tiers : avis de l'avocat). ✋ Choix du propriétaire.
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
  dictée à Jarvis confiée au worker (une seule copie des modèles en mémoire).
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
