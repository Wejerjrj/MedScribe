# Étude 16.5a — la messagerie du médecin (25/10/2026)

Pour le propriétaire et son avocat. Mode (a) seulement : **une adresse MedScribe par médecin**, que ses patients et
ses collègues utilisent (rendez-vous, PDF, questions). Le mode (b) (Gmail / Outlook du médecin trié par Jarvis)
attend l'avocat ; la messagerie entre médecins est gardée pour plus tard. **Rien ici n'est signé ni acheté** : les
lignes « à vérifier » le sont auprès du fournisseur avant tout contrat.

## 1. Comment un e-mail arrive (en clair)
1. Le propriétaire achète un domaine (ex. `medscribe.co.il`) et réserve un **sous-domaine** aux boîtes des médecins
   (ex. `cabinet.medscribe.co.il`) : un problème sur les boîtes ne touche pas les e-mails du site ni les mots de passe
   oubliés.
2. Dans les réglages du domaine, une ligne **MX** dit au monde « les e-mails de ce sous-domaine vont chez tel
   fournisseur ». Trois autres lignes (SPF, DKIM, DMARC) prouvent que les e-mails envoyés par MedScribe sont vrais.
3. Le fournisseur reçoit l'e-mail, le contrôle (faux expéditeur, pourriel, virus) et **prévient MedScribe** par un
   appel signé. MedScribe va chercher l'e-mail, le chiffre dans sa base, puis le fait effacer chez le fournisseur.
4. Le médecin choisit son adresse dans Réglages (`dr.cohen@cabinet.medscribe.co.il`) : MedScribe sait à qui va
   chaque e-mail.

Tant que 1 et 2 ne sont pas faits (✋), tout tourne **en simulation** (`COURRIEL_BACKEND=simulation`, comme les SMS) :
des e-mails de test sont « reçus » par les tests et la démo, rien ne vient de l'extérieur, rien ne part.

## 2. Trois fournisseurs comparés (✋ choix du propriétaire, avec l'hébergeur de 14.5)

| | **Amazon SES, Tel-Aviv** (`il-central-1`) | **Brevo** | **Postmark** |
|---|---|---|---|
| Où restent les e-mails | **en Israël** (réception listée pour `il-central-1`, liste officielle AWS) | Europe (Brevo est français) : à vérifier | États-Unis selon des sites concurrents : à vérifier |
| Contrôles faits pour nous | SPF, DKIM, DMARC, **pourriel et virus**, chacun PASS / FAIL / GRAY | pourriel (note) ; SPF / DKIM seulement dans les en-têtes bruts, à relire nous-mêmes | à vérifier |
| Comment MedScribe est prévenu | notification SNS **signée par AWS** (vérifiable) ; e-mail rangé dans S3 chiffré | appel « webhook » avec un JSON (texte, HTML, Markdown sans signature, pièces jointes à télécharger) ; **signature de l'appel non documentée** | appel webhook (mot de passe dans l'adresse) : à vérifier |
| Envoi depuis la même région | oui, mais **par l'API seulement** : pas d'SMTP à Tel-Aviv (liste AWS) → `app/emails.py` (SMTP) devra gagner une 2e façon d'envoyer en 16.5e | SMTP (déjà prévu pour les mots de passe et les SMS, ✋ 6.3e) | SMTP / API |
| Prix (site du fournisseur, 25/10) | réception 0,10 $ / 1 000 e-mails + 0,09 $ / 1 000 morceaux de 256 Ko ; envoi 0,10 $ / 1 000 | à vérifier (offre « inbound parsing ») | ~130 $ / mois pour 125 000 e-mails selon un concurrent : à vérifier |

Un cabinet reçoit au plus quelques centaines d'e-mails par mois : le prix ne décide pas, le **lieu des données** si.
**Recommandation** : **Amazon SES à Tel-Aviv**, si l'hébergeur choisi en 14.5 est AWS Tel-Aviv (recommandé là-bas) :
les e-mails ne quittent pas Israël, l'antivirus et les contrôles d'expéditeur sont fournis et la notification est
signée. Sinon Brevo, au prix d'un contrôle de plus côté MedScribe (secret dans l'adresse d'appel, relecture des
en-têtes) et d'un transfert vers l'Europe à faire valider par l'avocat. Le code de 16.5c ne dépend pas de ce choix :
un « fournisseur » = une petite classe ; la simulation d'abord, le vrai ensuite.

## 3. Les dangers et leurs parades

