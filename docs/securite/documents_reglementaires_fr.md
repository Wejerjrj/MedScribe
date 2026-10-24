# MedScribe — modèles des documents exigés par les règlements de 2017 (étape 14.2)

*Version du 21/10/2026. **Modèles à faire relire et compléter par l'avocat** : ils suivent les exigences des
Règlements sur la protection de la vie privée (sécurité des données) 2017 telles que résumées par des cabinets
d'avocats, sans citer d'articles ; les numéros d'articles, les seuils et les délais sont à vérifier sur le texte
hébreu officiel. Les passages entre « [ ] » sont à remplir. Ils reposent sur la carte des données (14.1,
`carte_des_donnees_fr.md`). Ce n'est pas un avis juridique.*

## 1. Document de définition de la base (à remplir par chaque cabinet client, pré-rempli par MedScribe)

- **Nom de la base** : dossiers médicaux du cabinet [nom du cabinet], tenus avec le logiciel MedScribe.
- **Détenteur (בעל המאגר)** : [nom du médecin ou de la clinique, n° de licence, adresse]. **Celui qui la garde
  (מחזיק)** : MedScribe [forme juridique, adresse], selon l'accord de traitement signé (14.7).
- **But** : soins aux patients du cabinet (consultations, dossier permanent, ordonnances, documents reçus,
  rendez-vous, rappels par SMS avec leur accord). Aucun autre usage (pas de publicité, pas de revente, pas
  d'entraînement d'IA).
- **Types de données** : identité du patient (nom, prénom, date de naissance, sexe, ת״ז, coordonnées, caisse
  maladie), données de santé (allergies, antécédents, traitements, consultations, transcriptions, comptes-rendus,
  ordonnances, documents reçus), enregistrements audio (effacés après transcription), consentements, messages SMS,
  journal des accès. Données « très sensibles » au sens de l'amendement 13.
