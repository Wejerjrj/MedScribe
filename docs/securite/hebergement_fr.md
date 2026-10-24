# Hébergement et sous-traitants — aide à la décision (étape 14.5)

Rédigé le 25/10/2026 pour le propriétaire et son avocat. **Rien ici n'est décidé** : c'est la liste de ce qu'il faut
choisir ou obtenir, avec ce qui est vérifié et ce qui ne l'est pas. Les recherches faites cette nuit sont courtes ;
chaque ligne « à vérifier » l'est auprès du fournisseur ou de l'avocat avant de signer quoi que ce soit.

## 1. Où mettre les serveurs (✋ choix du propriétaire)

MedScribe tourne en conteneurs (API, worker, PostgreSQL 16, Redis) : n'importe quel hébergeur qui sait lancer des
conteneurs convient. Les critères : serveurs **en Israël** (les données de santé de patients israéliens ne quittent pas
le pays), chiffrement des disques, sauvegardes sur un autre serveur, droit de retirer à l'application le droit de
modifier ou d'effacer la table du journal (14.4a), contrat de traitement des données.

| Option | Ce qui est établi | À vérifier |
|---|---|---|
| AWS, région Tel-Aviv (`il-central-1`) | ouverte en août 2023, 3 zones ; ECS disponible | RDS PostgreSQL 16 dans cette région, prix, clause de traitement des données (DPA) AWS |
| Google Cloud, Tel-Aviv (`me-west1`) | ouverte en novembre 2022 | Cloud SQL PostgreSQL 16, Cloud Run, prix |
| Azure, « Israel Central » | région listée par un site de prix (source secondaire) | existence réelle et services disponibles, cliniques déjà clientes |
| Hébergeur israélien local | non étudié | certifications (ISO 27001), contrat, qui a accès aux machines |

**Recommandation** : AWS ou Google Cloud à Tel-Aviv (grands contrats standard, outils de sauvegarde et d'alerte tout
prêts), sauf si l'avocat ou une clinique cliente exige un hébergeur israélien. Une base gérée (PostgreSQL géré) évite
d'avoir à tenir les correctifs et les sauvegardes soi-même, mais **c'est à essayer** : `app/sauvegarde.py` (14.4c) a
été testé sur SQLite ; la sauvegarde PostgreSQL (`pg_dump` version 16 dans l'image du worker) n'a pas été essayée.

## 2. Anthropic (l'IA qui rédige) — le point le plus important

- La documentation d'Anthropic dit que, pour l'API, Anthropic est le **sous-traitant** et que les données ne sont pas
  gardées après la réponse, sauf obligation légale ou lutte contre les abus. La **rétention zéro** (ZDR) est un accord
  séparé, soumis à l'approbation d'Anthropic, pour les clients de l'API. (Source : documentation Anthropic « API and
  data retention ».)
- Le délai de conservation par défaut est **contradictoire entre les sources** trouvées (7 jours ou 30 jours) : à
  demander par écrit à Anthropic.
- Le modèle Fable 5.1 exige 30 jours de rétention (voir 13.1d) : incompatible avec une rétention zéro. Le choix du
  modèle de vente dépend donc de ce qu'Anthropic accorde. Opus 5.5 est mesuré partout (131/132 faits, 18/18 Jarvis).
- À obtenir : l'accord de traitement des données (DPA) signé, la rétention zéro si possible, la liste des sous-traitants
  d'Anthropic, le lieu de traitement (les données quittent Israël pour les États-Unis : question pour l'avocat).
- Ce qui part chez Anthropic : le texte de la consultation, le dossier médical utile, le texte des documents reçus.
  Jamais l'audio (Whisper tourne chez nous).

## 3. Autres fournisseurs

| Service | Rôle | Données qui y passent | À décider |
|---|---|---|---|
| SMS (rappels de rendez-vous) | prévient le patient | numéro, heure, nom du cabinet | fournisseur israélien ? contrat ; le texte ne contient aucun motif médical |
| E-mail (mot de passe oublié, 2FA) | messages au médecin | adresse du médecin, lien | fournisseur ; aucun contenu médical |
| Hébergeur de sauvegardes | copies chiffrées | base chiffrée (illisible sans la clé) | autre serveur que la base |
| Surveillance / alertes | prévient en cas de panne | aucune donnée de santé (journaux sans donnée, 14.3f) | outil |

## 4. Questions pour l'avocat (en plus des 12 de la carte des données)

1. Quelles clauses doit contenir le contrat avec l'hébergeur et avec Anthropic selon les règlements de 2017 et la
   modification n° 13 (en vigueur depuis août 2025) ?
2. Le transfert de texte médical vers Anthropic (États-Unis) est-il permis, avec quel consentement du patient et quelle
   information du médecin ?
3. MedScribe est-il « détenteur » ou « sous-traitant » de la base pour chaque médecin ? (conditionne 14.7)
4. Une rétention de 30 jours chez Anthropic est-elle acceptable si la rétention zéro est refusée ?
5. Durée de conservation du journal des accès (7 ans prévus, réglable : `AUDIT_CONSERVATION_ANS`).

## 5. Fait pour que cette étape se passe bien

La technique est prête à changer d'hébergeur : tout est réglé par variables d'environnement (`DATABASE_URL`,
`REDIS_URL`, `BACKUP_DIR`, `ANTHROPIC_MODEL`…), les secrets viennent de `.env`, la clé de chiffrement et sa copie de
secours sont décrites dans `cles_fr.md`.
