# Brancher les vrais e-mails : Amazon SES à Tel-Aviv (étape 16.5h)

Pour le propriétaire. **Le code est prêt et testé** (`app/ses_reception.py`, 58 tests avec un faux AWS et un vrai RSA ;
la signature S3 est vérifiée sur l'exemple officiel d'AWS). Ce qui reste est ✋ : acheter, cliquer chez AWS, essayer
avec un vrai e-mail. Tant que ce n'est pas fait, `COURRIEL_BACKEND=simulation` et rien n'arrive de l'extérieur.
Étude des choix et des dangers : `etude_messagerie.md`. Coût attendu : **moins de 1 $ par médecin et par mois**.

**À vérifier au moment de cliquer** : les noms exacts des écrans d'AWS changent, et la réception d'e-mails à Tel-Aviv
doit encore figurer dans la liste officielle des régions (elle y était le 25/10, `etude_messagerie.md`). Suivre la
documentation d'AWS « Receiving email with Amazon SES » ; ce qui compte pour MedScribe, ce sont les 8 lignes du `.env`
(étape 10) et le principe ci-dessous.

## Ce qui se passe, en une phrase
Un patient écrit à `dr.cohen@cabinet.votre-domaine.co.il` → SES contrôle (expéditeur, pourriel, virus) et range l'e-mail
dans un seau S3 → AWS prévient MedScribe par une notification **signée** → MedScribe vérifie la signature, relit l'e-mail
dans S3, le chiffre dans sa base, puis l'**efface** de S3. Un e-mail de MedScribe ne sort jamais de Tel-Aviv.

## Les étapes (dans l'ordre, tout dans la région **il-central-1**)
1. **Domaine** : acheter un domaine (ex. `medscribe.co.il`) ; réserver un sous-domaine aux médecins
   (`cabinet.medscribe.co.il`) : si les boîtes ont un problème, les e-mails du site ne sont pas touchés.
2. **Compte AWS** (Tel-Aviv). Activer la région *Israël (Tel Aviv)* dans « Account → AWS Regions ».
3. **SES → Verified identities** : ajouter le sous-domaine, copier les 3 lignes **DKIM** chez le fournisseur du domaine,
   ajouter une ligne **SPF** (`v=spf1 include:amazonses.com ~all`) et une ligne **DMARC**
   (`_dmarc` : `v=DMARC1; p=quarantine; rua=mailto:securite@votre-domaine.co.il`).
4. **Ligne MX** du sous-domaine : `10 inbound-smtp.il-central-1.amazonaws.com`.
5. **Seau S3** `medscribe-courriels-recus` (nom **sans point**) : chiffrement activé, accès public totalement bloqué,
   **règle d'expiration à 1 jour** (filet de sécurité : MedScribe efface déjà chaque e-mail dès qu'il l'a). Politique du
   seau : autoriser le service `ses.amazonaws.com` à écrire (`s3:PutObject`) seulement pour **votre** compte (condition
   `aws:SourceAccount`).
6. **Rubrique SNS** `medscribe-courriels` (type *Standard*). Noter son ARN
   (`arn:aws:sns:il-central-1:<compte>:medscribe-courriels`). Option conseillée : *Signature version 2* (SHA-256) ;
   MedScribe accepte aussi la 1.
7. **SES → Email receiving → Rule set** : une règle pour le sous-domaine avec **une seule action, *S3*** : le seau
   ci-dessus, et dans le champ « SNS topic » **de cette même action** la rubrique `medscribe-courriels` (MedScribe lit
   alors l'e-mail dans S3 ; l'action « SNS » seule est refusée par le code : elle plafonne à 150 Ko et porte l'e-mail
   dans la notification). Activer *Scan* (pourriel et virus). Activer le rule set.
