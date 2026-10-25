# MedScribe — plan de travail

On coche au fur et à mesure. Une étape = un commit propre. **Ce fichier est la source de vérité de l'avancement** :
une nouvelle session commence par le lire (avec `CLAUDE.md` pour la méthode de travail).

## Où on en est (mis à jour le 25/10/2026)

- **Fait** : phases 0 à 11, phase 12 (sauf 12.15e et 12.16), phase 13 (Israël seulement, consultations d'une heure
  en direct), phase 14 : 14.1, 14.2, 14.3a à 14.3g, 14.4 à 14.7. ~2500 tests gratuits, `ruff` vert. Le détail de tout ce qui est
  fait est dans `ROADMAP_archive.md` (ne pas le lire : y chercher un numéro d'étape seulement si besoin).
- **Phase 16 (nouvelles demandes)** : 16.1, 16.2, 16.3, 16.4 faites (25/10) ; reste 16.5 (messagerie : 16.5a à 16.5d faites ; prochaine : **16.5e** 🤖 Opus) et 16.7 (page de rendez-vous, Opus).
- **Prochaine étape (sécurité)** : **14.8** (test d'intrusion : ✋ société à choisir par toi), puis phase 15 .
- **Ensuite** : 14.8 (sécurité, loi israélienne) → phase 15 (carte graphique) → 12.15e (PDF de vente) →
  12.16 (revue complète). Aucun vrai patient avant la fin de la phase 14.
- **En attente de toi** : la liste ✋ plus bas, et les choix faits pour toi (24/10 et nuit du 20/10) à confirmer.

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
- Défaut trouvé et corrigé (tests seulement) : des tests de la messagerie échouaient au hasard sous Windows (deux e-mails de
  test reçus dans la même milliseconde avaient le même identifiant) ; l'application, elle, était juste.

## 🌙 Nuit du 25 au 26/10 : choix faits pour toi (à relire et confirmer)
Tes consignes (25/10 au soir) : enchaîner les étapes sans t'attendre (« oui » à chaque étape), t'arrêter à la phase 15,
budget des évals **0,48 $** au total ; une question → l'option recommandée, écrite ici. Je ne peux pas changer de modèle
moi-même : tout tourne sur Sonnet, y compris les étapes marquées Opus (à relire en priorité).
- 14.3g : verrou Redis ajouté au verrou local ; si Redis tombe, le verrou local suffit (comme le limiteur de débit).
- 14.4 (marquée Opus, faite sur Sonnet) : **durée de conservation du journal = 7 ans** (loi israélienne sur les dossiers
  médicaux : 7 ans minimum, à confirmer par l'avocat, réglable) ; journal **scellé toutes les heures** plutôt qu'à chaque
  écriture (évite que deux écritures simultanées cassent la chaîne) ; sauvegardes chiffrées avec la clé existante
  (`ENCRYPTION_KEY`) plutôt qu'une 2e clé à perdre ; 14 copies gardées ; audio oublié effacé après 24 h.
- 14.5 : aucun hébergeur choisi (c'est à toi et à l'avocat) ; recherche web courte, deux points restent contradictoires
  ou non vérifiés (rétention par défaut d'Anthropic, existence d'Azure Israël) et sont écrits comme tels.
- 14.6 : seuils choisis par moi : **30 dossiers différents en 15 min** par médecin (un médecin chargé en ouvre ~10) et
  **20 échecs de connexion en 15 min** ; réglables dans `app/alertes.py`. Alerte envoyée par webhook (pas d'e-mail :
  aucun fournisseur choisi, 14.5).
- 14.7 : textes **en brouillon seulement** (pas de texte juridique inventé : tout point de droit = « [ ] ») ; hébreu = version
  de référence ; durée de conservation du dossier médical, délais d'incident et responsabilité laissés à l'avocat.
- 14.3e2 : **2FA obligatoire pour tous les vrais comptes**, comme recommandé (données de santé). Tu as dit « je te fais confiance » ;
  si tu préfères la laisser facultative : `DOUBLE_AUTH_OBLIGATOIRE=false` dans `.env`. Pas de récupération automatique d'un
  compte dont le téléphone ET les codes de secours sont perdus (volontaire : c'est la faille que visent les attaquants).
- Évals payantes lancées : aucune (0 $).

## 🕐 Pendant ton absence du 24/10 (« continue sans mon accord ») : choix faits pour toi (à confirmer)
- **14.3b2, clé de l'audio gardé sur le poste** : une clé tirée au hasard par médecin, gardée chiffrée en base
  (plutôt que calculée à partir d'un secret du serveur : changer ce secret aurait rendu illisible l'audio gardé).
  Sans clé (serveur injoignable au tout début, page non sécurisée), **rien n'est écrit sur le poste** : l'audio reste
  en mémoire et part au serveur comme avant. Recommandé : jamais de son en clair sur le disque.
- **14.3e, durée maximale d'une session : 12 h** (une journée de travail), puis nouvelle connexion, même en restant
  actif. Autre choix possible : une constante (`SESSION_MAX_HEURES`).
- **Question ouverte (pas décidée)** : double authentification obligatoire pour les vrais comptes (14.3e2) —
  recommandé (données de santé, niveau « élevé » des règlements de 2017), mais cela change l'inscription : à toi.
- Aucune éval payante lancée (0 $).

## 🌙 Nuit du 20 au 21/10 : choix faits pour toi (à relire et confirmer)
Tes consignes (20/10 au soir) : continuer les étapes comme toujours, « oui » à chaque « on continue ? », budget des
évals **1,50 $** au total ; une question → l'option recommandée, écrite ici.
- **13.7, documents de Jarvis (certificat, courrier) demandés dans une autre langue que celle du compte** : écrits
  dans la **langue du compte** (papiers officiels du cabinet), sauf si le médecin demande une autre langue
  (« écris-le en russe »). Recommandé : un médecin réglé en hébreu qui écrit en russe à Jarvis veut en général un
  certificat en hébreu pour l'école ou l'employeur. Testé (scénario `message-russe-document-compte-hebreu`). Si tu
  préfères la langue du message, c'est une phrase de la règle à changer.
- **13.7, langue reconnue par le serveur** (pas une question, mais une décision technique à connaître) : la règle
  seule ne suffisait pas ; le serveur dit à l'IA dans quelle langue répondre (détail dans 13.7).
- **Non fait faute de budget** : Opus sur les 74 scénarios de Jarvis (~1,50 $) ; seuls les 18 scénarios touchés
  par la langue ont été mesurés sur Opus (18/18).
- **13.8b, marques retirées du registre israélien** (« Prozac », « Ciproxin ») : reconnues comme « Doliprane » (jamais
  ajoutées ; Jarvis propose la molécule et attend ton accord). Recommandé : les médecins diront encore ces noms
  longtemps ; sans cela, Jarvis répondait seulement « vérifiez le nom ». Si tu ne le veux pas : retirer
  `ETRANGERES["Israël"]`.
- **13.8, complétude** : aucune autre source que le registre officiel n'a été ajoutée (pas besoin : aucun trou).
- **14.3b, audio d'une écoute coupée gardé dans le navigateur** : déconnexion par le menu = question puis effacement
  (annuler le garde pour « Reprendre ») ; déconnexion automatique = gardé pour reprendre ; tout est effacé au bout de
  48 h. Recommandé : ne jamais perdre en silence l'audio d'une consultation, ne jamais le laisser traîner sur un
  poste. Autre choix possible : effacer aussi à la déconnexion automatique (perte possible de minutes d'audio).
- **14.3c, audio d'une écoute coupée jamais reprise, sur le serveur** : au bout de **7 jours** sans reprise, tout ce
  qui reste est transcrit, puis l'audio est effacé ; tu peux toujours « Relancer la rédaction ». Recommandé : une
  consultation coupée se reprend le jour même ; 7 jours laissent de la marge (week-end, panne). Autre durée
  possible : une constante (`ABANDON_JOURS`).
- **14.1, niveau de sécurité visé** : j'ai recommandé dans le document de viser le niveau **élevé** des règlements
  de 2017 (un logiciel pour beaucoup de cabinets, hébergé au même endroit, peut en dépasser les seuils). C'est à
  confirmer par l'avocat ; rien n'est codé pour l'instant.
- Dépensé : 13.6b Haiku 0,011 $ + Opus 0,27 $ ; 13.7 Haiku ~0,07 $ + Opus 0,33 + 0,10 + 0,06 $ ; 13.8b Opus 0,11 $
  → **~0,98 $** en tout (reste ~0,52 $).

## 🆕 Demandes du 26/10/2026 (à préciser avec toi AVANT toute étape ; rien n'est commencé)

**Réponses du propriétaire (26/10) = décisions** :
- Entrée des données (16.1) : il ne connaît pas les logiciels des cabinets privés israéliens → **Claude cherche** lesquels sont les plus
  utilisés en Israël ; but : qu'un cabinet transfère ses dossiers « sans rien perdre » ; toutes les pistes sont permises,
  même une IA qui lit un site / une fiche avec l'accord du médecin. Sortie : Claude cherche la meilleure solution
  (recommandé au départ : ZIP du cabinet entier = PDF lisible par patient + fichier de données).
- Pas d'export automatique mensuel. Import : **toute** l'information que MedScribe sait héberger ; ce qui n'a pas de place dans
  MedScribe sera montré au médecin (« peut-on s'en passer ? »).
- Messagerie (16.5) : **deux modes** : (a) adresse MedScribe (patients : rendez-vous, PDF ; collègues) = simple boîte, Jarvis n'y touche
  pas ; (b) boîte privée du médecin (Gmail / Outlook) = Jarvis trie et montre ce qui concerne le cabinet. Le mode (b) est
  possible mais lourd (autorisation Google / Microsoft, loi, texte envoyé à Anthropic) : d'abord l'avocat. Messagerie entre
  médecins de MedScribe : **idée gardée pour plus tard**, rien à faire maintenant.
- Archives (16.3) : message « Bienvenue dans les archives ! » ; recherche manuelle d'un patient ET robot Zikaron (tête différente
  de Jarvis, en bas à droite, aucun lien avec lui) ; Zikaron peut toujours proposer une restauration (confirmée d'un clic) ;
  la liste des archives ne s'affiche plus.
- Jarvis (16.4) : propose la suite seulement quand c'est vraiment utile.
- Messagerie : rendez-vous / PDF des patients par **e-mail d'abord** ; **page de prise de rendez-vous partageable (créneaux libres de
  l'agenda) = étape 16.7, voulue « à tout prix »** (après 16.5). Jarvis **peut** retrouver et résumer les messages de la boîte
  MedScribe quand le médecin le lui demande (« montre-moi les messages de Mme Cohen ») : il est voulu « tout-puissant ».
- Réglage de Claude (demande du 26/10) : étapes Sonnet (16.3, 16.4) en **effort medium** (high seulement si bloqué) ; étapes Opus
  (16.1, 16.2, 16.5, 16.7) en **effort high**.
- Ordre : au choix de Claude : d'abord les étapes Sonnet (16.3, 16.4), puis Opus (16.1, 16.2, 16.5).
- [x] **16.1 Étude « entrer et sortir ses données »** 🤖 Opus : fait le 25/10 → `docs/etude_import_export.md` (détail : archive).
- [x] **16.2 Import et export complet** 🤖 Opus : fait le 25/10 (16.2a export ZIP, 16.2b import CSV, 16.2c import d'un export ; Réglages → « Mes données »).
- [x] **16.3 Zikaron devient un robot flottant** 🤖 Sonnet : fait le 25/10.
- [x] **16.4 Jarvis propose la suite** 🤖 Sonnet : fait le 25/10 (règle 16, 3 scénarios d'éval, ≈ 0,15 $).
- [ ] **16.5 Messagerie du médecin** 🤖 Opus (demande n° 1) : découpée le 25/10 d'après tes réponses du 26/10. Mode (a) seulement : une
  **adresse MedScribe par médecin** (patients : rendez-vous, PDF ; collègues), simple boîte que Jarvis ne trie pas mais lit et
  résume quand le médecin le lui demande. Tant que le domaine et le fournisseur ne sont pas choisis (✋), tout marche en
  **simulation** (comme les SMS) : rien ne part, rien n'arrive de l'extérieur, mais tout est testé.
  - [x] **16.5a Étude courte** 🤖 Opus : fait le 25/10 → `docs/etude_messagerie.md` (fournisseur recommandé : Amazon SES à Tel-Aviv ; détail : archive).
  - [x] **16.5b Adresse e-mail du patient** 🤖 Opus : fait le 25/10 (`patients.email` chiffré + empreinte, accord daté ; détail : archive).
  - [x] **16.5c Recevoir un e-mail** 🤖 Opus : fait le 25/10 (`courriels.recevoir`, contrôles d'expéditeur, purge nocturne ; détail : archive).
  - [x] **16.5d Écran « Messagerie »** 🤖 Sonnet : fait le 25/10. Menu ✉️ avec pastille « non lus » ; écran `#/messagerie` : dossiers
    (réception, non lus, patients, inconnus, indésirables, envoyés), lecture (marque lu, journalisée), rattacher / détacher
    (famille = choix du médecin), pièces jointes en téléchargement, PDF → « documents reçus » à relire (colonne
    `pieces_jointes_courriel.fichier_id`), réponse en texte **seulement à un expéditeur vérifié**, à son « De : » (jamais « Répondre à »),
    **simulée** (`courriels.envoi`, rien ne part : l'envoi réel + limites = 16.5e). Migration `e6f7a8b9c0d1` (3 colonnes). 6 langues,
    hébreu / arabe ; aperçu : 5 écrans. E-mails rattachés dans l'export du cabinet ; l'import les compte « ignorés » avec les SMS.
    **Défaut corrigé** : l'e-mail d'un patient archivé arrivait dans une boîte masquée → il arrive maintenant chez les inconnus.
    Limites : pas de suppression manuelle (purge 90 j / 30 j), pas de recherche, e-mails non rattachés absents de l'export.
  - [ ] **16.5e Envoyer aux patients** 🤖 Opus : confirmation / rappel de rendez-vous et PDF d'une consultation validée, depuis
    l'adresse MedScribe du médecin, seulement avec l'accord e-mail du patient ; PDF par lien sécurisé (✔️ ci-dessous) ; 2e façon d'envoyer par l'API de SES ;
    limites d'envoi ; historique chiffré ; journal. Découpée le 25/10 (nuit) :
    - [x] **16.5e1 Envoi réel** 🤖 Opus (fait le 26/10, nuit ; 19 tests `test_courriels_envoi.py`, migration `a1c2e3f4b5d6`) : `COURRIEL_ENVOI` = simulation (défaut) | smtp | ses (API SESv2, signature AWS v4 écrite
      à la main, vérifiée sur l'exemple officiel d'AWS) ; `courriels.envoyer` = SEUL point d'envoi (adresse « De : » du médecin,
      aucun « Répondre à », limites par médecin / jour et par destinataire / jour, `envoi` simule / envoye / echec + référence) ;
      `repondre` (16.5d) passe par lui. Migration (genre, référence, empreinte du destinataire).
    - [x] **16.5e2 Rendez-vous par e-mail** 🤖 Opus (fait le 26/10, nuit ; `app/courriels_patients.py`, `POST /api/rdv/{id}/confirmation`, 14 tests) : confirmation (bouton de l'agenda) et rappel 24 h avant (par e-mail si le SMS
      ne peut pas partir), textes sans donnée médicale en 6 langues, accord e-mail du patient exigé.
    - [x] **16.5e3 PDF par lien sécurisé** 🤖 Opus (fait le 26/10, nuit ; `app/liens.py`, page `/document/…`, migration `b2d3f4a5c6e7`, 24 tests) : lien de 14 jours (jeton gardé haché), page publique, ת״ז demandée, 5 essais
      puis lien bloqué, révocable, chaque ouverture et chaque échec au journal ; le PDF n'est jamais dans l'e-mail.
    - [x] **16.5e4 Écrans** 🤖 Sonnet (fait le 26/10, nuit, sur Opus ; aperçu : 3 nouveaux écrans regardés, seul échec = `ecoute_notes`, ancien, voir 16.8) : boutons (agenda, consultation validée), liens envoyés et révocation, état des envois
      dans « Envoyés », aperçu.
  - [x] **16.5f Jarvis lit la boîte** 🤖 Opus (fait le 26/10, nuit ; outil `lire_messagerie`, règle 17, garde-fou serveur `OUTILS_LECTURE`, 17 tests ; évals 3/3 Haiku puis 3/3 Opus, ≈ 0,125 $) : outils en lecture seule (« montre-moi les messages de Mme
    Cohen », « résume les e-mails de ce matin ») ; le texte d'un e-mail = des données, jamais des ordres (comme les documents
    reçus) ; toute action proposée après la lecture d'un e-mail passe par la confirmation du médecin ; règles et outils fixes
    (cache intact) ; scénarios d'éval dont un e-mail piégé (« annule tous les rendez-vous ») : **coût annoncé avant**.
  - [x] **16.5g Revue de sécurité de la messagerie** 🤖 Opus (fait le 26/10, nuit) : 3 alertes (`rafale_courriels`, `envois_massifs`,
    `essais_liens`) + procédure d'incident ; carte des données (R14 à R17) et textes clients fr / he ; relecture de 16.5b–f :
    aucun nouveau défaut (vérifiés : isolation, en-têtes, jeton haché et masqué, essais, limites, garde-fou de Jarvis).
    Reste pour le test d'intrusion (14.8) : la page publique `/document/…`. Texte d'origine : alerte sur une rafale d'e-mails reçus (`alertes.py`), carte des
    données et textes clients (`docs/clients/`) mis à jour, relecture de 16.5b à 16.5f.
  - [ ] **16.5h Adaptateur du fournisseur choisi** 🤖 Opus (après ✋ ton choix du fournisseur) : traduire sa notification
    en `CourrielEntrant` (SES : vérifier la signature SNS d'AWS, lire l'e-mail dans S3 puis l'y effacer) ; essai réel avec
    ton domaine (MX, SPF, DKIM, DMARC).
  - ✋ **Mode (b), Gmail / Outlook du médecin trié par Jarvis** : bloqué jusqu'à l'avis de l'avocat (autorisation Google /
    Microsoft, texte des e-mails envoyé à Anthropic) ; étude à écrire ensuite. Messagerie entre médecins : plus tard.
  - ✔️ **PDF au patient : lien sécurisé** (ta réponse du 25/10 : « ce que tu recommandes est bien ») : ת״ז demandée, 5 essais,
    14 jours, révocable, ouvertures au journal ; la page publique servira aussi à 16.7.
- [x] **16.7 Page de prise de rendez-vous pour les patients** 🤖 Opus (voulue à tout prix ; FAITE le 27/10, nuit, sauf l'essai avec un vrai SMS : ✋ fournisseur) : lien partageable, créneaux libres de l'agenda,
  confirmation par e-mail / SMS, anti-abus. Découpée le 26/10 (nuit ; choix recommandés pris pour toi, voir « Nuit du 26 au 27/10 ») :
  - [x] **16.7a Réglages** 🤖 Opus (fait le 27/10, nuit ; `app/prise_rdv.py`, Réglages → « Prise de rendez-vous en ligne », migration `c3e4a5b6d7f8`, 21 tests) : page activée ou non, lien public au hasard (changeable : un lien qui a fuité se remplace),
    heures d'ouverture par jour (défaut dim.–jeu. 8 h–13 h et 16 h–19 h), durée d'un créneau, jusqu'à quand, délai minimum ;
    écran dans Réglages ; migration.
  - [x] **16.7b Créneaux libres** 🤖 Opus (fait le 27/10, nuit ; `prise_rdv.creneaux_libres`, `GET /api/public/rdv/{lien}`, 14 tests dont le changement d'heure du 25/10) : heures d'ouverture moins les rendez-vous, le passé et le délai minimum, à l'heure du
    cabinet (changement d'heure compris) ; API publique sans aucun nom (seulement des heures).
  - [x] **16.7c Réserver** 🤖 Opus (fait le 27/10, nuit ; page `/rdv/<lien>` + `/rdv/annuler/<jeton>`, migration `d4f5a6b7c8e9`, 32 tests ; captures fr / he, 1440 et 390 px) : prénom, nom, portable, e-mail facultatif, **aucun motif** (pas de donnée médicale sur une page
    publique) ; code à 6 chiffres par SMS ou e-mail (en démo : affiché à l'écran), créneau tenu 10 min, 5 essais ; limites par
    adresse IP et par téléphone ; rendez-vous « pris en ligne » (jamais rattaché seul à un dossier) ; confirmation au patient
    avec un lien d'annulation ; page publique en 6 langues.
  - [x] **16.7d Écrans du médecin et revue** 🤖 Opus (fait le 27/10, nuit ; badge « en ligne », coordonnées, dossier pré-rempli ; alerte `rafale_demandes_rdv` ; carte des données R18) : rendez-vous « pris en ligne » marqués dans l'agenda et l'accueil, rattacher
    à un dossier ; aperçu ; revue de sécurité ; carte des données.
- [x] **16.8 Défaut de l'aperçu : notes de l'écoute en direct** 🤖 Opus (fait le 27/10, nuit : vrai défaut de l'interface, voir le commit) : l'étape `ecoute_notes` de `tools.apercu_ui` échoue
  à toutes les largeurs depuis 16.2 (notes en direct jamais affichées après « Reprendre » dans la démo) ; trouver si c'est
  l'outil ou l'application, puis corriger (test qui échoue d'abord).
- [ ] **16.6 Vérifications** 🤖 Sonnet (demande n° 5) : 5a faite le 26/10 (registre du ministère de la Santé israélien, 10 941 noms, du 21/10) ;
  5b = liste des changements de sécurité envoyée dans le chat.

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
- [ ] **`.env`** : `ACCESS_TOKEN_MINUTES=20` (il y reste 60) et ajouter `REDIS_PASSWORD=...` (requis par docker-compose).
- [ ] **Copie de secours de la clé** (14.3f) : recopier `ENCRYPTION_KEY` de ton `.env` en deux lieux hors de
  l'ordinateur (gestionnaire de mots de passe + papier sous enveloppe), jamais avec une sauvegarde de la base :
  `docs/securite/cles_fr.md`, section 2. Perdue = toutes les données illisibles.
- [ ] **GitHub** (0.2) : créer un dépôt **privé** vide, puis donner son adresse à Claude pour le relier et pousser.
- [ ] **Docker Desktop** : le relancer (il ne démarrait plus ; son processus a été arrêté par erreur le 13/10).
  Puis tester `docker compose up --build` (jamais testé en réel : 2.3, 5.4).
- [ ] **Service d'e-mails** : en choisir un (Brevo, Mailjet, SES...) et remplir les lignes `SMTP_*` du `.env` (6.3e).
- [ ] **Messagerie (16.5)** : acheter le domaine des adresses des médecins et choisir le fournisseur qui REÇOIT les e-mails
  (recommandé : Amazon SES à Tel-Aviv, voir `docs/etude_messagerie.md`) ; donner à l'avocat ses 6 questions (§5).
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
