# MedScribe — ce que ça coûte (étape 17.1, 27/10/2026)

*Pour le propriétaire, avant tout engagement. Rien ici n'est un devis : ce sont des prix publics lus ce jour (sources en bas), des
mesures faites sur MedScribe, et des **estimations** dont les hypothèses sont écrites. Taux utilisé : **1 $ ≈ 3,7 ₪** (le tarif de vente
de 349 ₪ ≈ 94 $). Ce que je n'ai PAS pu trouver est dit clairement (section 9) : je ne l'invente pas.*

## 1. En une page

| Poste | Prix | Engagement ? |
|---|---|---|
| Nom de domaine `.co.il` | ~**30 à 60 $ par an** (selon le vendeur) | 1 an, résiliable |
| Recevoir + envoyer des e-mails (Amazon SES) | **moins de 1 $ par médecin et par mois** | aucun (paiement à l'usage) |
| SMS vers Israël | **0,18 à 0,26 $ le SMS** (≈ 0,7 à 1 ₪) | aucun (paquets ou usage) |
| Serveur d'application en Israël (AWS Tel-Aviv) | **~35 à 140 $ par mois** | aucun (à l'heure), moins cher avec un engagement d'un an |
| Base de données PostgreSQL en Israël | **~50 $ par mois et plus** (non vérifié, voir 9) | aucun |
| Carte graphique en Israël (AWS Tel-Aviv, `g5.xlarge`) | **1,18 $ l'heure ≈ 860 $ par mois** si allumée tout le temps | aucun |
| L'IA (Claude Opus 5.5) | **~60 à 120 $ par médecin et par mois** (estimation, section 4) | aucun (paiement à l'usage) |
| Test d'intrusion | **5 000 à 35 000 $** une fois (+ re-test) | un contrat, une fois |
| Avocat vie privée + santé, assurance cyber | **pas de prix public trouvé : il faut des devis** | — |

**Ce qu'il faut retenir (important)** : l'IA au niveau Opus 5.5 que tu as choisi pour la vente coûte à elle seule **du même ordre que le
prix de 349 ₪ (≈ 94 $) par médecin**. Avec le serveur et la carte graphique, **à 349 ₪ on perd de l'argent** sur un médecin actif
(section 6). Rien n'est perdu : c'est une décision à prendre avec les chiffres sous les yeux, avant de vendre.

## 2. Un domaine
- `.co.il` : le registre ISOC-IL ne publie pas de prix en shekels trouvable ; les vendeurs l'affichent entre **31,56 €** (anycast),
  **46,95 €** (DonDominio), **49 à 50 $** (Instra) et **59,49 $** (autre vendeur) par an, **renouvellement compris au même prix**.
- Règle à connaître : le titulaire d'un `.co.il` doit être une **personne morale** (société) ou une personne avec nom complet ; ISOC
  vérifie au hasard et **supprime le domaine** si on ne répond pas en 21 jours.
- Pour les adresses des médecins, je recommande un **sous-domaine** (ex. `cabinet.ton-domaine.co.il`) : un seul domaine à payer.

## 3. E-mails et SMS
### E-mails (réception + envoi)
- **Amazon SES (recommandé, Tel-Aviv)**, prix officiels : envoi **0,10 $ pour 1 000 e-mails** ; réception **0,10 $ pour 1 000** + **0,09 $
  pour 1 000 « morceaux » de 256 Ko** ; pièces jointes envoyées 0,12 $ par Go. **Nouveau depuis le 21/07/2026** : un nouveau compte
  démarre sur la formule « Essentials » à **0,16 $ pour 1 000** sans abonnement (les formules Pro 105 $/mois et Enterprise 500 $/mois
  ne servent à rien pour nous). **Crédit offert** : jusqu'à **200 $** pour un nouveau compte AWS (6 mois). Un cabinet : quelques
  centaines d'e-mails par mois → **quelques centimes**.
- **Brevo** : offre gratuite (**300 e-mails par jour**, le logo Brevo) ; payant à partir d'environ **9 $ par mois** (5 000 e-mails).
  Prix variables selon les sources (7 € à 9 $) : à vérifier au moment d'acheter.
### SMS vers Israël (le poste caché)
- **Twilio** (prix officiel) : **0,2575 $ par SMS** (≈ 0,95 ₪), par morceau de 160 caractères (70 en hébreu !) ; un numéro d'envoi : **15 $ par mois**
  (le nom « MedScribe » comme expéditeur est gratuit).
- **SMSBox** (vendeur français, TVA 0 % hors de France) : **0,249 € à 0,175 €** par SMS selon le paquet (100 à 30 000), crédit valable 12 mois,
  aucun abonnement.
- **Brevo SMS** : crédits à part ; le prix pour Israël n'est pas public (il faut le sélecteur de pays sur leur page d'achat).
- **Opérateurs israéliens** (Inforu, SMS4Free, Vonage Israël…) : je n'ai trouvé **aucun prix public** ; ils sont probablement moins chers
  (ils sont locaux) → **à demander par devis** avant de choisir.
