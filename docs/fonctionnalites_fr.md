# MedScribe — le grand résumé de toutes les fonctionnalités (étape 17.10, nuit du 28 au 29/10/2026)

Pour toi (le propriétaire). **Chaque fonction est décrite en mots simples, avec la preuve qu'elle marche et les étapes pour la
vérifier toi-même.** Il est écrit en cinq parties :

1. **Ce qu'est MedScribe et ses garde-fous** (cette page, haut)
2. **Le médecin** : compte, patients, consultation, documents, Jarvis, agenda, messagerie, réglages (parties A à D)
3. **Le patient** : sa page de rendez-vous, son lien vers un PDF, son espace (partie E)
4. **La sécurité et les données** : ce que le serveur fait tout seul (partie F)
5. **Ce qui est en simulation, ce que je ne peux pas essayer, comment je l'ai vérifié** (partie G)

Légende : ✅ essayé par le robot (vrai navigateur, vrai site de démo) et marche · 🧪 vérifié par des tests automatiques (3 221 tests
gratuits, tous verts au 29/10/2026) · 👤 seulement toi (vrai micro, vrai téléphone, vrais envois) · ✋ attend une décision ou un achat.

**Lancer la démo** : double-clic sur **« Lancer la démo.bat »** (ou `python -m tools.demo --riche`), puis http://localhost:8001 ; les
identifiants sont affichés sur la page de connexion. C'est un cabinet israélien en hébreu (63 patients, ~250 consultations, agenda
plein), avec une IA **simulée** (rien n'est payant, rien ne sort). Pour repartir de zéro : « Remettre la démo à zéro.bat ».

---

## 1. Ce qu'est MedScribe

Un assistant de documentation médicale pour **médecins en Israël**. Le médecin parle (ou écrit) pendant la consultation ; MedScribe
**transcrit**, fait **rédiger par une IA un brouillon** de compte-rendu et d'ordonnance, que le médecin **corrige puis valide** (le
document est alors verrouillé) ; il en sort des **PDF**. Autour : le dossier permanent du patient, l'agenda, la messagerie, des
rappels, et deux assistants IA (**Jarvis**, qui agit sur les dossiers à la demande du médecin, et **Zikaron**, qui cherche dans les
archives). Depuis la nuit du 28/10, le patient peut aussi avoir **son espace** (lecture seule, éteint tant que l'avocat n'a pas répondu).

**Les garde-fous (ce que le produit ne fait jamais)** — tous vérifiés par des tests :
- L'IA **ne valide jamais rien** : le médecin valide ; un document validé ne se modifie plus (il se complète ou se corrige, avec l'ancienne
  version gardée).
- L'IA **n'invente pas** : chaque citation du brouillon est retrouvée mot pour mot dans la transcription ; un médicament doit exister dans le
  **registre israélien** (~11 000 noms) ; un chiffre jamais dit est signalé.
- **Un médecin ne voit jamais les patients d'un autre** (même réponse « introuvable » qu'un numéro qui n'existe pas) : testé route par route.
- **Aucune donnée de santé en clair** dans la base, les journaux ou le journal des accès.
- Le patient reçoit **ni diagnostic ni résultat par SMS ou e-mail** (seulement « un document vous attend » + un lien protégé).
- **Aucun vrai patient avant la fin de la phase 14** (sécurité et avis de l'avocat) ; rien n'est écrit « conforme » ou « validé par un avocat ».
- 6 langues : hébreu et arabe (de droite à gauche), français, anglais, russe, espagnol — aucune phrase non traduite (test).

---

# PARTIE A — Le médecin : compte, patients, consultation

### A1. Compte et connexion
| Fonction | Ce que ça fait | Preuve | Pour vérifier toi-même |
|---|---|---|---|
| Inscription | profil professionnel complet (adresse, licence, téléphone) obligatoire ; puis la page de **signature** (« Plus tard » possible) | ✅ 🧪 | « יצירת חשבון » → remplir → dessiner la signature |
| Connexion, session | jeton court (20 min, renouvelé tant que tu agis, **12 h au plus**) ; déconnexion après 15 min sans rien toucher | ✅ 🧪 | laisser l'onglet 15 min : message clair |
| **Double authentification obligatoire** | code à 6 chiffres (Google Authenticator) + 10 codes de secours ; sans elle, rien d'autre ne s'ouvre | ✅ 🧪 👤 | Réglages → « הפעלת אימות דו-שלבי » → QR avec ton vrai téléphone |
| Mot de passe oublié | e-mail identique que le compte existe ou non (rien ne se devine) | ✅ 🧪 | Connexion → « שכחת את הסיסמה? » |
| Photo, signature, préférences de rédaction | la signature (fond retiré, encre seule) est posée sur tes PDF ; les préférences guident l'IA | ✅ 🧪 | menu du compte → « החשבון שלי » |
| **Fermer son compte** | Réglages → « Fermer mon compte » (mot de passe + code 2FA) : accès coupé tout de suite, rien n'est effacé avant 30 jours (puis avis de l'avocat) | 🧪 | Réglages, en bas |
| Couleur du site, thème clair / sombre | un arc-en-ciel de 72 teintes, toutes lisibles (test des 360 teintes) | ✅ 🧪 | Réglages → « מראה » |

