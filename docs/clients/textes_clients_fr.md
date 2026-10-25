# MedScribe — textes juridiques pour les clients (brouillon pour l'avocat) — version française

**Statut : brouillon écrit par l'équipe technique, pas un avis juridique.** Ce qui est entre crochets [ ] est un choix ou
une information à remplir par l'avocat ou le propriétaire. La description technique correspond au code au 25/10/2026
(voir `docs/securite/`). **La version de référence est l'hébreu** (`textes_clients_he.md`) ; celle-ci sert au propriétaire
pour relire. Rien à publier avant l'accord de l'avocat.

Trois textes : (A) accord de traitement des données médecin ↔ MedScribe, (B) conditions d'utilisation, (C) politique de
confidentialité.

## A. Accord de traitement des données (le médecin = « détenteur de la base » ; [société] = « sous-traitant »)

1. **Rôles.** Le médecin est responsable des données de ses patients. MedScribe les traite en son nom, selon ses
   instructions (l'usage du logiciel). [Avocat : qualification des rôles selon la modification n° 13 et les règlements de
   sécurité de 2017.]
2. **But.** Documentation médicale : enregistrement et transcription, brouillon de compte-rendu et d'ordonnance, agenda,
   documents, assistant Jarvis. Aucun autre usage. **Les données des patients ne servent jamais à entraîner des modèles**,
   ne sont ni vendues ni partagées à des fins commerciales.
3. **Données.** Identité du patient (nom, naissance, ת״ז, téléphone), données médicales, documents, données du médecin.
   Sensibilité **élevée**.
4. **Sécurité (état actuel).** Données médicales chiffrées en base ; documents et audio en attente chiffrés sur disque
   (AES-256-GCM) ; mots de passe scrypt ; double authentification disponible [obligatoire ? étape 14.3e2] ; session de 12 h
   au plus ; isolation totale entre médecins ; **journal des accès scellé** (chaîne HMAC) gardé 7 ans [à confirmer] ;
   sauvegarde chiffrée quotidienne relue aussitôt ; alertes sur accès anormal ; clé de chiffrement gardée à part ; audio en
   attente effacé après 24 h ; test d'intrusion externe avant tout vrai patient [14.8].
5. **Sous-traitants.** (1) Hébergeur : [nom, lieu en Israël]. (2) Anthropic (IA), sous-traitant aux États-Unis : reçoit le
   texte de la consultation et le dossier utile, **jamais l'audio** (Whisper tourne chez nous) ; rétention [zéro / 30 jours
   selon l'accord obtenu]. (3) Fournisseur SMS : [nom]. (4) Fournisseur e-mail : [nom]. Liste tenue à jour ; changement
   annoncé [30] jours avant, le médecin peut s'y opposer.
6. **Conservation et effacement.** Tant que le compte est actif et selon les durées légales du dossier médical [7 ans ?].
   L'audio brut n'est pas gardé après transcription (écoute abandonnée : transcrite puis effacée à 7 jours). À la fin du
   contrat : export complet (existe déjà) puis effacement sous [90] jours, sauf les sauvegardes (14 copies, tournantes).
7. **Incident.** MedScribe prévient le médecin **sans délai** et l'aide à signaler à l'Autorité de protection de la vie
   privée et aux patients (procédure : `docs/securite/incident_fr.md`). [Délai contractuel : __ heures.]
8. **Droits des patients.** MedScribe aide le médecin (consultation, correction : disponibles dans le logiciel).
9. **Contrôle.** Le médecin peut demander les mesures de sécurité et un résumé du test d'intrusion.
10. **Responsabilité** [avocat]. **Droit applicable** : israélien ; tribunaux de [ville].

## B. Conditions d'utilisation

1. **Le service.** MedScribe aide à documenter. **Ce n'est pas un médecin** et ne pose ni diagnostic ni traitement. Tout
   brouillon (compte-rendu, ordonnance, alerte médicamenteuse) est une proposition : **le médecin relit, corrige et valide**
   avant verrouillage et signature. Il reste responsable du contenu validé.