- **Ordre de grandeur** : 5 rappels par jour × 22 jours = 110 SMS/mois ≈ **20 à 28 $ par médecin et par mois** aux tarifs ci-dessus.
  D'où ma règle (déjà faite en 16.5e2) : **rappel par e-mail quand le patient l'accepte, SMS seulement sinon**.

## 4. L'IA (Anthropic) — le plus gros poste
Prix officiels par million de tokens : **Opus 5.5 : 4 $ en entrée / 20 $ en sortie** ; Sonnet 5.5 : 2 $ / 10 $ ; Haiku 5.5 : 0,10 $ / 0,50 $
(la moitié de ces prix en traitement par lots).
**Mesures faites sur MedScribe** (Opus 5.5, scénarios synthétiques) : notes en direct **0,40 $ par heure** de consultation (scénarios courts) à
**0,88 $ par heure** (heure entière en hébreu) ; un message de Jarvis : **0,04 $** (cache de prompt compris).
**Estimation** (non mesurée sur ce point) : rédaction du compte-rendu ≈ **0,10 à 0,25 $** par consultation.

Hypothèses pour 1 médecin actif : **10 consultations par jour × 22 jours = 220 par mois**, **15 minutes** en moyenne, **20 messages à Jarvis par jour**.

| | Notes en direct | Compte-rendu | Jarvis | **Total / mois** |
|---|---|---|---|---|
| Opus 5.5 (choix actuel) | 22 à 48 $ | 22 à 55 $ | 18 $ | **≈ 62 à 121 $** (≈ 230 à 450 ₪) |
| Sonnet 5.5 (moitié prix) | 11 à 24 $ | 11 à 28 $ | 9 $ | ≈ 31 à 61 $ (≈ 115 à 225 ₪) |
| Haiku 5.5 | quelques $ | quelques $ | ~2 $ | < 10 $ — mais **qualité mesurée plus faible** (défauts relevés en 13.1f2 / 13.1f3) |

Un médecin plus chargé (20 consultations/jour) **double** ces chiffres. Ils seront remesurés en 15.8 sur des consultations réalistes.

## 5. Hébergement en Israël (loi : circulaire 2/2021 du ministère de la Santé, avis de l'avocat)
**AWS Tel-Aviv (`il-central-1`)** — prix à l'heure (sources tierces, à confirmer dans le calculateur AWS) :
- `t3.medium` (2 cœurs, 4 Go) **0,0479 $/h ≈ 35 $/mois** ; `m6i.large` (2 cœurs, 8 Go) **0,1124 $/h ≈ 82 $/mois** ; `c6i.xlarge` (4 cœurs) **0,1915 $/h ≈ 140 $/mois**.
- **Cartes graphiques disponibles à Tel-Aviv** : famille `g5` (carte A10G) de **1,18 $/h** (`g5.xlarge`, ≈ **860 $/mois** allumée en permanence) à 19 $/h ; un seul modèle `p4de` à 35,6 $/h.
- PostgreSQL géré (RDS) : **prix pour Tel-Aviv non trouvé** ; le même modèle `db.t4g.medium` est à **0,065 $/h ≈ 47 $/mois** dans une autre région (région non précisée) → compter **50 à 100 $/mois** avec stockage, et le double pour une base de secours automatique.
- Azure Israël Centre existe (non chiffré ici : les pages de prix ne donnent pas la région).
- **Hors Israël (pour comparer, pas pour l'audio des patients sans avis de l'avocat)** : RTX 4090 **0,34 $/h** (RunPod, communauté) à **0,74 $/h** ; L4 **0,44 à 0,49 $/h** ; A100 ~2 $/h (Lambda) → 250 à 540 $/mois pour une carte allumée toute la journée.
- **Essai d'un jour (étape 15.2)** : 8 à 18 $ pour une 4090 ou une L4 louée 24 h (ça ne touche aucune donnée de patient : voix de synthèse).

## 6. Le coût d'un médecin, mois par mois (estimation)
Hypothèses : celles de la section 4 ; serveur d'application + base ≈ 150 à 250 $/mois pour 1 à 3 médecins (Whisper sur processeur) ; **dès 10
médecins, une carte graphique `g5.xlarge` partagée** (860 $/mois, le nombre de consultations simultanées par carte sera mesuré en 15.9) ;
e-mails ≈ 1 $ ; SMS : 0 (e-mail) à 28 $.

| | 1 médecin (pilote) | 10 médecins | 50 médecins |
|---|---|---|---|
| IA (Opus, 62 à 121 $ chacun) | 62 à 121 $ | 620 à 1 210 $ | 3 100 à 6 050 $ |
| Serveurs + base + carte graphique | 150 à 250 $ | ~1 050 $ | ~2 000 à 2 500 $ |
| E-mails / SMS | 1 à 29 $ | 10 à 290 $ | 50 à 1 450 $ |
| **Total par mois** | **≈ 215 à 400 $** | **≈ 1 700 à 2 550 $** | **≈ 5 150 à 10 000 $** |
| **Par médecin** | **≈ 800 à 1 500 ₪** | **≈ 630 à 940 ₪** | **≈ 380 à 740 ₪** |
| Revenu à 349 ₪ par médecin | 349 ₪ | 3 490 ₪ | 17 450 ₪ |

