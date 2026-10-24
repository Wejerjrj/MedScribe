# MedScribe — clés du serveur : copie de secours et changement de clé (étape 14.3f)

*Version du 24/10/2026. Procédure interne de MedScribe (qui fait tourner le serveur), à reprendre dans la procédure
de sécurité (documents réglementaires, 14.2, `documents_reglementaires_fr.md`) et à faire relire par l'avocat avec
le reste. Les passages entre « [ ] » sont à remplir. Ce n'est pas un avis juridique.*

## 1. Les clés et ce qu'elles protègent

| Réglage (`.env`) | Ce qu'il protège | S'il est perdu | S'il fuit |
|---|---|---|---|
| `ENCRYPTION_KEY` | toutes les données de santé chiffrées dans la base (dossier, consultations, fichiers, audio, double authentification…) | **données illisibles pour toujours** : aucun moyen de les retrouver | qui a aussi une copie de la base lit tout → changer la clé (section 4) |
| `ENCRYPTION_OLD_KEYS` | anciennes clés, pour relire seulement, le temps d'un changement de clé | pareil, pour ce qu'elles ont chiffré | pareil |
| `SECRET_KEY` | signature des sessions (connexion des médecins) | aucune donnée perdue : tout le monde se reconnecte | on peut se faire passer pour un médecin → la changer tout de suite (section 5) |

Elles sont lues dans le fichier `.env` du serveur (plus tard : le coffre de clés de l'hébergeur, 14.5). Jamais dans
le code, dans git, dans un e-mail ou une messagerie, ni dans les journaux.

## 2. Copie de secours de la clé de chiffrement

1. Créer la clé sur un poste de confiance :
   `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
2. En garder **deux copies hors du serveur**, dans deux lieux différents : le gestionnaire de mots de passe du
   responsable de la sécurité, et une copie papier sous enveloppe scellée dans un coffre [lieu à remplir].
3. **Jamais à côté des sauvegardes de la base** : une sauvegarde volée avec sa clé, ce sont toutes les données lisibles.
4. Deux personnes au plus y ont accès : [responsable de la sécurité] et [suppléant] ; chaque accès est noté (date,
   personne, raison).
5. Chaque copie porte la date de la clé et son rôle (« clé actuelle depuis le … ») ; une ancienne clé garde sa
   copie tant qu'une sauvegarde faite avec elle existe (section 4).
6. Une fois par an, et à chaque changement de clé, vérifier la copie : restaurer une sauvegarde sur une machine
   d'essai avec la clé recopiée depuis la copie de secours (essai de restauration, 14.4).

## 3. Quand changer la clé de chiffrement

- Soupçon de fuite (serveur, fichier `.env` ou copie de secours exposés) : tout de suite.
- Départ d'une personne qui connaissait la clé.
- Sinon, une fois par an [durée à confirmer avec l'avocat].

## 4. Changer la clé de chiffrement sans rien perdre

1. Créer la nouvelle clé et faire ses deux copies de secours (section 2) **avant** de toucher au serveur.
2. Dans `.env` : `ENCRYPTION_KEY` = la nouvelle clé, `ENCRYPTION_OLD_KEYS` = l'ancienne (plusieurs : séparées par
   des virgules).
3. Redémarrer **l'API et le worker** (les deux lisent la base) : tout ce qui s'écrit est chiffré avec la nouvelle
   clé, l'ancienne relit le reste.
4. Lancer `python -m app.rotation_cles` (avec Docker : `docker compose exec api python -m app.rotation_cles`) :
   toutes les données sont rechiffrées, par lots, pendant que les médecins travaillent ; il peut être relancé sans
   risque (une valeur modifiée entre-temps n'est jamais écrasée).
5. Lancer `python -m app.rotation_cles --verifier` : il doit répondre que l'ancienne clé « peut être retirée »
   (code de sortie 0). Sinon, suivre ce qu'il écrit ; s'il signale des valeurs **illisibles**, ne retirer aucune clé.
6. Attendre que les analyses audio en cours soient finies (quelques minutes : un audio qui attend le worker est
   chiffré avec la clé du moment, 14.3f2), puis retirer l'ancienne clé de `ENCRYPTION_OLD_KEYS`, redémarrer l'API et
   le worker, relancer `--verifier`.
7. Garder l'ancienne clé dans la copie de secours tant qu'il existe des sauvegardes faites avant le changement
   (durée de conservation des sauvegardes : 14.4) ; ensuite, détruire ses copies et le noter.

- En cas de fuite : les sauvegardes faites avant le changement restent lisibles avec la clé qui a fui ; les protéger
  (sauvegardes chiffrées, 14.4) ou les détruire si la loi le permet.

## 5. Changer la clé des sessions (`SECRET_KEY`)

- Nouvelle valeur (`python -c "import secrets; print(secrets.token_urlsafe(48))"`) dans `.env`, puis redémarrer
  l'API : toutes les sessions se ferment, chaque médecin se reconnecte. Aucune donnée perdue, pas d'ancienne clé à
  garder.
- À faire tout de suite en cas de soupçon de fuite, et au départ d'une personne qui la connaissait.

## 6. Ce que le serveur n'écrit jamais en clair hors de la base (vérifié par des tests)

- **Journaux** (API, worker, outils) : méthode, chemin et statut des requêtes, jamais leurs paramètres
  (`/api/patients?q=…` est écrit `/api/patients`) ni leur contenu ; pour une erreur, son type et l'endroit du code,
  jamais son message (il peut contenir une donnée) ; une erreur de la base n'écrit pas ses paramètres. Tests :
  `tests/test_cles_chiffrement.py`.
- **Redis** (non chiffré) : seulement des numéros (consultation, médecin), le chemin d'un fichier audio temporaire au
  nom tiré au hasard, et des compteurs « route + adresse IP » pour les limites de débit ; aucun résultat de tâche
  n'y est gardé.
- **Audio** d'une consultation envoyée en un seul fichier : il attend le worker **chiffré** sur le disque du
  serveur (une clé tirée au hasard pour chaque fichier, elle-même chiffrée par `ENCRYPTION_KEY` ; AES-GCM par
  morceaux : un fichier modifié ou coupé est refusé), n'est déchiffré qu'en mémoire, pour Whisper, puis il est
  effacé. Une dictée à Jarvis n'est jamais écrite sur le disque (14.3f2). Tests : `tests/test_audio_chiffre.py`.