- **Personnes concernées** : patients du cabinet ; le médecin (compte utilisateur).
- **Sources** : le médecin lui-même (saisie, dictée, enregistrement de la consultation avec l'accord du patient),
  documents remis par le patient ou envoyés par des laboratoires et confrères.
- **Transferts** : sous-traitants listés en section 4 (dont un hors d'Israël : Anthropic, États-Unis).
- **Personnes autorisées** : le médecin titulaire du compte [et : liste à tenir si des comptes de secrétaire sont
  ajoutés plus tard] ; chez MedScribe, seulement les personnes listées en section 3, pour la maintenance.
- **Niveau de sécurité** : [moyen / élevé : à fixer avec l'avocat ; recommandation : élevé].
- **Principaux risques** : voir la carte des données, section 8 (13 risques).
- Revu au moins une fois par an et à chaque changement important ; date de la dernière revue : [ ].

## 2. Procédure de sécurité des données (MedScribe)

1. **Accès** : chaque médecin n'accède qu'à ses patients (contrôle du serveur à chaque demande). Chez MedScribe,
   accès technique à la base et aux clés réservé aux personnes de la section 3, chacun avec un compte nominatif,
   double authentification obligatoire, retiré le jour de son départ.
2. **Identification** : mots de passe d'au moins [10] caractères, empreinte scrypt ; verrouillage après des échecs ;
   déconnexion après [15] minutes d'inactivité ; double authentification [obligatoire / proposée : à décider, 10.9].
3. **Chiffrement** : données de santé chiffrées dans la base ; liaisons en HTTPS (TLS) ; clés gardées hors de la
   base [coffre de clés de l'hébergeur, 14.5] ; rotation des clés [tous les … / après tout incident].
4. **Journal des accès** : chaque lecture et chaque modification d'un dossier est inscrite (qui, quoi, quand), sans
   contenu médical ; journal protégé contre la modification et gardé [durée légale à confirmer] (14.4) ; revu
   [chaque mois] pour repérer les accès anormaux.
5. **Sauvegardes** : copie chiffrée [chaque jour], gardée [ ] jours dans un autre lieu ; restauration essayée
   [chaque trimestre] (14.4).
6. **Mises à jour et failles** : dépendances vérifiées contre les failles connues [chaque mois] et à chaque
   version ; correctifs urgents appliqués sous [72 h] ; tests automatiques passés avant toute mise en ligne.
7. **Développement** : jamais de vraies données de patients dans les essais (données fabriquées) ; revue du code
   pour la sécurité (14.3) ; aucun secret dans le code.
8. **Postes de travail** : postes des personnes de la section 3 chiffrés, verrouillés, à jour ; aucune donnée de
   patient copiée sur un poste ou une clé USB.
9. **Sous-traitants** : seulement ceux de la section 4, sous contrat écrit, revus [chaque année].
10. **Audits** : revue interne [chaque année] ; test d'intrusion par une société extérieure avant le premier
    patient puis [tous les 18 mois, à vérifier pour le niveau élevé] (14.8).
11. **Incidents** : section 5.
12. **Formation** : les personnes de la section 3 lisent et signent cette procédure, une fois par an.

## 3. Responsable de la sécurité des données (ממונה על אבטחת מידע)

- **Nommé** : [nom], [fonction] ; **suppléant** : [nom]. Pour MedScribe aujourd'hui, une seule personne : [le
  propriétaire] — à confirmer avec l'avocat si un responsable extérieur est exigé (10.7).
- **Rôle** : tenir à jour ce dossier (définition, procédure, inventaire) ; vérifier son application ; suivre le
  journal des accès ; conduire la gestion des incidents (section 5) ; préparer les audits et le test d'intrusion ;
  rendre compte [chaque année] au dirigeant ; être consulté avant tout nouveau sous-traitant ou toute nouvelle
  fonction qui touche aux données.
- **Indépendance** : il ne vérifie pas son propre travail de développement sans un second regard [à organiser].
- **Personnes autorisées chez MedScribe** (accès technique) : [nom, rôle, date d'accès, date de retrait].

## 4. Inventaire des systèmes et des sous-traitants

| Élément | Rôle | Où | Données | Remarque |
|---|---|---|---|---|
| Serveur d'application (API) | interface et règles du logiciel | [hébergeur, pays] | toutes | 14.5 |
| Worker | transcription Whisper, tâches planifiées | [hébergeur, pays] | audio, transcriptions | Whisper sur le serveur |
| Base PostgreSQL | stockage | [hébergeur, pays] | toutes (champs médicaux chiffrés) | sauvegardes à mettre en place |
| Redis | file des tâches, limites de débit | [hébergeur, pays] | numéros de tâches, pas de contenu médical | à vérifier en 14.3 |
| Navigateur du médecin | utilisation | poste du médecin | jeton de session, audio en attente | audio en attente chiffré (14.3b2) |
| Anthropic | IA (rédaction, lecture des documents, assistants) | États-Unis | textes et PDF médicaux | accord de traitement et durée de conservation à régler (10.6) |
| Fournisseur de SMS | rappels, résultats | [à choisir] | numéro, texte du SMS | aujourd'hui en simulation |
| Fournisseur d'e-mails | lien de nouveau mot de passe | [à choisir] | e-mail du médecin | pas de donnée de patient |
| Registre des médicaments du ministère de la Santé | liste officielle, chaque semaine | Israël | aucune (téléchargement public) | — |
| Code source | développement | [dépôt privé] | aucune donnée de patient | jamais de secret dans le dépôt |

## 5. Procédure en cas d'incident de sécurité

1. **Repérer** : alerte automatique (14.6), signalement d'un médecin, d'un patient ou d'un sous-traitant. Toute
   personne de la section 3 prévient le responsable **immédiatement**.
2. **Contenir** : couper l'accès en cause (comptes, clés, serveur), révoquer les sessions, changer les secrets,
   garder les traces (journaux) intactes.
3. **Évaluer** : quelles données, combien de patients, quels cabinets, depuis quand ; incident « grave » ou non
   [critères du texte à vérifier].
4. **Signaler** : à l'Autorité de protection de la vie privée [délai et forme à vérifier, 10.11] ; aux cabinets
   détenteurs des bases touchées ; aux patients si [conditions à vérifier] ; au ministère de la Santé si exigé.
5. **Corriger** : réparer la cause, test qui prouve la réparation, contrôle par une seconde personne.
6. **Tenir le registre des incidents** : date, description, données touchées, mesures, signalements, leçons ; gardé
   [durée à vérifier].
7. **Exercice** : une simulation [chaque année] (14.6).