**Lecture honnête** : au tarif actuel de 349 ₪, **chaque médecin coûte plus qu'il ne rapporte**, même à 50 médecins (sauf s'il est peu actif).
Trois leviers (je ne choisis pas à ta place) : (a) **augmenter le prix** (ta décision du 18/10 : « le meilleur modèle quel que soit le
coût, il augmentera le prix » ; il faudrait environ **500 à 900 ₪**) ; (b) **Sonnet 5.5** pour les notes en direct (moitié prix, qualité à
remesurer) ; (c) un **forfait** (nombre de consultations par mois) et **SMS en option payante**. Je peux chiffrer chaque levier avec toi.

## 7. Une seule fois
- **Test d'intrusion (14.8)** : prix publics de sociétés étrangères : à partir de **4 800 à 5 000 $** (une petite application, un seul type de
  compte), **5 000 à 15 000 $** (un produit simple), **15 000 à 35 000 $** (SaaS avec plusieurs types de comptes et une API, ce qui est
  MedScribe) ; le **re-test** après corrections est souvent facturé à part. Soit **≈ 18 000 à 130 000 ₪**. **Prix de sociétés israéliennes :
  aucun public trouvé** → demander 3 devis avec un périmètre écrit (mon dossier `docs/securite/test_intrusion_fr.md` sert de base).
- **Avocat israélien (vie privée + santé)** : **pas de tarif public trouvé** (seulement une indication de 2009 pour de grands cabinets, sans valeur
  aujourd'hui). Pour limiter la dépense : demander un **devis forfaitaire** pour un travail précis (relire mes documents `docs/securite/`
  et `docs/clients/` et répondre à mes questions fermées), plutôt qu'un tarif à l'heure sans plafond (le plafond d'heures se négocie par écrit).
- **Assurance cyber + responsabilité professionnelle** : **pas de prix public trouvé** ; il faut un courtier. Seule information : les primes
  cyber ont monté de 28 % en un trimestre pour des entreprises (source ancienne, Bizportal).

## 8. Comment ne pas s'engager trop vite
1. **Rien d'obligatoire pour continuer à développer** : tout tourne en simulation, sans compte payant.
2. Le **premier achat utile** (et le moins risqué) : un compte **AWS** (200 $ de crédit offert, e-mails ≈ gratuits) pour essayer les vrais e-mails ; le
   domaine (≈ 40 $/an) n'est nécessaire que pour recevoir de vrais e-mails.
3. **Aucun engagement d'un an** avant d'avoir mesuré (15.2 et 15.9) : à l'heure, on arrête quand on veut.
4. **Devis gratuits** à demander : avocat (forfait), 2 à 3 sociétés de test d'intrusion, 1 courtier d'assurance, 1 opérateur SMS israélien.
5. L'**ordre du coût** : d'abord décider du prix de vente et du modèle d'IA (section 6), ensuite seulement les gros achats.

## 9. Ce que je n'ai pas trouvé (donc pas inventé)
Prix d'un avocat israélien en vie privée ; prix d'une assurance cyber en Israël ; prix d'un test d'intrusion par une société israélienne ; prix des
opérateurs de SMS israéliens ; prix officiel du `.co.il` en shekels ; prix de PostgreSQL géré à Tel-Aviv ; prix de Brevo SMS pour Israël ;
le coût réel du compte-rendu d'une consultation sur Opus (estimé, pas mesuré). Tous seront remplacés par des vrais chiffres dès que tu auras les devis
ou que j'aurai mesuré (15.8 et 15.9).

## Sources (lues le 27/10/2026)
Amazon SES : https://aws.amazon.com/ses/pricing/ · Twilio Israël : https://www.twilio.com/en-us/sms/pricing/il · SMSBox Israël :
https://www.smsbox.net/en/pricing-sending-sms-il · Brevo (guides tiers) : https://ecommerce-platforms.com/email-marketing-services-reviews/sendinblue-pricing ·
Anthropic : https://claude.com/pricing · AWS Tel-Aviv (tiers) : https://aws-pricing.com/il-central-1.html · GPU 2026 :
https://www.hostinger.com/tutorials/?p=158956 · `.co.il` : https://anycast.io/domains/co.il, https://dondominio.com/en/products/domains/il,
https://instra.com/en/domain-names/israel/domain-transfer/co-il, https://www.safenames.net/domain-names/domain-name-regulations/IL · Test d'intrusion :
https://getautonoma.com/blog/penetration-testing-cost, https://www.blazeinfosec.com/post/how-much-does-penetration-testing-cost/, https://www.synack.com/?p=27316 ·
Circulaire 2/2021 : https://gkh-law.com/israeli-healthcare-legal-update-february-2021-2 · Assurance : https://www.bizportal.co.il/globalmarkets/news/article/809029
· Mesures MedScribe : `ROADMAP_archive.md` (13.1f3, étape de l'éval Opus du 20/10) et `evals/jarvis_results.json` (26/10).