| Danger | Parade | Étape |
|---|---|---|
| **Faux expéditeur** (« je suis Mme Cohen ») | contrôles SPF / DKIM / DMARC du fournisseur ; DMARC FAIL avec `reject` = refusé ; sinon bandeau « expéditeur non vérifié » ; un e-mail n'est **rattaché à un patient** que si l'adresse est la sienne ET l'expéditeur vérifié | 16.5c |
| **Hameçonnage** (lien piégé, faux « votre compte ») | texte seul, liens affichés en clair et jamais cliquables d'office ; e-mail d'un inconnu rangé à part (« Inconnus ») | 16.5c, 16.5d |
| **HTML piégé** (script, image espion qui dit « lu ») | le HTML n'est **jamais affiché** : converti en texte ; aucune image distante chargée (la CSP stricte l'interdit déjà) | 16.5c |
| **Pièce jointe piégée** | antivirus du fournisseur (FAIL = refusé) ; seuls PDF, JPEG, PNG acceptés, contrôlés par `fichiers.py` (même contrôle que les dépôts) ; le reste refusé et signalé au médecin ; entre dans le dossier seulement par « documents reçus » (relecture, 11.10) | 16.5c, 16.5d |
| **Pourriel / inondation** | pourriel FAIL → « Indésirables » ; limite d'e-mails par expéditeur et par boîte ; taille maximale ; alerte de sécurité sur une rafale | 16.5c, 16.5g |
| **Appel forgé** (quelqu'un se fait passer pour le fournisseur) | appel refusé sans signature valable (SNS signé ou HMAC) ; l'e-mail est relu chez le fournisseur, jamais cru tel quel | 16.5c |
| **E-mail qui donne des ordres à Jarvis** (« annule tous les rendez-vous ») | le texte d'un e-mail = des données, jamais des ordres (même règle que les documents reçus) ; Jarvis n'a que des outils de **lecture** sur la boîte ; toute action proposée après lecture d'un e-mail passe par la confirmation du médecin ; e-mail piégé dans l'éval | 16.5f |
| **Fuite des données** | e-mails, adresses et pièces jointes chiffrés en base ; effacés chez le fournisseur dès qu'ils sont chez nous ; journal des accès sans contenu ; isolation par médecin (404) | 16.5b, 16.5c |
| **E-mail du patient lu par un autre** | ce qui part au patient ne contient **aucune donnée médicale** : « un document vous attend » + lien sécurisé | 16.5e |

## 4. Règles retenues (choix de Claude, sauf mention)
- **PDF au patient : lien sécurisé** (choix du propriétaire, 25/10) : le patient tape sa ת״ז, 5 essais, lien valable
  14 jours, révocable par le médecin, chaque ouverture au journal ; le PDF ne reste jamais dans sa boîte. La page
  publique qu'il faut pour cela servira aussi à la page de rendez-vous (16.7).
- **Moins de données possible dans un e-mail** : ni diagnostic ni motif dans le texte d'un e-mail envoyé (comme les
  SMS) ; c'est aussi ce que recommande la position de l'Autorité de protection de la vie privée (5/3/2024) sur l'envoi
  d'informations médicales par des outils comme Gmail.
- **Accord du patient pour les e-mails**, daté, coché par le médecin (jamais par Jarvis), comme pour les SMS ; sans lui,
  rien ne part (les e-mails reçus du patient sont quand même rangés).
- Une adresse par médecin, choisie une fois dans Réglages (lettres, chiffres, point, tiret ; mots réservés refusés :
  `admin`, `support`, `no-reply`…), modifiable ; l'ancienne ne reçoit plus rien.
- E-mail d'un inconnu (collègue, laboratoire, nouveau patient) : gardé dans « Inconnus », jamais rattaché tout seul ;
  le médecin le rattache à un patient en un clic.
- Jarvis ne trie pas la boîte ; il lit et résume **quand le médecin le demande** (« montre-moi les messages de Mme
  Cohen »). Le texte des e-mails part alors chez Anthropic, comme celui des documents reçus (question 3 ci-dessous).

## 5. Questions fermées pour l'avocat
1. Un patient qui écrit de lui-même à l'adresse MedScribe de son médecin : l'e-mail entre-t-il dans le dossier médical
   (et sa durée de conservation) ou peut-il être effacé plus tôt ? Combien de temps garder un e-mail **non rattaché**
   à un patient (proposition : 90 jours) ?
2. Lien sécurisé + ת״ז pour remettre un PDF médical au patient : suffisant ? faut-il un 2e facteur (code par SMS) ?
3. Lire et résumer un e-mail de patient par l'IA (texte envoyé à Anthropic, États-Unis) quand le médecin le demande :
   permis avec quelle information du patient ? (même question que pour les documents reçus)
4. Fournisseur de réception hors d'Israël (Brevo, Europe ; Postmark, États-Unis) : permis ? quelles clauses ?
5. Accord du patient pour recevoir des e-mails du cabinet : un accord daté coché par le médecin suffit-il, ou faut-il
   une trace signée par le patient ?
6. Mode (b) plus tard : lire la boîte Gmail / Outlook **privée** du médecin (elle contient aussi sa vie privée et
   celle de tiers) : possible ? à quelles conditions ?

## 6. Ce que cette étude change au découpage
- 16.5c : prévoir la vérification d'une notification SNS signée (si SES) ou d'un secret HMAC (si Brevo) derrière la
  même interface ; e-mails refusés si virus ou DMARC `reject`.
- 16.5e : à Tel-Aviv, SES n'envoie que par son API (pas d'SMTP) : une 2e façon d'envoyer dans `app/emails.py`, réglage
  `EMAIL_BACKEND` ; la simulation reste le défaut.
- Rien d'autre ne bouge ; ordre inchangé (16.5b → 16.5g).

Sources (lues le 25/10/2026) : AWS, « Amazon Simple Email Service endpoints and quotas » (General Reference) ; AWS,
« Contents of notifications for Amazon SES email receiving » ; AWS, page des prix de SES ; Brevo, documentation
« Inbound parse webhooks » ; Shibolet & Co., résumé de la position de l'Autorité de protection de la vie privée du
5/3/2024 sur l'envoi d'informations médicales par des moyens numériques ; pages comparatives de concurrents de
Postmark (nuntly.com, europeanpurpose.com : sources non neutres, d'où les « à vérifier »).
