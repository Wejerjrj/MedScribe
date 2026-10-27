# Le jour où tu lances la vente — tout au même endroit (étape 18.1, 27/10/2026)

*Pour toi seul, le jour où tu décides de vendre MedScribe. Tu y trouves, dans l'ordre : les décisions à prendre, qui consulter et
quoi lui demander, quoi acheter (avec mon conseil et le prix), ce que je fais ensuite, et le budget total. Rien n'est acheté
aujourd'hui : tout tourne en simulation. Les prix ont été lus le 27/10/2026 (sources dans `docs/couts_fr.md`) : **le jour J, je
les relis avant que tu paies quoi que ce soit** (une étape de recherche, gratuite). Taux : 1 $ ≈ 3,7 ₪.*

Ce document est le point d'entrée ; le détail est dans :
`docs/couts_fr.md` (tous les prix) · `docs/securite/hebergement_fr.md` (hébergeur, Anthropic) · `docs/etude_messagerie.md`
(e-mails) · `docs/securite/test_intrusion_fr.md` (test d'intrusion) · `docs/securite/carte_des_donnees_fr.md` (données, risques,
12 questions pour l'avocat) · `docs/clients/` (textes juridiques à faire relire) · ROADMAP, phase 15 (carte graphique).

---

## 0. Le chemin en une page

| Quand | Quoi | Coût |
|---|---|---|
| **Semaine 1** | Les 4 décisions de la section 1 ; demander les **devis gratuits** : comptable, avocat, 3 sociétés de test d'intrusion, courtier, opérateur SMS | 0 |
| **Semaine 1** | Écrire à **Anthropic** (accord de traitement, rétention zéro) ; parler à **2 ou 3 médecins pilotes** | 0 |
| **Semaines 2 à 4** | Créer la **société** (comptable) ; **avocat** : il relit nos documents et répond aux questions de la section 2 | comptable + avocat (devis) |
| **Semaine 2** | Acheter le **domaine** et ouvrir le **compte AWS** à Tel-Aviv (200 $ de crédit offert) → je branche les vrais e-mails | ≈ 40 $/an + quelques centimes |
| **Semaines 3 à 5** | **Carte graphique** : essai d'un jour (8 à 18 $), puis je refais toute la phase 15 ; je mets MedScribe sur les serveurs de Tel-Aviv | voir section 4 |
| **Semaines 5 à 8** | **Test d'intrusion** (14.8) sur la copie en ligne, je corrige, re-test | 5 000 à 35 000 $ |
| **Avant le 1er patient** | Assurance signée, textes juridiques validés par l'avocat, contrat avec les médecins, encaissement des abonnements prêt | devis |
| **Puis** | Médecins pilotes (1 à 3) sur de vrais patients, mesures réelles, ajustement du prix | voir section 5 |

**Règle d'or** : aucun engagement d'un an avant d'avoir mesuré ; tout ce qui se loue à l'heure s'arrête quand on veut.

---

## 1. Les 4 décisions à prendre d'abord (toi)

1. **Le prix de vente et le modèle d'IA** (étape 17.1b, reportée). Le chiffre clé : avec Opus 5.5, l'IA seule coûte **≈ 62 à 121 $
   par médecin actif et par mois** (230 à 450 ₪) ; à **349 ₪ on perd de l'argent** (détail : `couts_fr.md` §6). Les leviers : prix
   plus haut (**≈ 500 à 900 ₪** pour couvrir Opus), Sonnet 5.5 pour les notes en direct (moitié prix, qualité à remesurer), forfait de
   consultations, SMS en option payante. **Mon conseil** : un prix pilote élevé pour 2 ou 3 médecins de confiance, remesurer le coût réel
   pendant un mois, puis fixer le prix public.
2. **La forme de la société** (avec le comptable) : il en faut une pour le domaine `.co.il` (personne morale), les contrats (hébergeur,
   Anthropic, médecins), l'assurance et les factures.
3. **Qui tu vises d'abord** : cabinets privés (le plus simple) ou cliniques / caisses maladie (קופות חולים) — elles exigeront souvent
   un hébergeur précis, une certification (ISO 27001) et un test d'intrusion récent.
4. **Comment les médecins paient** : **rien n'existe encore dans MedScribe pour encaisser les abonnements** (paiement par carte,
   factures israéliennes, relances, arrêt d'un compte impayé). À décider avec le comptable : un prestataire de paiement israélien ou
   international qui accepte une société israélienne (à vérifier le jour J), puis je l'intègre (nouvelle étape, ≈ quelques jours).

---

## 2. Qui consulter, et quoi leur demander (dans cet ordre)

Pour ne pas payer dans le vide : **envoie d'abord les documents, avec des questions fermées, et demande un prix forfaitaire**.

### 2.1 Expert-comptable / conseiller fiscal (en premier)
- Forme de la société (חברה בע״מ ou indépendant עוסק) pour vendre un logiciel par abonnement ; capital ; compte bancaire professionnel.
- TVA sur un abonnement vendu à des médecins (eux-mêmes exonérés ou non ?) ; factures électroniques ; obligation de « facture
  autorisée » (חשבונית ישראל) au-dessus d'un montant.
- Coûts payés à l'étranger (AWS, Anthropic, en dollars) : TVA, déduction, taux de change.
- Le prestataire de paiement le plus simple pour un abonnement mensuel en shekels.
- Son prix (tenue des comptes par mois, création de la société).

### 2.2 Avocat israélien en vie privée et santé numérique (pas un généraliste)
**Lui envoyer** : `docs/securite/` (carte des données, documents réglementaires, hébergement, clés, incident), `docs/clients/`
(textes pour les médecins et les patients, en brouillon), `docs/etude_messagerie.md`, le texte de consentement (dans l'application).
**Lui demander un devis forfaitaire** pour : relire ces documents, répondre aux questions ci-dessous, écrire le contrat
médecin ↔ MedScribe et la politique de confidentialité. Les questions (fermées, regroupées) :

*Rôles et obligations*
1. MedScribe est-il « détenteur » (בעל מאגר) ou « sous-traitant » (מחזיק) de la base de chaque médecin ? Une base par médecin ou une
   seule ? Faut-il l'enregistrer auprès de l'Autorité de protection de la vie privée ?
2. Quel niveau des règlements de 2017 sur la sécurité des données s'applique (moyen ou élevé), avec un hébergement commun à tous les
   cabinets ? (nous visons « élevé »)
3. Faut-il un responsable de la sécurité des données chez MedScribe, chez chaque médecin, ou les deux ?
4. Les circulaires du ministère de la Santé (cloud 2/2021, cybersécurité 2022) s'appliquent-elles à un cabinet privé et à son
   fournisseur de logiciel ?

*L'IA aux États-Unis (Anthropic)*
5. Envoyer le texte des consultations à Anthropic (États-Unis) est-il permis (règlements de 2001 sur le transfert hors d'Israël) ? Avec
   quel consentement du patient et quelle information du médecin ?
6. Une rétention de 30 jours chez Anthropic est-elle acceptable si la rétention zéro est refusée ? (le modèle Fable 5.1 l'exige)
7. Quelles clauses doivent figurer dans les contrats avec l'hébergeur et avec Anthropic (modification n° 13, en vigueur depuis août 2025) ?

*Le patient*
8. Le consentement que le patient donne en tapant son nom (texte hébreu fourni) suffit-il pour l'enregistrement, la transcription et
   la lecture par une IA ? Que faut-il y ajouter ?
9. Remettre un PDF médical par lien sécurisé + ת״ז (14 jours, 5 essais) : suffisant, ou faut-il un 2e facteur (code par SMS) ?
10. L'accord du patient pour recevoir SMS et e-mails : un accord daté coché par le médecin suffit-il ?
11. **L'espace patient** (étape 17.9, écrit et testé, **éteint** tant que vous n'avez pas la réponse : réglage `ESPACE_PATIENT`) : le
    patient lit en ligne ce que le médecin a validé, écrit au médecin et interroge un assistant IA qui explique son dossier sans
    jamais donner d'avis médical (règles : `app/llm/jarvis_patient.py`). Questions fermées :
    a. Le compte-rendu, le diagnostic présumé et l'ordonnance peuvent-ils apparaître chez le patient dès la validation, sans que le
       médecin les lui ait annoncés ? Sinon : délai, ou bouton « ne pas montrer au patient » (à coder si oui).
    b. Connexion par ת״ז + code reçu par SMS ou e-mail aux coordonnées du dossier (5 essais, blocage après 15 échecs, session de
       30 min, 8 h au plus) : niveau d'identification suffisant pour des données de santé ?
    c. Mineurs et personnes sous tutelle : l'invitation part au téléphone du dossier (souvent celui d'un parent). À partir de quel
       âge l'enfant a-t-il son propre accès ? Qui peut ouvrir celui d'un enfant ?
    d. L'assistant IA face au patient : permis ? Mentions obligatoires (« ne remplace pas votre médecin », 101 en cas d'urgence : déjà
       affichées) ? Qui est responsable d'une explication erronée ? Les échanges (gardés chiffrés, lisibles par le médecin) : combien
       de temps les garder ?
    e. Ses questions partent chez Anthropic (États-Unis) : quelle information ou quel accord du patient ajouter ?
    f. Les messages du patient au cabinet entrent-ils dans le dossier médical (donc conservés comme lui) ? Le journal de ce que le
       patient a ouvert (gardé 7 ans, sans contenu) doit-il lui être montré ?
    g. Droit de rectification : le bouton « demander une modification » (le médecin lit puis corrige) suffit-il ? Délai de réponse ?
*Conservation et incidents*
12. Durées de conservation obligatoires (le médecin peut désormais **fermer son compte** : accès coupé, rien effacé pendant 30 jours ; ensuite ?) : dossier médical, consentements, journal des accès (7 ans prévus), SMS, e-mails (un e-mail non
    rattaché : 90 jours proposés), comptes de médecins fermés ; que faire du dossier d'un médecin qui quitte MedScribe ?
13. Noms, prénoms et dates de naissance peuvent-ils rester en clair (pour la recherche) si tout le reste est chiffré ?
14. En cas de fuite : délais et destinataires du signalement (Autorité, patients, ministère de la Santé) ?
15. La double authentification obligatoire et la procédure pour débloquer un médecin qui a perdu son téléphone et ses codes : conformes ?
16. L'assurance cyber est-elle exigée ou seulement recommandée ?

*Plus tard*
17. Lire la boîte Gmail / Outlook privée du médecin par Jarvis (mode b) : possible ? à quelles conditions ?
18. Relire le contrat de la société de test d'intrusion.

### 2.3 Conseil en réglementation des dispositifs médicaux (ministère de la Santé, אמ״ר) — **avant de vendre**
- MedScribe rédige des brouillons que le médecin valide, et **signale** des allergies, des interactions et des doublons de molécules :
  est-ce un **dispositif médical logiciel** (SaMD) en Israël ? De quelle classe ?
- Un enregistrement est-il obligatoire avant la vente ? Délai et coût ?
- Si oui : quelles fonctions faudrait-il retirer ou présenter autrement pour ne pas être un dispositif médical (ex. alertes présentées
  comme « rappel » plutôt que « aide à la décision ») ? *Je ne tranche pas : à faire confirmer par écrit.*

### 2.4 Ministère de la Santé et Autorité de protection de la vie privée (par écrit, souvent gratuit)
- L'avocat 2.2 sait par où passer ; poser les questions 2, 4 et 5 par écrit pour avoir une réponse officielle.

### 2.5 Anthropic (par e-mail, gratuit) — **le point le plus important**
- L'accord de traitement des données (DPA) signé ; la **rétention zéro** (ZDR) pour notre compte ; la durée de conservation par défaut
  (sources contradictoires : 7 ou 30 jours) ; la liste de leurs sous-traitants ; le lieu de traitement.
- Le modèle de vente en dépend : Opus 5.5 (mesuré partout ; aucune exigence de rétention connue, à confirmer par eux) ou
  Fable 5.1 (30 jours de rétention exigés).

### 2.6 Sociétés de test d'intrusion (3 devis)
- Leur envoyer le périmètre : `docs/securite/test_intrusion_fr.md`.
- Demander : expérience en santé ou finance (2 références), prix **forfaitaire** avec **re-test compris**, dates, lettre d'attestation
  utilisable auprès des cliniques, rapport avec gravité (CVSS) et correctifs, interdiction du déni de service.

### 2.7 Courtier en assurance
- Assurance **cyber** (fuite de données, rançongiciel, frais de notification des patients, frais juridiques) et **responsabilité
  professionnelle** (erreur d'un logiciel médical).
- Demander : plafonds, franchises, exclusions, ce qu'ils exigent (nous avons : 2FA obligatoire, chiffrement, sauvegardes chiffrées
  relues chaque nuit, journal scellé, procédure d'incident, test d'intrusion à venir).

### 2.8 Médecins pilotes (2 ou 3, de confiance : 1 généraliste + 1 spécialiste)
- « L'utiliseriez-vous tous les jours ? Qu'est-ce qui vous manque ? Combien paieriez-vous par mois ? »
- Leur matériel (PC, Mac, iPad, micro), leur logiciel actuel (pour l'import), leurs langues de consultation.
- Accepteraient-ils d'être pilotes 1 mois (vrais patients, après la fin de la phase 14 et l'avis de l'avocat) ?

### 2.9 Ordre des médecins (Histadrut harefuah / IMA)
- Leur avis sur l'enregistrement des consultations et sur le consentement du patient (texte fourni).

### 2.10 Opérateurs SMS israéliens (devis)
- Prix par SMS vers les portables israéliens (hébreu = 70 caractères par SMS), nom d'expéditeur « MedScribe », API, contrat, où sont
  stockés les messages. Comparer avec Twilio (0,2575 $/SMS + 15 $/mois).

---

## 3. Les achats, dans l'ordre, avec mon conseil

| N° | Quoi | Mon conseil | Prix (27/10/2026) | Engagement |
|---|---|---|---|---|
| 1 | Société + compte bancaire pro | selon le comptable (2.1) | devis comptable | — |
| 2 | **Nom de domaine** `.co.il` | au nom de la société ; un seul domaine, les médecins sur un sous-domaine (`cabinet.ton-domaine.co.il`) | **≈ 30 à 60 $/an** | 1 an |
| 3 | **Compte AWS, région Tel-Aviv** | un seul fournisseur pour tout : e-mails (SES), serveurs, base PostgreSQL, sauvegardes, carte graphique — tout en Israël. Alternative : Google Cloud Tel-Aviv | **200 $ de crédit offert** (nouveau compte, 6 mois) | aucun (à l'heure) |
| 4 | **E-mails : Amazon SES** (dans ce compte) | réception + envoi, signé et vérifié (déjà codé, 16.5e) | **< 1 $ par médecin et par mois** | aucun |
| 5 | **Anthropic, compte API d'organisation** | Opus 5.5 pour la vente ; DPA + rétention zéro demandés (2.5) ; une limite de dépense mensuelle réglée dans leur console | **≈ 62 à 121 $ par médecin actif / mois** | aucun |
| 6 | **SMS** | e-mail d'abord (déjà la règle : SMS seulement si le patient n'a pas d'e-mail) ; opérateur israélien si son devis est meilleur, sinon Twilio | **≈ 0,7 à 1 ₪ le SMS** ; ≈ 0 à 28 $/médecin/mois | aucun / paquets |
| 7 | **Serveur d'application** (pilote, 1 à 3 médecins) | AWS Tel-Aviv, 4 cœurs (`c6i.xlarge`) : la transcription tourne sur le processeur au début | **≈ 140 $/mois** | aucun |
| 8 | **Base PostgreSQL gérée** (RDS) | avec sauvegarde automatique ; + nos sauvegardes chiffrées (14.4c) dans un autre stockage | **≈ 50 à 100 $/mois** (×2 avec une base de secours) | aucun |
| 9 | **Carte graphique** | d'abord **un essai d'un jour** (15.2) ; puis `g5.xlarge` (carte A10G) **à Tel-Aviv**, dès qu'il y a plusieurs médecins en même temps. **Astuce** : l'allumer seulement aux heures d'ouverture (≈ 12 h × 22 jours ≈ 310 $/mois au lieu de 860 $). Jamais hors d'Israël pour le son des patients sans l'avis de l'avocat | essai **8 à 18 $** ; **1,18 $/h** (≈ 310 à 860 $/mois) | aucun (à l'heure) ; un an d'engagement seulement après mesure (15.9) |
| 10 | **Test d'intrusion** | une société israélienne avec références en santé (2.6) | **5 000 à 35 000 $** (≈ 18 000 à 130 000 ₪) | un contrat |
| 11 | **Avocat** | forfait (2.2), plafond d'heures écrit | devis | — |
| 12 | **Assurance** cyber + responsabilité pro | par un courtier (2.7) | devis | 1 an |
| 13 | **Encaissement des abonnements** | prestataire choisi avec le comptable (section 1, n° 4) | devis (frais par paiement) | — |
| 14 | *Plus tard* : compte **développeur Apple** (application iOS, 18.7) | seulement quand l'application iOS existe | 99 $/an | 1 an |

**Pourquoi AWS Tel-Aviv** : les données de santé restent en Israël (circulaire 2/2021, à confirmer par l'avocat) ; SES, serveurs,
PostgreSQL géré et cartes graphiques sont dans la **même région** (un seul contrat, un seul accord de traitement, une seule facture) ;
le crédit de 200 $ couvre les essais. Google Cloud Tel-Aviv est une bonne alternative si l'avocat ou une clinique le préfère.

**Pourquoi pas de carte graphique tout de suite** : pour 1 à 3 médecins, la transcription sur processeur suit à peu près le temps réel
(mesuré : 0,87 sur le portable) ; la carte devient utile quand plusieurs consultations ont lieu en même temps, et pour la meilleure
qualité (modèles plus grands, phase 15). On la loue d'abord un jour pour mesurer le vrai gain.

---

## 4. Ce que je fais ensuite, techniquement (au fur et à mesure de tes achats)

| Après… | Je fais | Étape |
|---|---|---|
| le domaine + AWS | brancher les vrais e-mails : MX, SPF, DKIM, DMARC, réception SES → S3, signature SNS vérifiée ; essai réel | 16.5h |
| l'opérateur SMS | brancher l'envoi réel (aujourd'hui simulé), essai avec ton téléphone | phase 11 |
| les serveurs | mettre MedScribe en ligne : conteneurs (API, worker, Redis), PostgreSQL géré, certificat HTTPS, sauvegardes chiffrées vers un autre stockage, alertes (`ALERT_WEBHOOK_URL`), réglages de production ; essai de restauration d'une sauvegarde | 2.3, 5.4, 14.4c |
| la carte graphique | toute la phase 15 : essai d'un jour, Whisper sur la carte, meilleurs modèles, remesure de chaque réglage fait pour le portable, évals finales sur le modèle de vente, charge (combien de médecins par serveur) | 15.1 à 15.10 |
| la société de test d'intrusion | copie de production pour elle, comptes de test, puis correction de chaque faille et re-test | 14.8 |
| l'avis de l'avocat | mettre à jour les textes juridiques, le consentement, les durées de conservation, l'espace patient | 14.7, 17.9 |
| le prestataire de paiement | abonnements, factures, relances, compte suspendu si impayé | nouvelle étape |
| le prix de vente | PDF de vente en hébreu et en anglais avec les vraies vitesses mesurées | 17.1b, 12.15e |

---

## 5. Le budget

### Une seule fois (avant le premier patient)
| Poste | Montant |
|---|---|
| Domaine | ≈ 40 $ |
| Essai d'une carte graphique (1 jour) | 8 à 18 $ |
| Test d'intrusion | **5 000 à 35 000 $** (le plus gros poste) |
| Avocat, comptable (création de la société), assurance (1re année) | devis (aucun prix public fiable trouvé) |
| **Total connu** | **≈ 5 050 à 35 060 $** + devis |

### Chaque mois (estimation, hypothèses dans `couts_fr.md` §4 et §6)
| | 1 médecin (pilote) | 10 médecins | 50 médecins |
|---|---|---|---|
| IA (Opus 5.5) | 62 à 121 $ | 620 à 1 210 $ | 3 100 à 6 050 $ |
| Serveurs + base (+ carte graphique dès 10 médecins) | 150 à 250 $ | ≈ 1 050 $ (≈ 500 $ si la carte est éteinte la nuit) | ≈ 2 000 à 2 500 $ |
| E-mails / SMS | 1 à 29 $ | 10 à 290 $ | 50 à 1 450 $ |
| **Total** | **≈ 215 à 400 $** | **≈ 1 700 à 2 550 $** | **≈ 5 150 à 10 000 $** |
| **Par médecin** | ≈ 800 à 1 500 ₪ | ≈ 630 à 940 ₪ | ≈ 380 à 740 ₪ |

+ comptable, assurance, encaissement (devis). **Lecture honnête** : le prix de vente doit couvrir surtout l'IA ; c'est la décision n° 1.

---

## 6. Déjà prêt, sans rien payer
- Tout le produit tourne en **simulation** (e-mails, SMS, paiement inexistant) : on peut tout montrer aux pilotes et à l'avocat.
- Dossiers écrits : sécurité (`docs/securite/`, en français et en hébreu), textes juridiques en brouillon (`docs/clients/`),
  périmètre du test d'intrusion, étude de la messagerie, coûts.
- Code prêt pour la production : SES signé à la main (aucune bibliothèque AWS), sauvegardes chiffrées, journal scellé, alertes,
  2FA obligatoire, rotation des clés. **Ta clé de chiffrement** (`ENCRYPTION_KEY`) : fais-en la copie de secours (ROADMAP, liste ✋).

## 7. Ce que je n'ai pas pu chiffrer (donc pas inventé)
Avocat, assurance, comptable, test d'intrusion par une société israélienne, opérateurs SMS israéliens, prestataire de paiement,
PostgreSQL géré à Tel-Aviv, coût réel du compte-rendu sur Opus (estimé ≈ 0,10 à 0,25 $). Tous remplacés par de vrais chiffres dès
les devis reçus ou les mesures faites (15.8, 15.9).
