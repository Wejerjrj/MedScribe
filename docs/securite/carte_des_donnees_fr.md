# MedScribe — carte des données et analyse des risques (étape 14.1)

*Version du 21/10/2026, mise à jour le 29/10/2026 (messagerie du médecin, étapes 16.5b à 16.5h ; page de rendez-vous, 16.7 ; espace patient, 17.9), établie à partir du
code de l'application à ces dates. Document de travail pour l'avocat
(vie privée et santé) et pour le propriétaire du projet. **Ce n'est pas un avis juridique** : ce qui touche à la loi
est écrit sous forme de questions (section 10). Aucune donnée de vrai patient n'a encore été traitée : tous les
essais ont été faits sur des données fabriquées.*

## 1. Le produit en bref

MedScribe est un logiciel vendu à des médecins en Israël (cabinets privés, d'abord des médecins généralistes).
Pendant la consultation, il **écoute** (avec l'accord écrit du patient), **transcrit** la parole sur le serveur, et
fait **rédiger par une IA un brouillon** de compte-rendu et d'ordonnance que le médecin corrige puis **valide**. Il
garde le **dossier permanent** du patient (allergies, antécédents, traitements), les **documents reçus** (bilans,
radios, courriers en PDF), l'agenda, des tâches, et envoie (plus tard) des **SMS** aux patients qui l'acceptent. Deux
assistants IA aident le médecin : **Jarvis** (agit sur les dossiers à sa demande) et **Zikaron** (cherche dans les
archives). L'interface existe en 6 langues (hébreu, arabe, russe, français, anglais, espagnol).

Rôles probables, **à confirmer par l'avocat** : le médecin ou la clinique = détenteur de la base (בעל מאגר) ;
MedScribe = prestataire qui la garde pour lui (מחזיק) ; Anthropic (l'IA), l'hébergeur, les fournisseurs de SMS et
d'e-mails = sous-traitants.

## 2. Où passent les données

```
 Navigateur du médecin ──(HTTPS)──► Serveur MedScribe (API + worker) ──► Base PostgreSQL (champs médicaux chiffrés)
   │ jeton de session                  │ Whisper (transcription) : SUR le serveur, rien ne sort
   │ audio en attente d'envoi          ├──► Anthropic (États-Unis) : textes et PDF à lire par l'IA
   │                                   ├──► Fournisseur de SMS (pas encore choisi : rien ne part aujourd'hui)
   │                                   ├──► Fournisseur d'e-mails (pas encore choisi) : lien de nouveau mot de passe
   │                                   └◄─► Boîte MedScribe du médecin (16.5, fournisseur pas encore choisi : tout est
   │                                        simulé) : e-mails reçus des patients ; envoyés (rendez-vous, lien vers un PDF)
   └── PDF téléchargés, export complet d'un patient (sortent du système, chez le médecin)
 Patient (sans compte) ──(HTTPS)──► page publique /document/<lien> : son ת״ז, puis le PDF (16.5e3)
 Patient (sans compte) ──(HTTPS)──► page publique /rdv/<lien> : créneaux libres, réservation avec un code (16.7)
 Patient invité ──(HTTPS)──► /patient/<lien> : son ת״ז + un code reçu aux coordonnées du dossier ; lecture seule, Jarvis du patient (17.9, éteint par défaut)
```

L'hébergeur du serveur n'est **pas encore choisi** (étape 14.5 ; de préférence des serveurs en Israël).

## 3. Carte des données

« Chiffré » = chiffré dans la base (Fernet : AES-128 + HMAC, clé du serveur). « En clair » = lisible par quiconque
lit la base.

| Donnée | Où elle est gardée | Protection | Qui y accède | Combien de temps |
|---|---|---|---|---|
| Compte du médecin : e-mail, nom, spécialité, adresse et téléphone du cabinet, n° de licence, photo | base | en clair (photo : en clair) | le médecin | tant que le compte existe |
| Mot de passe du médecin | base | empreinte scrypt (jamais le mot de passe) | personne | tant que le compte existe |
| Double authentification (secret, codes de secours), signature manuscrite, préférences de rédaction de l'IA | base | chiffré | le médecin | tant que le compte existe |
| Identité du patient : nom, prénom, date de naissance, sexe | base | **en clair** (sert à la recherche) | le médecin du patient | tant que le patient existe (archivage possible) |
| Patient : téléphone, adresse, ת״ז, caisse maladie, médecin traitant, groupe sanguin, poids, taille | base | chiffré | le médecin du patient | idem |
| Dossier permanent : allergies, antécédents, traitements de fond | base | chiffré | le médecin du patient | idem |
| Consultation : transcription, compte-rendu, ordonnance, alertes, compléments datés, anciennes versions | base | chiffré | le médecin du patient | jamais effacée, sauf avec le patient |
| Consentement du patient (PDF signé de son nom tapé) | base | chiffré (contenu et nom du fichier) | le médecin | avec la consultation / le patient |
| Audio de l'écoute en direct : paquets de 30 s | base | chiffré | personne (le serveur seulement) | **effacé dès qu'il est transcrit** ; écoute jamais reprise : tout transcrit puis effacé au bout de 7 jours (14.3c) |
| Audio de l'écoute en direct : en attente d'envoi | **navigateur du médecin** (IndexedDB) | chiffré (AES-GCM ; clé propre au médecin, donnée seulement au médecin connecté, jamais écrite sur le poste ; 14.3b2) | le médecin connecté | jusqu'à sa réception par le serveur ; **48 h au plus** ; effacé à la déconnexion voulue, après accord (14.3b) |
| Audio envoyé d'un bloc (ancien navigateur) | **disque du serveur** (fichier temporaire) | chiffré (clé tirée au hasard pour chaque fichier, chiffrée par la clé du serveur ; 14.3f2) ; déchiffré en mémoire seulement, pour Whisper | personne (le serveur seulement) | effacé après la transcription |
| Notes prises en direct par l'IA | base | chiffré | le médecin | effacées avec l'audio de la consultation |
| Documents reçus (PDF), lecture faite par l'IA | base | chiffré | le médecin du patient | tant que le patient existe |
| Rendez-vous : heure | base | en clair | le médecin | tant que le compte existe |
| Rendez-vous : motif, nom d'un nouveau patient ; tâches | base | chiffré | le médecin | idem |
| SMS : numéro, texte | base | chiffré | le médecin | tant que le patient existe |
| Patient : adresse e-mail (+ empreinte HMAC pour le retrouver), accord daté aux e-mails | base | chiffré (empreinte : non réversible) | le médecin du patient | tant que le patient existe |
| E-mails reçus dans la boîte du médecin : expéditeur, objet, texte (jamais de HTML), pièces jointes PDF / JPEG / PNG contrôlées | base | chiffré | le médecin | rattachés à un patient : avec lui ; **non rattachés : 90 jours ; pourriels : 30 jours** (16.5c) |
| E-mails envoyés (réponses, confirmations et rappels de rendez-vous, liens vers un PDF) : destinataire, objet, texte, état | base | chiffré (le lien vers un PDF y est **masqué**) | le médecin | comme les e-mails reçus |
| Page de rendez-vous en ligne : réservation (prénom, nom, portable, e-mail facultatif ; **aucun motif**) | base | chiffré ; téléphone : empreinte HMAC pour les limites ; jetons de la demande, du code et de l'annulation : empreintes seulement | le médecin | demande : tant que le compte existe ; rendez-vous : comme les autres |
| Lien vers un PDF envoyé au patient | base | **seule l'empreinte SHA-256 du jeton** ; jamais le PDF (refait à chaque ouverture) | le patient qui a le lien ET son ת״ז | **14 jours**, 5 numéros faux puis bloqué, révocable (16.5e3) |
| Espace patient (17.9, éteint par défaut) : accès du patient (adresse au hasard, état, dernière connexion), empreinte du code de connexion | base | adresse : non secrète ; code : **empreinte HMAC**, 10 min, jamais le code | le patient qui a l'adresse, son ת״ז ET le code reçu ; le médecin voit l'état | tant que le patient existe ; fermé à tout moment par le médecin |
| Espace patient : messages du patient au médecin ; questions du patient à Jarvis et réponses | base | chiffré | le médecin du patient (le patient relit les siens) | tant que le patient existe (durée à fixer avec l'avocat, question 11) |
| Journal d'audit : qui, quelle action, sur quoi, quand | base | en clair, **sans contenu médical** | le médecin (le sien) | **aucune durée fixée, rien d'effacé** |
| Journaux techniques du serveur | disque / console | sans donnée médicale (règle du code) | administrateur du serveur | selon l'hébergeur (non réglé) |
| Conversation avec Jarvis ou Zikaron | **page du navigateur** seulement | — | le médecin | perdue à la fermeture de la page ; rien gardé sur le serveur |
| Jeton de session | navigateur (onglet) | expire (20 min, renouvelé si le médecin est actif ; 12 h au plus depuis la connexion, 14.3e) | le médecin | jusqu'à la fermeture de l'onglet |
| PDF du compte-rendu, de l'ordonnance, des certificats | fabriqués à la demande | — | le médecin | **pas gardés** par le serveur ; le téléchargement est noté au journal |
| Export complet d'un patient (JSON) | téléchargé chez le médecin | — | le médecin | hors du système dès le téléchargement |
| **Export du cabinet entier (ZIP, 19.7)** | fichier sur le disque du serveur (`EXPORT_DIR`), fabriqué par le worker | **chiffré** (clé tirée au hasard, scellée par la clé du serveur), jamais en clair sur le disque | le médecin (connecté) | **24 h** après être prêt, puis effacé (vérifié chaque heure) ; chaque demande et chaque téléchargement au journal |
| Liste des médicaments israéliens | serveur | publique | tous | mise à jour chaque semaine |
| **Sauvegardes** | copie chiffrée de la base chaque nuit, relue aussitôt (14.4c), 14 copies | chiffrée (clé du serveur) | `BACKUP_DIR` | dossier sur un autre serveur que la base, `pg_dump` 16 dans l'image du worker à vérifier chez l'hébergeur (14.5) |

Isolation : chaque médecin ne voit que ses patients (même réponse « introuvable » pour le patient d'un autre médecin
que pour un patient qui n'existe pas). Il n'y a pas encore de compte de secrétaire ni d'assistant.

## 4. Ce qui sort vers Anthropic (l'IA, aux États-Unis)

| Fonction | Ce qui est envoyé |
|---|---|
| Compte-rendu et ordonnance | la transcription de la consultation + le dossier permanent (allergies, antécédents, traitements), **sans** le nom ni la ת״ז du patient (mais la transcription contient ce qui a été dit, noms compris) |
| Notes en direct | la transcription, au fil de la consultation |
| Jarvis | le message du médecin, le nom et la date de naissance du patient affiché, son dossier, les résultats des recherches (d'autres patients peuvent y figurer), l'historique de ses consultations validées, les documents validés ; le profil du médecin |
| Documents reçus | **le PDF entier** (il contient le nom et souvent la ת״ז) + son texte ; l'identité du dossier n'est jamais envoyée à part |
| Zikaron | le message et les archives du médecin trouvées par la recherche |
| Jarvis lit la boîte MedScribe (16.5f) | à la demande du médecin seulement : jusqu'à 10 e-mails (expéditeur, objet, texte, 2 000 caractères chacun) ; jamais les pourriels |
| Dictée à Jarvis, transcription | **rien** : Whisper tourne sur le serveur MedScribe |

Durée pendant laquelle Anthropic garde ces données, et accord de traitement : **non réglés aujourd'hui** (question
10.6). Le modèle de vente choisi (Opus 5.5) a été préféré à Fable 5.1 notamment parce que ce dernier exige 30 jours
de conservation chez Anthropic : choix final avec l'avocat.

## 5. Clés et secrets

- Deux secrets dans le fichier `.env` du serveur : la clé de signature des sessions et la **clé de chiffrement** de
  la base. Ils sont sur le **même serveur** que la base : qui vole le serveur entier peut lire les données.
- Changement de la clé de chiffrement sans perte (anciennes clés en lecture seule, rechiffrement de la base) et
  copie de secours de la clé (perdue = données illisibles) : procédure dans `cles_fr.md` (14.3f).
- Les secrets ne sont jamais écrits dans le code ni dans les journaux.

## 6. Durées de conservation et effacement (aujourd'hui)

- Supprimer un patient efface tout ce qui le concerne (consultations, documents, SMS, rendez-vous, tâches, audio).
  Un patient qui a des consultations validées s'**archive** (lecture seule) ; l'archivage n'efface rien.
- Une consultation validée ne s'efface jamais seule ; les corrections gardent l'ancienne version.
- Seul l'audio est effacé automatiquement : dès sa transcription ; une écoute jamais reprise, au bout de 7 jours (tout
  est transcrit avant) ; dans le navigateur, au bout de 48 h.
- Messagerie (16.5) : e-mails non rattachés à un patient effacés au bout de 90 jours, pourriels au bout de 30 jours
  (chaque nuit) ; un lien vers un PDF meurt au bout de 14 jours. Durées proposées, à valider par l'avocat
  (`docs/etude_messagerie.md`, §5).
- **Aucune durée légale n'est encore appliquée** (dossier médical, journal d'audit, SMS, comptes fermés) : à fixer
  avec l'avocat (question 10.4) puis à programmer (14.4).

## 7. Mesures déjà en place

Mots de passe scrypt ; verrouillage après des échecs ; déconnexion après inactivité ; révocation des sessions ;
double authentification **obligatoire depuis 14.3e2 (25/10)** ; données médicales chiffrées dans la base ; isolation
par médecin ; journal d'audit des actions et des lectures (dossier, consultation, document, archives) ; politique
de sécurité du navigateur stricte (CSP) ; limites de débit ; consentement du patient vérifié par le serveur et gardé
en PDF ; l'IA ne fait que proposer (rien n'entre au dossier sans validation du médecin) ; texte venu de documents
extérieurs traité comme des données, jamais comme des consignes (PDF piégés testés) ; SMS seulement avec l'accord
daté du patient ; aucun vrai patient tant que la phase 14 n'est pas finie.
Messagerie (16.5) : expéditeur contrôlé (SPF / DKIM / DMARC du fournisseur) avant tout rattachement à un patient ;
HTML jamais gardé ; pièces jointes contrôlées d'après leur contenu ; limites de réception et d'envoi ; aucune donnée
médicale dans un e-mail envoyé ; PDF remis par lien (ת״ז, 5 essais, 14 jours) et jamais en pièce jointe ; jeton du
lien gardé haché et absent des journaux ; Jarvis ne fait que lire la boîte et ne peut plus rien modifier après avoir
lu un e-mail (testé avec un e-mail piégé) ; alertes de rafale d'e-mails, d'envois en masse et d'essais de ת״ז (16.5g).

## 8. Analyse des risques

| # | Risque | Mesure en place | Ce qui manque (étape) |
|---|---|---|---|
| R1 | Vol de la base de données | champs médicaux chiffrés | noms et dates de naissance en clair ; clé sur le même serveur (14.3, 14.5) |
| R2 | Vol du serveur entier ou de ses secrets | — | clé de chiffrement gardée à part (coffre de clés de l'hébergeur), rotation (14.3, 14.5) |
| R3 | Compte d'un médecin volé (mot de passe deviné, hameçonnage) | verrouillage, sessions révocables, 2FA obligatoire (14.3e2) ; alertes d'accès en masse et de rafale d'échecs (14.6) | alerte de connexion depuis un lieu inhabituel ; récupération d'un compte sans téléphone ni codes |
| R4 | Poste du médecin perdu ou partagé | session d'onglet, inactivité ; audio en attente chiffré sur le poste, 48 h au plus (14.3b, 14.3b2) | un onglet resté ouvert sur un poste non verrouillé donne accès à tout : consigne au médecin de verrouiller son poste (14.5) |
| R5 | Sous-traitant IA aux États-Unis | rien d'identifiant envoyé à part ; l'IA n'agit pas seule | accord de traitement, durée de conservation, transfert hors d'Israël (14.5, question 10.6) |
| R6 | Perte des données (panne, erreur, rançongiciel) | sauvegarde chiffrée nocturne, relue aussitôt (14.4c) ; journal des accès scellé, 7 ans (14.4a) ; audio oublié effacé après 24 h (14.4b) | copies sur un autre serveur, restauration à l'échelle réelle chez l'hébergeur (14.5) |
| R7 | Accès abusif par quelqu'un de MedScribe (administrateur) | aucun écran d'administration | procédure d'accès, journal des accès techniques, séparation des rôles (14.2, 14.4) |
| R8 | Journal d'audit modifié ou effacé | — | journal inaltérable et durée de conservation (14.4) |
| R9 | Document piégé (texte caché adressé à l'IA) | ignoré par l'IA, signalé au médecin (testé) | test d'intrusion extérieur (14.8) |
| R10 | Erreur de l'IA (valeur fausse, médicament inventé) | contrôles du serveur, validation par le médecin | évaluations régulières (déjà faites à chaque changement) |
| R11 | SMS envoyé au mauvais numéro ou contenu médical par SMS | accord daté, modèles fixes sans résultat chiffré | choix et contrat du fournisseur (14.5) |
| R12 | Fuite non détectée | journal d'audit | détection, alertes, procédure de signalement à l'Autorité (14.6) |
| R13 | Faille du code ou d'une bibliothèque | tests automatiques (plus de 2 000) | revue complète type OWASP, failles connues des dépendances (14.3), test d'intrusion (14.8) |
| R14 | Faux expéditeur, hameçonnage par la boîte MedScribe | contrôles SPF / DKIM / DMARC, bandeau « non vérifié », jamais rattaché, liens jamais cliquables d'office (16.5c) | choix du fournisseur et vrai domaine (✋ 16.5h) |
| R15 | E-mail piégé adressé à Jarvis (« annule tous les rendez-vous ») | texte = donnée ; aucune écriture possible après la lecture d'un e-mail (serveur) ; éval avec un e-mail piégé (16.5f) | test d'intrusion (14.8) |
| R16 | Lien vers un PDF transféré, deviné ou intercepté | jeton de 256 bits haché, ת״ז demandée, 5 essais, 14 jours, limite par adresse IP, révocable, alerte (16.5e3, 16.5g) | 2e facteur par SMS si l'avocat l'exige (question 2 de l'étude 16.5a, §5) |
| R17 | Compte de médecin volé qui envoie des e-mails en masse | limites d'envoi par jour et par destinataire, alerte d'envois en masse (16.5e1, 16.5g) | — |
| R18 | Page de rendez-vous inondée (faux rendez-vous, créneaux bloqués, SMS coûteux) | code à 6 chiffres, créneau tenu 10 min, limites par adresse IP, par téléphone et par médecin, champ piège, lien changeable, alerte `rafale_demandes_rdv` (16.7) | captcha si l'attaque se produit vraiment |
| R19 | Espace patient : accès par une autre personne (téléphone partagé, SIM échangée, adresse transférée) ; explication erronée de l'IA au patient | ת״ז + code à 6 chiffres envoyé aux coordonnées du dossier (jamais à une adresse tapée), 5 essais par code, blocage après 15 échecs, session de 30 min avec une clé à part, fermeture par le médecin ; IA sans aucun outil, règles « expliquer, jamais conseiller », échanges lisibles du médecin ; éteint par défaut (17.9) | avis de l'avocat (question 11), test d'intrusion (14.8) |

## 9. Niveau de sécurité visé

Les données sont médicales : au moins le niveau **moyen** des règlements de 2017. Un logiciel vendu à de nombreux
cabinets et hébergé au même endroit peut dépasser les seuils du niveau **élevé** (nombre de personnes dans la base,
nombre de personnes autorisées). **Recommandation : viser dès maintenant le niveau élevé**, quitte à ce que
l'avocat confirme qu'il n'est pas exigé.

## 10. Questions pour l'avocat

1. Qui est le détenteur de la base (בעל מאגר) et qui la garde (מחזיק) : le médecin, la clinique, MedScribe ? Une
   base par médecin ou une base unique pour tous les clients ? Faut-il l'enregistrer auprès de l'Autorité ?
2. Quel niveau des règlements de 2017 (moyen ou élevé) s'applique, compte tenu des seuils (nombre de personnes,
   nombre d'utilisateurs autorisés) et d'un hébergement commun à tous les cabinets ?
3. Le consentement que le patient signe en tapant son nom (texte hébreu fourni) suffit-il pour l'enregistrement, la
   transcription et la lecture par une IA ? Que faut-il y ajouter (sous-traitant aux États-Unis, durée de
   conservation) ?
4. Durées de conservation obligatoires : dossier médical (selon la réglementation du ministère de la Santé),
   consentements, journal des accès, SMS, comptes de médecins fermés. Que faire du dossier d'un médecin qui quitte
   MedScribe ?
5. Les circulaires du ministère de la Santé (cloud 2/2021, cybersécurité 2022) s'appliquent-elles à un cabinet
   privé et à son fournisseur de logiciel ?
6. Envoi de textes médicaux à Anthropic (États-Unis) : conditions du transfert hors d'Israël (règlements de 2001),
   accord de traitement, durée de conservation acceptable (zéro ? 30 jours ?).
7. Faut-il un responsable de la sécurité des données chez MedScribe, chez chaque médecin, ou les deux ?
8. Les noms, prénoms et dates de naissance des patients peuvent-ils rester en clair dans la base (pour la recherche)
   si le reste est chiffré, ou faut-il tout chiffrer ?
9. La double authentification est obligatoire depuis le 25/10 (14.3e2) : confirmer ce choix et la procédure de récupération d'un compte sans téléphone ni codes de secours.
10. Que doit contenir l'accord entre le médecin et MedScribe, et les textes donnés au patient (politique de
    confidentialité) ?
11. En cas de fuite : délais et destinataires du signalement (Autorité, patients, ministère de la Santé) ?
12. Assurance cyber : est-elle exigée ou seulement recommandée ?

## 11. Suite prévue (phase 14)

14.2 documents exigés par les règlements (définition de la base, procédure de sécurité, inventaire, incident) ;
14.3 revue de sécurité complète du code ; 14.4 journal des accès inaltérable, durées de conservation, sauvegardes ;
14.5 hébergeur et sous-traitants ; 14.6 incidents et fuites ; 14.7 textes pour les clients ; 14.8 test d'intrusion
par une société extérieure. **Aucun vrai patient avant la fin de la phase 14.**
