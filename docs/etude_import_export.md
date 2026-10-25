# Étude 16.1 — entrer et sortir ses données (25/10/2026)

## Ce que j'ai cherché (et ce que je n'ai PAS trouvé)
Recherche web (anglais et hébreu) des logiciels de cabinet privé les plus utilisés en Israël : **aucune source
indépendante** ne donne de parts de marché (seulement des pages commerciales : Klinix, DOCTOR Clinix, Tipulog…
cités à titre d'exemples, pas de classement). Je n'invente donc aucun format propriétaire. Conséquence de méthode :
un cabinet qui arrive d'un ancien logiciel peut presque toujours en tirer, au pire, un **tableau Excel/CSV** de ses
patients et des **PDF** ; c'est ce que MedScribe sait lire sans dépendre d'un éditeur.

## Sortie (le médecin part ou garde une copie)
Options : (a) JSON par patient (existe déjà) ; (b) ZIP du cabinet entier ; (c) format officiel (FHIR). 
**Choix : (b)** — un ZIP `medscribe_cabinet_AAAA-MM-JJ.zip` :
- `donnees.json` : tout le cabinet, format MedScribe versionné (`format: "medscribe-cabinet"`, `version: 1`) ;
- `patients.csv` : identité + dossier permanent, lisible dans Excel (UTF-8 avec BOM, hébreu OK) ;
- un dossier par patient : un PDF lisible par consultation validée (compte-rendu, ordonnance) + les fichiers reçus ;
- `LISEZ-MOI.txt`.
FHIR écarté : lourd, aucun cabinet israélien ne l'attend d'un export de ce type. Pas d'export automatique mensuel.
Sécurité : route protégée comme les autres (2FA, isolation par médecin), journalisée (`export`), jamais de donnée
de santé dans les logs ; le ZIP est fabriqué en mémoire/fichier temporaire effacé aussitôt.

## Entrée (le médecin arrive)
**Choix, trois portes, de la plus fiable à la plus souple :**
1. **ZIP/JSON MedScribe** (retour d'un export, ou autre cabinet MedScribe) : restauration exacte.
2. **CSV / Excel des patients** (n'importe quel logiciel) : colonnes reconnues par leur titre (français, anglais,
   hébreu), écran d'aperçu avant import, doublons signalés (même nom + date de naissance), **colonnes sans place
   dans MedScribe listées au médecin** (« peut-on s'en passer ? ») avant de confirmer.
3. **PDF/dossiers non structurés** : déjà couverts par les « documents reçus » (lecture par l'IA + relecture du
   médecin, étape 11.10) ; pas de nouveau moteur en 16.2. Une lecture IA de tout un ancien dossier = idée gardée,
   exige l'avocat (texte envoyé à Anthropic).
Règles : taille limitée, rien n'est écrit tant que le médecin n'a pas confirmé l'aperçu, tout passe par les mêmes
validations que le formulaire (`PatientIn`), isolation par médecin, une ligne d'audit par import, aucun contenu
importé n'est une consigne pour l'IA.

## « Exemples »
L'écran d'import propose de télécharger un **fichier exemple** (CSV de 3 patients fictifs, en-têtes français et
hébreux) pour savoir quoi préparer.

## Découpage de 16.2 (une sous-étape à la fois, tests d'abord)
- **16.2a** export du cabinet entier (ZIP) ;
- **16.2b** import CSV de patients (aperçu, doublons, colonnes ignorées) + fichier exemple ;
- **16.2c** import d'un ZIP/JSON MedScribe (consultations, fichiers, rendez-vous).