### A2. Les patients
| Fonction | Ce que ça fait | Preuve | Pour vérifier toi-même |
|---|---|---|---|
| Menu et recherche | par pages de 100 ; recherche mot par mot ; 2 068 patients : 10 à 26 ms par écran | ✅ 🧪 | taper « כהן » dans « חיפוש מטופל » |
| Fiche patient | ת״ז (chiffre de contrôle vérifié), caisse maladie, +972, e-mail, accords SMS / e-mail datés, allergies en **bandeau rouge**, photo, âge | ✅ 🧪 | « + מטופל חדש » → tout remplir |
| Dossier permanent | allergies, antécédents, traitements de fond, poids, taille, groupe sanguin : lus par l'IA à chaque consultation | ✅ 🧪 | fiche → « עריכת התיק » |
| Résumé médical PDF | une page pour le patient (dans sa langue) | ✅ 🧪 | fiche → « סיכום רפואי (PDF) » |
| Archiver, supprimer | un patient qui a des consultations validées est **archivé** (jamais effacé) ; sinon effacé avec tout ce qui le concerne | ✅ 🧪 | fiche → « מחיקה » ; Réglages → Archives |
| Import / export | ZIP du cabinet entier (en arrière-plan, chiffré, 24 h) ; import d'un fichier Excel (CSV) de patients ; doublons reconnus | ✅ 🧪 | Réglages → « 📦 » et « ייבוא מטופלים » |