2. **Qui.** Médecin autorisé en Israël [n° de licence]. Compte personnel, mot de passe non partagé. Le médecin sécurise son
   poste (verrouillage, mises à jour).
3. **Consentement du patient.** Le médecin recueille le consentement à l'enregistrement et au traitement AVANT d'enregistrer.
   Le logiciel l'exige et produit le formulaire PDF en hébreu ; on n'enregistre pas sans lui.
4. **Interdit.** Données de personnes qui ne sont pas ses patients, contournement de la sécurité, usage non médical, prêt
   d'accès.
5. **Disponibilité.** [Niveau de service __ %], maintenance annoncée ; pas de garantie de continuité. Le médecin garde un
   moyen de secours pour documenter en cas de panne.
6. **Prix, paiement** [à remplir]. **Résiliation** à tout moment ; export puis effacement (A, art. 6).
7. **Propriété.** Les données appartiennent au médecin et à ses patients ; le logiciel à MedScribe.
8. **Responsabilité, garanties** [avocat]. 9. **Changements** : préavis [30] jours. 10. **Droit** : israélien.

## C. Politique de confidentialité (médecins et patients)

**Qui nous sommes.** [Société, adresse, e-mail du responsable de la vie privée si requis.] Le médecin est responsable de la
base ; nous traitons pour lui.

**Quelles données.** Du médecin : nom, licence, e-mail, téléphone, adresse du cabinet, signature, préférences. Des patients
(via le médecin) : identité, données médicales, enregistrements de consultation (avec leur accord). Techniques : journal des
accès (qui a fait quoi, quand ; jamais de contenu médical), adresse IP pour se protéger des attaques par devinette.

**Pourquoi.** Pour la documentation demandée par le médecin, la sécurité et nos obligations légales. Jamais pour la
publicité, la vente ou l'entraînement de modèles.

**Avec qui.** Seulement les sous-traitants de l'accord (A, art. 5), le minimum nécessaire. L'IA est chez Anthropic
(États-Unis) : du texte seulement, jamais l'audio ; [rétention : __]. [Avocat : base légale du transfert hors d'Israël et
information du patient.]

**Combien de temps.** Dossier : tant que le médecin le détient et comme la loi l'exige. Enregistrement : effacé après
transcription (7 jours au plus si coupé). Journal des accès : 7 ans. Sauvegardes : 14 dernières.

**E-mails du cabinet (patients).** Avec votre accord (donné au médecin, daté), le cabinet peut vous écrire depuis son
adresse MedScribe : confirmation et rappel de rendez-vous, lien vers un document. Ces e-mails ne contiennent aucune
information médicale ; un document (compte-rendu, ordonnance) n'est jamais joint : vous l'ouvrez par un lien personnel
en tapant votre numéro d'identité (valable [14] jours). Les e-mails que vous envoyez au cabinet sont gardés chiffrés ; s'ils
ne sont rattachés à aucun dossier, ils sont effacés après [90] jours. Le médecin peut demander à l'assistant IA de les
lire ou de les résumer (texte envoyé à Anthropic, comme ci-dessus). [Avocat : forme de l'accord et durées.]

**Comment c'est protégé.** Chiffrement, isolation entre médecins, authentification, journal scellé, surveillance,
sauvegarde chiffrée, tests d'intrusion (détail en A, art. 4).

**Vos droits.** Patient : consulter, corriger, effacer ses données : s'adresser au médecin, que nous aidons. Médecin :
exporter le dossier, supprimer le compte. **Incident** : nous prévenons le médecin sans délai, qui signale comme requis.
**Contact** : [e-mail]. **Dernière mise à jour** : [date].

---

## Ce qui manque encore pour que ces textes servent (suite de 14.7)

- ✋ Relecture par l'avocat israélien, tous les [ ] remplis, version hébraïque signée de référence.
- Intégration dans l'application (acceptation des conditions à l'inscription, lien vers la politique) : **pas faite**,
  à décider après l'avocat (les textes peuvent changer).