8. **Utilisateur IAM** `medscribe-courriels` avec une seule politique : `ses:SendEmail` (envoi),
   `s3:GetObject` et `s3:DeleteObject` sur `medscribe-courriels-recus/*` **seulement**. Créer sa clé d'accès.
   Jamais de clé « administrateur ».
9. **Abonner MedScribe à la rubrique** : SNS → Subscriptions → protocole **HTTPS**, adresse
   `https://<votre site>/api/courriels/entrant`. MedScribe confirme tout seul (il vérifie que la demande vient bien
   de votre rubrique). Il faut donc le site en ligne en HTTPS (hébergeur, phase 14).
10. **`.env` de production** :
    ```
    COURRIEL_BACKEND=ses
    MESSAGERIE_DOMAINE=cabinet.medscribe.co.il
    SES_REGION=il-central-1
    SES_ACCESS_KEY_ID=...
    SES_SECRET_ACCESS_KEY=...
    SES_SNS_RUBRIQUE=arn:aws:sns:il-central-1:<compte>:medscribe-courriels
    SES_SEAU=medscribe-courriels-recus
    COURRIEL_ENVOI=ses
    ```
    MedScribe refuse de démarrer si une de ces lignes manque.
11. **Sortir du « bac à sable »** : SES n'envoie d'abord qu'à des adresses vérifiées ; demander l'accès production
    (formulaire AWS, décrire : e-mails d'un cabinet médical à ses patients, sans donnée médicale dans le texte).

## Vérifier que ça marche (essai réel)
1. Dans Réglages → Messagerie, choisir une adresse (`dr.test`).
2. Depuis ton Gmail, écrire à `dr.test@cabinet.medscribe.co.il` : l'e-mail apparaît dans l'écran **Messagerie** en moins
   d'une minute ; l'expéditeur est « vérifié » (Gmail signe ses e-mails).
3. Dans la console S3, le seau est **vide** (MedScribe a effacé l'e-mail).
4. Répondre depuis MedScribe : l'e-mail arrive dans Gmail, « signed-by » = ton domaine (SPF, DKIM, DMARC corrects).
5. Écrire depuis une adresse qui n'est pas dans un dossier patient : l'e-mail va dans **Inconnus**.
6. Si rien n'arrive : SNS → Subscriptions doit afficher *Confirmed* ; SES → *Email receiving* doit montrer la règle
   active ; les journaux de MedScribe disent « Notification SNS refusée (signature / rubrique / ...) » avec la raison
   (jamais le contenu).

## Ce que MedScribe vérifie tout seul (et pourquoi)
| Danger | Réponse du code |
|---|---|
| Quelqu'un forge une notification | signature RSA vérifiée avec le certificat d'AWS, téléchargé **uniquement** de `sns.il-central-1.amazonaws.com` en HTTPS |
| Une rubrique d'un autre client d'AWS (signée aussi par AWS) | la notification doit venir de **notre** rubrique (`SES_SNS_RUBRIQUE`) |
| Notification rejouée | refusée au-delà de 2 jours ; un message déjà gardé est un doublon ; l'e-mail est effacé de S3 |
| Notification qui nomme un autre seau ou un chemin piégé (`..`) | refusée avant toute lecture |
| E-mail énorme | lecture coupée à `COURRIEL_MAX_MB` (25 Mo), refusé et effacé |
| S3 en panne | réponse 502 : AWS réessaie, l'e-mail reste dans le seau |
| Effacement raté | noté ; la prochaine notification du même e-mail est un doublon puis efface ; sinon la règle d'expiration (1 jour) |
| Faux expéditeur, virus, pourriel, HTML, pièces jointes | `courriels.recevoir` (identique pour tout fournisseur) |

## Si on change de fournisseur
Écrire une petite classe qui remplit `CourrielEntrant` (comme `ses_reception.courriel_depuis_mime`) et qui vérifie la
signature de son fournisseur ; `courriels.recevoir` et tout le reste ne changent pas (mode `webhook` : un secret HMAC).
