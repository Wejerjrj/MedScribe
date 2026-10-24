# Test d'intrusion par une société extérieure — dossier de préparation (étape 14.8)

Préparé le 25/10/2026. **Ce que je ne peux pas faire à ta place** : choisir la société, signer le contrat, lui donner
l'accès. Ce qui est prêt : tout ce qu'elle demandera.

## 1. Choisir la société (✋ propriétaire)

- Société israélienne de test d'intrusion (« pentest ») qui a déjà travaillé pour la santé ou la finance ; demander 2 références.
- Mission : **application web + API** (boîte grise : elle reçoit des comptes de test et ce document), sur une copie de la
  production (**jamais** sur de vrais patients).
- Livrable demandé : rapport avec gravité de chaque faille (CVSS), étapes pour la reproduire, correctif conseillé, puis
  **un re-test gratuit ou prévu au contrat** après correction, et une lettre d'attestation utilisable auprès des cliniques.
- Contrat : confidentialité, plage de dates, adresses IP d'où elle attaque, personne à joindre en cas de panne, interdiction
  de tout déni de service, destruction de ses copies à la fin. Prix à comparer sur 3 devis.
- Faire relire le contrat par l'avocat. Prévenir l'hébergeur si son contrat l'exige (14.5).

## 2. Ce qu'on lui donne

| Élément | Contenu |
|---|---|
| Cible | une copie de production à une adresse de test, avec ses propres clés (`SECRET_KEY`, `ENCRYPTION_KEY` jetables) |
| Comptes | 2 médecins de test (pour essayer de lire les données de l'autre), avec double authentification obligatoire (14.3e2) |
| Données | faux patients seulement (`python -m tools.demo` ou comptes créés à la main) |
| Mode IA | `LLM_BACKEND=stub` (aucun appel payant) sauf si elle veut tester Jarvis : alors une clé à budget limité |
| Documentation | `docs/securite/carte_des_donnees_fr.md` (données, risques), `docs/CARTE_PROJET.md` (routes), ce dossier |
| Interdit | déni de service, ingénierie sociale sur des personnes, accès à autre chose que la copie de test |

## 3. Ce qu'elle doit viser (nos points les plus sensibles)

1. **Isolation entre médecins** : lire / modifier le patient, la consultation, le fichier ou l'archive d'un autre médecin par
   un identifiant deviné (44 routes et 22 outils de Jarvis déjà contrôlés en 14.3d : essayer de les contourner).
2. **Authentification** : mot de passe, verrouillage, double authentification (rejeu, contournement de 14.3e2), mot de passe
   oublié, jetons (session de 12 h, révocation).
3. **Jarvis** : injection de consigne (« prompt injection ») par un document reçu ou un texte de consultation pour lui faire
   lire ou modifier un autre dossier, ou sortir des données.
4. **Fichiers** : envoi de PDF / audio piégés, taille, type, chemin.
5. **Écoute en direct** : paquets forgés, fausse reprise, verrou (14.3g), audio d'une autre consultation.
6. **En-têtes et navigateur** : CSP, XSS (le front n'utilise jamais `innerHTML`), CSRF, stockage du jeton, audio gardé sur
   le poste (IndexedDB chiffré, 14.3b2).
7. **Secrets et sauvegardes** : fuite par les journaux (14.3f), clé de chiffrement, sauvegarde chiffrée (14.4c).
8. **Infrastructure** : ports ouverts, Redis, PostgreSQL, conteneurs, TLS.

## 4. Avant de commencer (je le fais, sur ton signal)

- Lancer les contrôles automatiques gratuits (`ruff`, tests, audit des dépendances) : même ceux-là, la société les refera.
- Geler une version (commit) à tester.

## 5. Après

Chaque faille = un test qui échoue, puis le correctif (méthode habituelle) ; re-test par la société ; rapport + lettre
rangés à côté de `docs/securite/` ; **le premier vrai patient n'entre qu'après ce re-test réussi et la relecture de
l'avocat (14.5, 14.7)**. Plus tard, si une clinique ou une caisse le demande : ISO 27001 / 27799.
