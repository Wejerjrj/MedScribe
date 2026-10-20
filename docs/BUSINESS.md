# MedScribe — volet business

> **Ancien document (écrit pour le marché français, avant la décision du 18/10/2026 : produit vendu en Israël
> seulement).** HDS, RGPD, AIPD et prix en euros ne s'appliquent plus tels quels ; la sécurité et le cadre légal
> israéliens sont la phase 14 de la ROADMAP, le prix (349 ₪ / mois) et la présentation l'étape 12.15e.

## Constat honnête
Le marché des « scribes médicaux IA » est occupé par des acteurs bien financés (par exemple Nabla, Heidi, Tandem, Abridge — à vérifier avant tout pitch). Un énième scribe pour généralistes aura du mal à se faire une place. Il faut une **niche** et une **promesse** précises.

## Positionnement recommandé
**Choisir UNE spécialité mal servie**, par exemple : kinésithérapeutes, psychologues/psychiatres, dentistes, vétérinaires, orthophonistes. Critères : beaucoup de compte-rendus écrits, peu d'outils dédiés, réglementation moins lourde que la prescription médicamenteuse.

Promesses différenciantes possibles (à tester, pas à supposer) :
1. **Confidentialité forte** : hébergement HDS en France, transcription auto-hébergée.
2. **Modèles de compte-rendu propres au métier** (bilans kiné, notes de séance, etc.).
3. **Contrôle qualité visible** : citations sources et alertes (déjà dans le produit).

Pour une niche non médicamenteuse, retirer le bloc « ordonnance » réduit fortement le risque réglementaire.

## Modèle économique (hypothèses à valider)
| Offre | Prix indicatif | Contenu |
|---|---|---|
| Essai | 0 € / 14 jours | 20 consultations |
| Praticien | 29–49 € / mois | Consultations illimitées, PDF, export |
| Cabinet | 25–39 € / praticien / mois | Multi-praticiens, journal d'audit partagé, support |

Coûts à chiffrer : appels IA par consultation, hébergement HDS (nettement plus cher qu'un hébergeur standard), assurance RC pro, support.

## Checklist avant le premier vrai patient
- [ ] Hébergeur **HDS** et contrat de sous-traitance (RGPD art. 28)
- [ ] Fournisseur d'IA avec **rétention nulle**, région UE, accord de traitement signé
- [ ] **AIPD** (analyse d'impact) et registre des traitements
- [ ] Information et **consentement du patient** (affichage en salle, mention dans le logiciel)
- [ ] Avis réglementaire : le produit est-il un dispositif médical ? (diagnostic présumé, ordonnance)
- [ ] Double authentification, sauvegardes chiffrées testées, plan de réponse aux incidents
- [ ] CGU / conditions de responsabilité : « brouillon à valider par le praticien »
- [ ] Assurance responsabilité civile professionnelle

## Plan de validation — 90 jours
| Semaines | Objectif | Mesure de succès |
|---|---|---|
| 1–2 | Choisir la niche, 10 entretiens de praticiens | 3 qui décrivent le problème sans être guidés |
| 3–4 | Page d'atterrissage + liste d'attente + démo (mode démo, données fictives) | 50 inscrits ou 5 demandes de rendez-vous |
| 5–8 | 3 à 5 praticiens pilotes (avec accord écrit, hébergement conforme) | ≥ 60 % utilisent l'outil chaque semaine |
| 9–12 | Mesurer : temps gagné par compte-rendu, taux de correction, alertes d'ancrage | Un chiffre de gain de temps défendable |
| 12 | Décision | Payer / pivoter / garder comme projet vitrine |

## Si tu l'utilises comme projet vitrine
Garde le dépôt public avec **données 100 % synthétiques** et le mode démo. Mets en avant : l'évaluation de l'IA (tableau de résultats dans le README), la vérification d'ancrage, les tests d'isolation et de chiffrement, et la section « Conformité et limites » — savoir ce qu'on n'a pas fait est ce qui distingue un profil senior.