### A3. La consultation (le cœur du produit)
| Fonction | Ce que ça fait | Preuve | Pour vérifier toi-même |
|---|---|---|---|
| **Consentement** | le patient **tape son nom complet** sous une phrase juridique israélienne (provisoire, ✋ avocat) ; un PDF de consentement est rangé au dossier | ✅ 🧪 | fiche → taper « prénom nom » |
| **Écoute en direct** (jusqu'à 1 h) | paquets de 30 s envoyés pendant que tu parles ; coupure de réseau ou de page : **rien n'est perdu**, « Reprendre » ; audio chiffré sur ton poste, **effacé dès qu'il est transcrit** | ✅ (faux micro) 🧪 👤 | « התחלת הקלטה » → parler → « סיום » ; 👤 vrai micro (17.5) |
| L'enregistrement continue si tu changes de page | barre en haut (durée qui avance) ; « Terminer » depuis la barre | ✅ 🧪 | pendant l'enregistrement, ouvrir l'agenda |
| **Notes en direct** | l'IA note les points importants pendant la consultation (chacun avec la phrase entendue) | ✅ 🧪 | sous l'enregistreur, un point par paquet |
| Transcription **locale** (Whisper) | sur ton serveur, rien ne sort ; deux modèles (hébreu : ivrit.ai ; autres langues : turbo) ; langue de chaque passage reconnue | 🧪 ✅ (4 % de mots faux sur 4,5 min d'hébreu) | — |
| **Brouillon** | compte-rendu (motif, symptômes, examen clinique, mesures, diagnostic présumé) + ordonnance (médicaments du registre, examens, recommandations) ; citations vérifiées ; **alertes** (allergie, interaction dangereuse, molécule en double) | ✅ 🧪 | à la fin de l'enregistrement, le brouillon s'ouvre |
| Corriger, valider | tout est modifiable avant « נבדק — אישור » ; ensuite **verrouillé** ; poids et taille du jour remplacent ceux du dossier | ✅ 🧪 | corriger puis valider |
| Médicament à la main | autocomplétion sur le registre ; « Doliprane » (marque française) refusé avec la molécule israélienne proposée | ✅ 🧪 | taper « acamol » puis « Doliprane » |
| **Médicaments fréquents** | tes médicaments habituels en un clic, avec ta posologie habituelle | ✅ 🧪 | dans l'ordonnance, rangée « Vos médicaments fréquents » |
| **Renouveler l'ordonnance** | une nouvelle consultation avec les mêmes médicaments, à relire | ✅ 🧪 | consultation validée → « Renouveler » |
| Consultation **sans enregistrement** | tu écris les notes toi-même ; aucune question, aucun PDF de consentement | ✅ 🧪 | fiche → onglet « ידני » |
| Compléments datés | on ajoute (résultats reçus…) sans toucher au document validé | ✅ 🧪 | consultation validée → écrire → ajouter |
| Correction après validation | l'ancienne version est **gardée** avec la raison | ✅ 🧪 | « עריכה » → raison → enregistrer |
| PDF | compte-rendu, ordonnance, consentement, avec ton en-tête et ta signature | ✅ 🧪 | consultation validée → boutons PDF |

---

# PARTIE B — Documents, Jarvis, Zikaron, agenda, tâches

### B1. Documents reçus (bilans, radios, courriers)
| Fonction | Ce que ça fait | Preuve | Pour vérifier toi-même |
|---|---|---|---|
| Déposer un PDF | contrôlé (vrai PDF, taille) puis **lu par l'IA** : type, date, émetteur, valeurs, conclusion ; chaque valeur est retrouvée dans le texte, sinon **alerte** ; un document qui donne des ordres à l'IA est signalé et ignoré | ✅ (IA simulée) 🧪 | fiche → « הוספת PDF » |
| Relire et valider | tu corriges, tu valides : le document entre dans le dossier (et dans le résumé médical) | ✅ 🧪 | ouvrir le document → valider |
| Prévenir le patient de ses résultats | **c'est toi** qui dis « bons » ou « à revoir » (jamais Jarvis) ; texte fixe, **aucune valeur ni diagnostic** ; rien ne part sans ton clic | ✅ (SMS simulé) 🧪 👤 | document validé → « להודיע למטופל » |

### B2. Jarvis, l'assistant du médecin (bouton 🤖 en bas de page)
Il comprend une phrase (écrite ou dictée) et **agit** sur tes dossiers avec **29 outils** : créer / chercher un patient, modifier son dossier,
ajouter ou retirer un médicament, symptôme, examen, diagnostic, recommandations ; compléter, renouveler, résumer une consultation ; lire
tout l'historique ; créer ou cocher une tâche ; créer, déplacer, annuler un rendez-vous ; préparer le message de résultats ; rédiger un document
(certificat, courrier) ; lire la messagerie ; ouvrir une page ; supprimer un patient (**toujours après ta confirmation**).
- Il répond **dans la langue de ton message**, jamais d'identifiant interne (« ID 3 »), refuse un médicament hors registre, vérifie allergies et doublons.
- **Un e-mail ne le fait jamais agir** : après avoir lu la messagerie, il ne peut plus rien écrire pendant le tour (testé avec un e-mail piégé).
- Preuve : 🧪 (des centaines de tests avec un faux Claude) ; vraie IA : 3/3 sur Haiku (rendez-vous, posologie, allergie en hébreu). ✅ simulé en démo.
- Essayer : 🤖 → « Prends rendez-vous à Dana Cohen jeudi à 10 h » ; 🎤 pour dicter ; ⚙️ pour les préférences. 👤 la vraie IA exige de lancer le site hors démo (≈ 0,03 $ par message sur Opus).

### B3. Zikaron, l'agent des archives
Dans l'espace Archives, tu demandes en langage naturel (« la consultation de Mme Cohen de jeudi 11 ») : il **cherche, lit, ouvre** et peut **proposer une
restauration** (seul ton clic la fait). Il ne voit que **tes** archives et n'écrit rien. ✅ (simulé) 🧪 · Essayer : Réglages → « 🗄️ כניסה לארכיון » → barre Zikaron.

### B4. Agenda, tâches
| Fonction | Ce que ça fait | Preuve | Pour vérifier toi-même |
|---|---|---|---|
| Rendez-vous | ajouter, déplacer, annuler ; chevauchement refusé ; heures d'Israël (jamais décalées) ; rendez-vous **sans dossier** puis dossier créé depuis le rendez-vous | ✅ 🧪 | accueil → « + תור » |
| Accueil du jour | frise de la journée (« en cours », « dans 25 min »), bouton « Démarrer » la consultation, panneau des tâches | ✅ 🧪 | accueil |
| Agenda mois / semaine | rendez-vous pris en ligne marqués 🌐 **et signalés par une pastille** tant que tu ne les as pas vus | ✅ 🧪 | menu 📅 |
| Tâches | ajouter, cocher, décocher, supprimer ; liées ou non à un patient | ✅ 🧪 | accueil, colonne de gauche |
| **Rappels SMS** 24 h avant | automatiques, texte fixe sans motif ; SMS **simulés** tant qu'aucun fournisseur n'est branché | ✅ 🧪 👤 | (voir « Messages envoyés » d'un patient) |

---

# PARTIE C — Messagerie, envois au patient, notifications

| Fonction | Ce que ça fait | Preuve | Pour vérifier toi-même |
|---|---|---|---|
| **Boîte MedScribe** | chaque médecin a une adresse (`dr.nom@cabinet…`) ; les e-mails des patients arrivent dans l'écran ✉️ ; **jamais de HTML** (texte seul), pièces jointes PDF / JPEG / PNG contrôlées, faux expéditeurs signalés | ✅ 🧪 (simulée) ; **Amazon SES prêt** (16.5h) | menu ✉️ |
| Lire, répondre, rattacher à un patient | un e-mail n'est rattaché à un dossier que si l'expéditeur est **vérifié** ET que l'adresse est celle du patient | ✅ 🧪 | ouvrir un e-mail → « rattacher » |
| Pièce jointe → documents reçus | un PDF d'e-mail passe par la relecture (rien n'entre sans ta validation) | ✅ 🧪 | e-mail « תוצאות בדיקות דם » → « הוספה למסמכים » |
| **PDF au patient par lien sécurisé** | e-mail sans aucune donnée médicale + lien unique ; le patient tape son ת״ז (5 essais, 14 jours, révocable) ; le PDF n'est jamais joint | ✅ 🧪 | consultation validée → « שליחת הקישור למטופל » ; le bouton est **grisé avec la raison** si ça ne peut pas partir |
| Confirmation et rappel de rendez-vous par e-mail | quand le SMS ne peut pas partir | 🧪 | agenda → un rendez-vous → confirmation |
| **Notifications** (téléphone, ordinateur) | rendez-vous pris en ligne, nouvel e-mail, compte-rendu prêt, **message d'un patient** ; texte fixe, **jamais un nom ni une donnée** | 🧪 👤 | Réglages → « התראות במכשיר זה » |
| **Site installable sur l'iPhone** (PWA) | « Partager → Sur l'écran d'accueil » : plein écran, icône ; l'écoute en direct marche sur Safari | 🧪 ✅ (Chrome « iPhone ») 👤 | essai fait le 28/10 par tunnel ; reste : notifications et écran verrouillé |
| **Page de rendez-vous en ligne** | une adresse au hasard par médecin ; calendrier des jours libres, les heures du jour choisi ; code à 6 chiffres par SMS ou e-mail ; aucun motif demandé | ✅ 🧪 | Réglages → « זימון תורים מקוון » → ouvrir le lien |

---

# PARTIE D — Réglages et outils

- **Langue** (6), **thème**, **couleur** ; **mon compte** (profil, signature, mot de passe, 2FA, **journal des accès** consultable) ✅ 🧪
- **Export du cabinet** en ZIP chiffré (en arrière-plan, barre de progression) et **import** (doublons reconnus) ✅ 🧪 ; **import Excel** de patients ✅ 🧪
- **Menu « ⋯ »** des actions rares d'une consultation, **pastilles** de nouveautés, accueil calme ✅
- **Démo** : `python -m tools.demo --riche` ; **aperçu automatique** de tous les écrans à 4 largeurs + sombre : `python -m tools.apercu_ui` ; de l'espace patient : `python -m tools.apercu_espace`

---

# PARTIE E — Le patient

### E1. Ses trois pages publiques (sans compte)
1. **Prendre rendez-vous** (`/rdv/<adresse>`) — voir partie C. Le patient reçoit une confirmation avec un lien pour annuler.
2. **Ouvrir un PDF** (`/document/<lien>`) — son ת״ז, puis le PDF ; 5 essais faux et le lien est bloqué. ✅ 🧪
3. **Son espace** (`/patient/<lien>`) — ci-dessous. **Éteint tant que l'avocat n'a pas répondu** (`ESPACE_PATIENT`) ; allumé dans la démo.

### E2. L'espace patient (17.9)
| Fonction | Ce que ça fait | Preuve |
|---|---|---|
| **Invitation** | depuis la fiche (« Espace patient ») : par SMS ou e-mail, seulement si le patient a donné son accord et a un ת״ז ; le bouton dit pourquoi il est grisé | ✅ 🧪 |
| **Connexion** | son **ת״ז + un code à 6 chiffres** envoyé aux coordonnées **du dossier** (jamais à une adresse tapée) ; 5 essais par code, blocage après 15 échecs, session de 30 min (8 h au plus), fermée après 10 min sans geste | ✅ 🧪 |
| **Ce qu'il voit** | identité, dossier médical, **consultations validées** (compte-rendu, ordonnance, compléments) avec PDF, documents validés, rendez-vous à venir. **Jamais** la transcription, les brouillons, les alertes de l'IA, les notes, les tâches ni les e-mails | ✅ 🧪 (liste blanche testée) |
| **Il ne modifie rien** | « Demander une modification » = un **message au médecin** (pastille à l'accueil + notification sans contenu) ; le médecin le marque lu puis traité, le patient voit où il en est | ✅ 🧪 |
| **Jarvis du patient** | explique son dossier en mots simples, **sans aucun avis médical** (« demandez à votre médecin »), **aucun outil**, 101 en cas d'urgence, 40 questions par jour ; chaque échange est gardé chiffré et **lisible par le médecin** | ✅ (simulé) 🧪 ; éval payante prête (14 cas), **non lancée** |
| 6 langues, hébreu et arabe de droite à gauche, aux couleurs de ton cabinet, téléphone d'abord | ✅ |
| **Côté médecin** | fiche → « Espace patient » : inviter, renvoyer, **fermer l'accès**, **changer l'adresse**, lire ses messages, relire ce que Jarvis lui a expliqué | ✅ 🧪 |

**Essayer tout de suite** : `python -m tools.demo --riche` affiche l'adresse de l'espace de **מרים כהן** (déjà ouvert, avec un message et une question à Jarvis).
Sur cette page : « Recevoir mon code » → **en démo le code s'affiche à l'écran** → ת״ז **208660241** → tes onglets. Puis, en médecin : fiche de מרים כהן → « Espace patient ».
✋ **L'avocat** doit répondre aux 7 questions de `docs/lancement_fr.md` §11 (délai avant d'afficher un diagnostic, mineurs, IA face au patient…).

---

# PARTIE F — La sécurité et les données (ce que le serveur fait tout seul)

| Protection | En clair |
|---|---|
| **Chiffrement** | toute donnée de santé est chiffrée en base ; **rotation des clés** sans rien perdre ; copie de secours de la clé ✋ (toi) |
| **Audio** | chiffré sur ton poste, effacé dès qu'il est transcrit ; jamais de son en clair sur le disque du serveur |
| **Journal des accès** | qui a fait quoi (jamais le contenu) ; **scellé** par une chaîne de signatures (une ligne modifiée se voit) ; gardé 7 ans |
| **Alertes** | accès en masse, rafale d'échecs de connexion, journal altéré, rendez-vous inondés : une ligne au journal + un message (webhook) |
| **Sauvegardes** | copie chiffrée chaque nuit, **relue aussitôt**, 14 copies |
| **Limites** | débit par adresse IP, essais par code, quotas par jour (e-mails, SMS, Jarvis du patient) |
| **Isolation** | un médecin ne voit jamais les patients d'un autre ; un patient ne voit jamais le dossier d'un autre (test route par route) |
| **Pages publiques** | liens au hasard (256 bits ou 96 bits selon l'usage), jamais dans les journaux ; en-têtes stricts, aucun script en ligne |
| **Dépendances** | la liste des failles connues de chaque bibliothèque est vérifiée (`pip_audit`) |
| **E-mails reçus** | texte seul, liens jamais cliquables d'office, pièces jointes contrôlées sur leur **contenu** ; notification d'Amazon SES vérifiée (signature, notre rubrique, notre seau) |

Documents pour l'avocat : `docs/securite/` (carte des données et analyse des risques R1 à R19 en français ET en hébreu, clés, incident, hébergement).
**Rien n'est « conforme » tant que l'avocat et un test d'intrusion extérieur (14.8) ne l'ont pas dit.**

---

# PARTIE G — Simulation, limites et vérification

### G1. Ce qui tourne en SIMULATION (rien ne part, rien n'est payé)
| Quoi | Pourquoi | Pour passer au vrai |
|---|---|---|
| E-mails reçus et envoyés | pas de domaine ni de compte AWS | `docs/messagerie_ses_fr.md` (code prêt, 58 tests, ✋ toi) |
| SMS (codes, rappels, invitations) | pas de fournisseur | choisir Brevo ou Twilio (phase 11, ✋) |
| IA de la démo | gratuit | hors démo : `ANTHROPIC_API_KEY` ; Opus 5.5 pour la vente (✋ avocat pour Fable 5.1) |
| Espace patient | avocat | `ESPACE_PATIENT=true` après sa réponse |
| Paiement des abonnements | n'existe pas | à construire quand tu lances la vente |

### G2. Ce que je ne peux PAS essayer (à faire par toi, dans ta liste ✋ de la ROADMAP)
Ton **vrai micro** (17.5) · un **vrai téléphone** pour la 2FA · de **vrais e-mails et SMS** · **Safari sur ton iPhone** (notifications, écran verrouillé) · l'application iOS (compte Apple + Mac) ·
l'avis de l'**avocat** · surtout **un vrai médecin** qui s'en sert une journée.

### G3. Comment j'ai vérifié, cette nuit
- **3 221 tests automatiques**, tous verts (suite complète relancée après chaque grosse étape).
- **Aperçu automatique de tous les écrans** (`tools.apercu_ui`) : un vrai Chrome pilote le site, prend des captures à plusieurs largeurs (téléphone 390 px, grand écran 1440 px, sombre) et
  signale texte cassé, clé de traduction affichée, débordement et erreur JavaScript. Résultat de la passe de cette nuit : voir la dernière ligne de la ROADMAP (section « Nuit du 28 au 29/10 »).
- **Parcours du patient** (`tools.apercu_espace`) : lien → code → ת״ז → onglets → message au médecin → question à Jarvis → hébreu → écran du médecin : **sans anomalie**.
- **Essai complet de A à Z** du 27/10 (`docs/essai_complet_fr.md`) : 48 parcours sur 48, vrai Whisper (4 % de mots faux), vraie IA sur Haiku (≈ 0,004 $).
- **Argent dépensé cette nuit : 0 $** (aucune éval payante lancée).

### G4. Les décisions qui t'attendent
Fournisseur SMS · domaine + compte AWS (e-mails) · avocat (consentement, espace patient, IA aux États-Unis, conservation) · test d'intrusion · hébergeur ·
prix de vente (17.1b) · carte graphique (`docs/etude_gpu_fr.md`) · compte Apple. Tout est réuni dans **`docs/lancement_fr.md`** (qui consulter, quoi demander, combien ça coûte).
