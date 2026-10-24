# MedScribe — plan de travail

On coche au fur et à mesure. Une étape = un commit propre. **Ce fichier est la source de vérité de l'avancement** :
une nouvelle session commence par le lire (avec `CLAUDE.md` pour la méthode de travail).

## Où on en est (mis à jour le 14/10/2026, en fin de journée)

Phases 0 à 4 terminées, phase 5 faite (5.2 : gain à mesurer quand Docker remarchera), phase 6 bien avancée, phases 7 et 8 faites, phase 9 faite (agenda), phase 10 faite (Jarvis : lots 1 et 2, agenda), phase 11 terminée, phase 12 commencée. **1972 tests** (sans aucun service externe, ~3 à 9 min),
couverture ~95 %, `ruff` vert. Comptes-rendus : **100 %** sur l'éval (prompt v3.5, 24 exécutions, 0 alerte, ~0,018 $/consultation). Jarvis :
**60/60** sur l'éval complète du 15/10 au soir (prompt v3.13, fin de la phase 11 ; 48/49 le matin en v3.9), ~0,015 $ par message grâce au cache de prompt (10.4 bis). Sécurité des comptes complète côté code (verrouillage, 2FA, inactivité,
révocation, mot de passe oublié).

**Prochaine étape** : **14.3f** (chiffrement et clés : rotation sans perte, copie de secours de la clé), puis 14.3g ; 14.3e2 attend ton choix (2FA obligatoire) ; 14.3e faite le 24/10 (documentation de l'API fermée, proxy HTTPS configurable, en-têtes complétés, session de 12 h au plus — choix à confirmer) ; 14.3d faite le 24/10 (les 44 routes, 22 outils de Jarvis et 3 de Zikaron qui prennent un identifiant refusent ceux d'un autre médecin avec la même réponse qu'un identifiant inexistant ; 1 défaut mineur corrigé : `lister_rdv`) ; 14.3b3 faite le 24/10 (bandeau « interrompue » : durée gardée sur le poste comptée, « 0:00 » → « 0:10 ») ; 14.3b2 faite le 24/10 (audio gardé dans le navigateur chiffré, clé propre au médecin donnée seulement au médecin connecté ; vrai Chrome tué net : aucun son lisible sur le disque, reprise réussie après reconnexion) ; 14.3a, 14.3b, 14.3c faites (Pillow 13 sans faille connue ; audio du navigateur 48 h au plus ; audio d'une écoute abandonnée transcrit puis effacé après 7 jours) ; 14.2 faite (modèles des documents des règlements de 2017, hébreu + français, « [ ] » à remplir avec l'avocat) ; 14.1 faite (carte des données et des risques en français et en hébreu pour l'avocat, `docs/securite/` ; constats : aucune sauvegarde, nom et date de naissance des patients en clair, clé sur le même serveur, 2FA facultative ; 12 questions pour l'avocat) ; **phase 13 terminée** le 21/10 ; 13.8 faite (liste israélienne complète par rapport au registre officiel — les noms « absents » étaient des marques annulées —, garde-fou des médicaments essentiels, 12 572 marques retirées reconnues comme « Doliprane » (Prozac → Fluoxetine, choix fait pendant la nuit), mise à jour automatique chaque dimanche sans redémarrage ; Opus 3/3) ; 13.7 faite (Jarvis et Zikaron répondent dans la langue du MESSAGE, quelle que soit celle du compte — le serveur la reconnaît lui-même —, noms jamais transcrits ; certificat dans la langue du compte sauf demande, choix fait pendant la nuit, à confirmer ; **Opus 5.5 18/18 et Zikaron 5/5**) ; **13.6 terminée** ; 13.6b faite (un PDF en hébreu ou en arabe est relu tel que la page s'affiche, remis dans l'ordre de la lecture — nom, tableau de droite à gauche, lignes qui mêlent hébreu, latin et chiffres —, même pour un vrai PDF imprimé par Edge ; l'IA reçoit ce texte et y recopie ses lignes ; **Opus 5.5 9/9** pour 0,27 $, Haiku 9/9) ; 13.6a4b faite (même patient écrit dans l'autre alphabet reconnu par sa ת״ז — plus de fausse alerte « autre patient » —, une autre ת״ז signalée même avec le même nom, date d'un document israélien lue jour/mois ; Haiku 7/8 pour 0,009 $, le seul échec est 13.6b ; 2075 tests); 13.6a4 faite (l'éval des documents reçus tourne sur des documents d'un cabinet israélien : laboratoire de Tel-Aviv en anglais et en hébreu, mg/dL, courrier en hébreu ; Haiku 5/8 pour 0,009 $, les 3 échecs sont de vrais défauts rangés dans 13.6a4b et 13.6b ; Opus mesuré une seule fois après 13.6b, ton choix) ; 13.6a3 faite (l'éval de Zikaron tourne dans un cabinet de Tel-Aviv : patients israéliens, en hébreu pour le médecin réglé en hébreu, médicaments du registre, piège du dimanche 11 ; **Opus 5.5 26/26**, 0,010 $ par message, 0,25 $ ; Haiku 26/26) ; 13.6a2b faite (« metformine » trouve maintenant Metformin, Glucophage et מטפורמין ; « diabète » ne trouve jamais un patient seulement sous traitement ; Haiku 9/9 sur la patientèle ; 2035 tests) ; puis 13.6a3 Zikaron, 13.6a4 documents reçus ; 13.6a2 faite (éval de Jarvis dans un cabinet de Tel-Aviv : patients, médicaments, bilans en mg/dL, semaine israélienne ; trou du vérificateur corrigé — une amoxicilline du registre (Amoxicillin, Moxypen, Augmentin) donnée à une patiente allergique n'était pas vue — ; **Opus 5.5 65/65**, 0,016 $ par message, 1,07 $ ; Haiku 60/65) ; 13.6 découpée en 4 ; 13.6a faite (éval des comptes-rendus : les 17 cas sont israéliens, noms du registre exigés partout ; **17/17** sur Haiku et sur Opus 5.5, 0 alerte, 0,027 $ par consultation, 0,46 $ en tout) ; **13.5 terminée : la France est retirée du produit** ; 13.5d faite (base de données : l'ancien compte de Paris passe à l'heure d'Israël, colonnes pays / RPPS / n° AM / n° de sécurité sociale supprimées — aucune vraie donnée —, migration montée / descente / remontée testée automatiquement ; base locale migrée ; « RGPD » remplacé par des mots neutres ; README à jour : produit israélien, 2 lignes fausses retirées ; 1991 tests) ; 13.5c faite (patient : plus de n° de sécurité sociale français, ת״ז et caisse maladie toujours affichées ; consentement en hébreu seulement, même pour un ancien compte ; SMS seulement vers les portables israéliens +972 ; un numéro saisi sans pays est israélien, Israël en tête de la liste des pays ; 1990 tests) ; 13.5b faite (médecin : l'inscription et « Mon compte » ne demandent plus de pays — tout nouveau compte est israélien —, RPPS et n° AM retirés de l'écran, des PDF et de Jarvis : la licence est le seul numéro du médecin ; code postal à 7 chiffres ; **défaut corrigé** : entre minuit et 1 h en Israël, un PDF portait la date de la veille (heure de Paris cachée) — tout le produit est maintenant à l'heure d'Israël ; 1997 tests) ; 13.5a faite (médicaments : le registre israélien est la seule base, pour tous les comptes — autocomplétion, alertes du brouillon, Jarvis — ; la liste française est gardée figée, seulement pour reconnaître « Doliprane » et proposer « Paracetamol » — ton choix — ; exemples des outils de Jarvis israéliens ; consigne des médicaments de Jarvis passée dans les règles communes ; 1995 tests) ; 13.4 faite (les tests tournent sur un cabinet israélien par défaut — Tel-Aviv, +972, ת״ז, Acamol / Nurofen / Moxypen, PDF de consentement en hébreu — ; ce qui ne teste encore que la France le dit (`PROFIL_FR`, `auth_fr`) ; l'aperçu de l'interface tourne sur le vrai cabinet israélien ; 2018 tests ; défaut trouvé → nouvelle étape **13.6b** : un PDF en hébreu peut être relu à l'envers, nom du patient non reconnu) ; 13.3 faite (cabinet de démo de Paris supprimé : la démo, la démo publique et les captures des 3 PDF de vente sont israéliennes, Jarvis des PDF parle de מרים כהן) ; 13.2 faite (inventaire de tout ce qui n'existe que pour la France + plan : colonne `pays` retirée, RPPS / n° AM / NIR supprimés, 13.5 découpée en 4 ; défaut trouvé : l'heure de Paris cachée dans `config.FUSEAU` date un PDF de la veille entre minuit et 1 h en Israël ; ✋ choix attendu : garder la liste française comme liste de marques étrangères) ; 13.1f3d faite (le contrôle pharmacologique ne prend plus un renouvellement pour un doublon ; les vraies alertes restent : 16/16) ; 13.1f3c faite (dossier du patient donné à l'IA pour reconnaître un nom mal entendu — « וסק » → Norvasc —, tension « מעל 60 » signalée « à vérifier » au lieu d'être inventée ; Opus sur le vrai son : 8/8 notes fidèles) ; 13.1f3b faite (marques hébraïques du registre écrites exactement en lettres latines : « Promnix » juste sur Haiku et Opus ; 2e passage Opus stable : 138/138 faits dans les notes, 131/132 dans le compte-rendu, l'heure 58/58 et 35/35 ; 2,71 $) ; 13.1f3 faite (Opus 5.5, **2,74 $** : 100 % des faits dans les notes, 131/132 dans le compte-rendu, 208/208 notes fidèles, l'heure tient) ; 13.1f2c faite (notes regroupées par sujet sans perdre un chiffre, plafond 150 : l'heure en hébreu tient — 114 notes — et 98 % des faits sont dans les notes sur Haiku) ; 13.1f2b3 faite (Jarvis ajoute une constatation dictée à l'examen clinique, 6/6 sur Haiku) ; 13.1f2b2 faite (l'examen clinique et le poids / la taille à l'écran de la consultation et dans le PDF, message « poids du dossier mis à jour » après validation, 6 langues, PDF de vente refaits) ; puis 13.1f3 (passage sur Opus 5.5, coût annoncé avant). 13.1f2b faite (serveur : section « examen clinique » + poids / taille mesurés, qui vont tout seuls au dossier à la validation — ton choix — ; alertes si un chiffre de l'examen n'a jamais été dit ; sur Haiku, faits retrouvés dans le compte-rendu 96 → **129/132**, 0,13 $). 13.1f2 faite (mise au point sur Haiku, **0,21 $** : 5 défauts de l'éval corrigés — juge coupé sur l'heure, plafond compté comme des échecs, valeur corrigée écrite à côté de la bonne, 4 médicaments des scénarios absents du registre israélien, retour de vacances compté comme bavardage — ; défauts de l'IA trouvés : plafond de 100 notes atteint vers 40 min, aucune section « examen clinique » dans le compte-rendu, noms hébreux mal passés en lettres latines, notes parfois dans la mauvaise langue, correction pas suivie). 13.1f1e4 faite (l'heure en hébreu jouée en son : **6 %** de mots mal entendus ; temps réel presque tenu sur ton portable — retard au plus 2 min 49, 1 min 46 d'attente après « Terminer » — serveur avec carte graphique pour la vente ; modèles téléchargés au premier lancement (`python -m app.modeles`, service Docker `modeles`) et chargés au démarrage du worker ; défaut corrigé : `.env.example` proposait encore le petit modèle). 13.1f1e3 faite (liste de mots médicaux + 14 médicaments du registre donnée à Whisper dans les 6 langues, sans aucun chiffre ; phrases inventées retirées — celle de la Knesset et « abonnez-vous » en arabe ont disparu ; mots mal entendus 11 → **10 %**, médicaments bien écrits 7/13 → **11/13** ; « 100 על 60 » reste mal entendu ; Whisper ~10 % plus lent (hébreu +15 %), temps réel toujours pas prouvé). 13.1f1e2 faite (deux modèles : turbo + ivrit.ai pour l'hébreu, 8 cœurs, une seule nouvelle tentative ; mots mal entendus 20 → **11 %**, hébreu simple 6 %, russe / hébreu 11 % ; mémoire 3,15 Go ; dictée à Jarvis juste mais 15-20 s sur ton portable ; temps réel pas prouvé : mesure faite batterie à 4 %, à refaire en 13.1f1e4). 13.1f1e1 faite (la langue de CHAQUE passage reconnue par un petit modèle, `base`, parmi les langues attendues ; le russe du patient écrit en lettres russes au milieu de l'hébreu, plus aucune lettre arabe ; 7 scénarios en temps réel sur ton PC, pire paquet 68 → 27 s ; défaut trouvé et corrigé en mesurant : une seule fausse détection sûre ajoutait l'arabe pour toute l'heure en hébreu → il faut maintenant 2 passages sûrs de 3 s ; 1 094 vrais passages sur 1 096 dans la bonne langue). 13.1f1d faite (comparaison gratuite de Whisper sur ton PC : large-v3-turbo 16 % de mots mal entendus contre 21 % pour small ; ivrit.ai le meilleur en hébreu (5 à 13 %) mais inutilisable en arabe et en anglais ; aucun ne gère encore les langues mêlées (notre serveur choisit une langue par paquet) ; ton choix : les deux modèles). 13.1f1c faite (vrai son : voix de synthèse de Windows en hébreu, russe, anglais, arabe → paquets WebM comme le navigateur → vrai serveur → vrai Whisper, vraie coupure ; aucun mot perdu ni passage manquant ; mais Whisper `small` entend mal 4 à 35 % des mots, ne tient pas toujours le temps réel (tours de 48 à 68 s pour 30 s de son), écrit une phrase d'hébreu en lettres arabes et invente une phrase dans le scénario des langues mêlées, écrit la tension « 128 על 78 » de travers, déforme Acamol ; ton enregistrement se rejouera avec `--audio` ; aucun appel payant ; 1880 tests). 13.1f1b faite (scénarios longs : une consultation d'~1 h en hébreu — 55 min, 59 faits, 21 appels des notes, pièges : corrections, appel du labo sur un autre patient, ordonnances relues —, arabe, anglais, coupure + reprise ; 10 scénarios, 1 h 36 de consultation en tout ; aucun appel payant ; 1855 tests). 13.1f1 faite (moteur de l'éval de l'écoute en direct : rejoue une consultation comme en direct avec les vraies notes et le vrai compte-rendu, contrôles exacts + juge IA dont chaque décision est écrite, coût et durées ; 6 scénarios courts dont ton faux rendez-vous, script dans `docs/faux_rendez_vous.md` ; 30 tests gratuits, aucun appel payant ; 1852 tests). 13.1e faite (compte-rendu d'une consultation d'1 h : la réponse a la place de finir, envoyée en continu ; réponse coupée refaite une fois ; défaut corrigé : une transcription d'1 h ne pouvait pas être corrigée, limite 50 000 → 120 000 caractères ; 1819 tests). 13.1d2 faite (notes en direct affichées sous l'enregistreur, les dernières en haut, chaque point se déplie sur la phrase entendue ; résumé replié sur le bandeau « interrompue » ; notes de démonstration en IA simulée ; 6 langues ; 1808 tests). 13.1d faite (serveur des notes en direct : toutes les ~2 min 30, Claude note les points importants, chacun appuyé sur une phrase vraiment dite, sinon jeté ; modèle réglable `NOTES_MODEL`, Opus 5.5 pour la vente, Haiku pour les essais ; un échec ne touche jamais la transcription ; aucune requête réelle encore ; 1806 tests). **Phase 14 ajoutée** (sécurité de toutes les données au niveau de la loi israélienne, après la phase 13, avant 12.15e ; aucun vrai patient avant sa fin) ; quitter la fiche = coupure : accepté par le propriétaire. 13.1c2 faite (navigateur : chaque seconde gardée sur le poste jusqu'à l'envoi, alerte rouge + bips en cas de micro coupé / réseau perdu / veille, bandeau « Reprendre / Terminer » sur la fiche, « Relancer la rédaction », un seul onglet, écran allumé, arrêt à 1 h ; quitter la fiche = coupure, plus « Terminer » ; 1788 tests) ; 13.1c faite (serveur de la reprise : la consultation dit où reprendre, route « reprise », « Relancer » la rédaction, une consultation coupée n'est plus jamais « à supprimer », paquet reçu après une longue veille gardé ; 1787 tests) ; 13.1b2 faite (le navigateur envoie un paquet toutes les 30 s pendant l'enregistrement ; « Terminer » ouvre directement la consultation rédigée ; plus de bouton « Générer » ; essai réel dans Edge réussi ; 1776 tests) ; 13.1b faite (serveur de l'écoute en direct : paquets chiffrés, transcrits au fil de l'eau jusqu'au dernier silence, effacés une fois transcrits ; essai réel avec le vrai Whisper : aucun mot perdu ni doublé aux jonctions ; 1773 tests) ; 13.1a faite (mesures : Whisper tient le temps réel sur le PC du propriétaire, ~13 s par morceau de 30 s ; un seul enregistrement continu + en-tête WebM gardé par le serveur ; 32 kbit/s suffisent ; morceau qui mêle deux langues = point faible ; notes en direct ≈ 0,50 $/h en Opus, 0,25 $ en Sonnet, 0,015 $ en Haiku : choix du propriétaire avant 13.1d). **Phase 13** (demandes du 18/10, voir plus bas) : produit vendu en **Israël seulement** (France retirée, 6 langues gardées), Jarvis et Zikaron répondent dans la langue du message, liste israélienne des médicaments complète, consultations de 10 min à 1 h ; ordre : 13.1 → 13.8, puis 12.15e (PDF de vente refaits pour le produit israélien, 3 langues), puis 12.16 ; 12.15d2 faite (tâches de la démo jamais un jour fermé, dans les deux cabinets) ; 12.15d faite (« Lancer la démo » ouvre le cabinet israélien ; une ancienne demo.db française est recréée toute seule ; `--pays FR` pour Paris) ; 12.15c faite (cabinet de démo israélien tout en hébreu : 17 patients, 49 consultations, médicaments du registre israélien ; il remplacera le cabinet français dans la démo, choix du propriétaire) ; 12.15b faite (réponses de Jarvis et de Zikaron dans le sens de la langue : en hébreu, une réponse qui commençait par un nom latin s'affichait de gauche à droite) ; 12.15 faite (PDF de vente en français, hébreu et anglais, test qui refuse une page qui déborde) ; 12.14 faite (Zikaron, l'agent des archives : bloc en haut des Archives, cherche / lit / ouvre, propose une restauration confirmée d'un clic ; éval 24/26 puis homonymes corrigé 2/2, 0,26 $) ; 12.13 faite
(espace « Archives » marron clair dans les Réglages : tout se lit sans désarchiver, restauration au choix, export
complet) ; 12.12c faite (le médecin choisit la couleur du site dans une
barre arc-en-ciel des Réglages, aperçu en direct) ; 12.12b
faite (style Indigo sur tout le site, toutes ses couleurs tirées d'une teinte, lisibles pour les 360) ; 12.12 faite (3 styles comparés ;
choix du propriétaire : base Indigo, couleur au choix du médecin) ; 12.11b faite (parenthèses remises dans le bon sens dans les PDF en hébreu / arabe) ; 12.11 faite (consentement et PDF « sans enregistrement » en hébreu pour un cabinet israélien, phrase donnée à l'écran par le serveur) ; 12.10d faite (Jarvis propose la molécule d'une marque étrangère et attend le « oui » ; éval 6/6) ; **12.16** (revue complète du projet par un œil d'ingénieur logiciel) ajoutée à la fin de la phase 12 ; 12.10c faite (même molécule deux fois sur l'ordonnance : alerte avec la dose totale, sans IA) ; 12.10b faite (citations en hébreu : lettres collées tolérées, éval de confirmation ~0,07 $ si le propriétaire l'accepte), puis **12.11** ; 12.2 à 12.10 faites (12.10 : base israélienne des médicaments, noms justes 15/15 à l'éval) (PDF de vente : `docs/presentation/MedScribe_presentation_fr.pdf`) ; la phase 12 compte 14 étapes (12.2 à 12.15) tirées des 11 remarques du propriétaire après son test ; **6.2** (démo en ligne, vidéo, README final) gardée pour la fin. **Phase 11 terminée** : toutes les demandes D1 à D8 du propriétaire sont faites ; 11.13 faite (message au patient après des résultats, D4 ; éval 66/66) ; 11.12 faite (rappel SMS automatique la veille des rendez-vous, D5) ; 11.11 faite (socle d'envoi de SMS aux patients, en mode simulation : aucun fournisseur choisi) ; 11.10 faite (D3 : documents reçus lus par l'IA, relus et validés, puis utilisés par Jarvis ; évals 16/16 et 28/28) ; 11.1 à 11.9 faites (application entière en 6 langues ; consultation dans n'importe quelle langue, compte-rendu dans celle du médecin). Les nouvelles demandes du propriétaire
(14/10) sont analysées et découpées en 13 étapes dans la **phase 11** ; ses 4 choix sont faits (6 langues, SMS,
envoi des résultats au clic du médecin, rappel 24 h automatique). Restent ouverts : 6.2 (démo en ligne, vidéo, README final) et ✋ son test dans le navigateur.

## 🕐 Pendant ton absence du 24/10 (« continue sans mon accord ») : choix faits pour toi (à confirmer)
- **14.3b2, clé de l'audio gardé sur le poste** : une clé tirée au hasard par médecin, gardée chiffrée en base
  (plutôt que calculée à partir d'un secret du serveur : changer ce secret aurait rendu illisible l'audio gardé).
  Sans clé (serveur injoignable au tout début, page non sécurisée), **rien n'est écrit sur le poste** : l'audio reste
  en mémoire et part au serveur comme avant. Recommandé : jamais de son en clair sur le disque.
- **14.3e, durée maximale d'une session : 12 h** (une journée de travail), puis nouvelle connexion, même en restant
  actif. Autre choix possible : une constante (`SESSION_MAX_HEURES`).
- **Question ouverte (pas décidée)** : double authentification obligatoire pour les vrais comptes (14.3e2) —
  recommandé (données de santé, niveau « élevé » des règlements de 2017), mais cela change l'inscription : à toi.
- Aucune éval payante lancée (0 $).

## 🌙 Nuit du 20 au 21/10 : choix faits pour toi (à relire et confirmer)
Tes consignes (20/10 au soir) : continuer les étapes comme toujours, « oui » à chaque « on continue ? », budget des
évals **1,50 $** au total ; une question → l'option recommandée, écrite ici.
- **13.7, documents de Jarvis (certificat, courrier) demandés dans une autre langue que celle du compte** : écrits
  dans la **langue du compte** (papiers officiels du cabinet), sauf si le médecin demande une autre langue
  (« écris-le en russe »). Recommandé : un médecin réglé en hébreu qui écrit en russe à Jarvis veut en général un
  certificat en hébreu pour l'école ou l'employeur. Testé (scénario `message-russe-document-compte-hebreu`). Si tu
  préfères la langue du message, c'est une phrase de la règle à changer.
- **13.7, langue reconnue par le serveur** (pas une question, mais une décision technique à connaître) : la règle
  seule ne suffisait pas ; le serveur dit à l'IA dans quelle langue répondre (détail dans 13.7).
- **Non fait faute de budget** : Opus sur les 74 scénarios de Jarvis (~1,50 $) ; seuls les 18 scénarios touchés
  par la langue ont été mesurés sur Opus (18/18).
- **13.8b, marques retirées du registre israélien** (« Prozac », « Ciproxin ») : reconnues comme « Doliprane » (jamais
  ajoutées ; Jarvis propose la molécule et attend ton accord). Recommandé : les médecins diront encore ces noms
  longtemps ; sans cela, Jarvis répondait seulement « vérifiez le nom ». Si tu ne le veux pas : retirer
  `ETRANGERES["Israël"]`.
- **13.8, complétude** : aucune autre source que le registre officiel n'a été ajoutée (pas besoin : aucun trou).
- **14.3b, audio d'une écoute coupée gardé dans le navigateur** : déconnexion par le menu = question puis effacement
  (annuler le garde pour « Reprendre ») ; déconnexion automatique = gardé pour reprendre ; tout est effacé au bout de
  48 h. Recommandé : ne jamais perdre en silence l'audio d'une consultation, ne jamais le laisser traîner sur un
  poste. Autre choix possible : effacer aussi à la déconnexion automatique (perte possible de minutes d'audio).
- **14.3c, audio d'une écoute coupée jamais reprise, sur le serveur** : au bout de **7 jours** sans reprise, tout ce
  qui reste est transcrit, puis l'audio est effacé ; tu peux toujours « Relancer la rédaction ». Recommandé : une
  consultation coupée se reprend le jour même ; 7 jours laissent de la marge (week-end, panne). Autre durée
  possible : une constante (`ABANDON_JOURS`).
- **14.1, niveau de sécurité visé** : j'ai recommandé dans le document de viser le niveau **élevé** des règlements
  de 2017 (un logiciel pour beaucoup de cabinets, hébergé au même endroit, peut en dépasser les seuils). C'est à
  confirmer par l'avocat ; rien n'est codé pour l'instant.
- Dépensé : 13.6b Haiku 0,011 $ + Opus 0,27 $ ; 13.7 Haiku ~0,07 $ + Opus 0,33 + 0,10 + 0,06 $ ; 13.8b Opus 0,11 $
  → **~0,98 $** en tout (reste ~0,52 $).

## ✋ À faire par le propriétaire du projet (pas par Claude)
- [ ] **Choix (14.3e2)** : double authentification **obligatoire** pour les vrais comptes ? (recommandé : oui)
- [ ] **`.env`** : `ACCESS_TOKEN_MINUTES=20` (il y reste 60) et ajouter `REDIS_PASSWORD=...` (requis par docker-compose).
- [ ] **GitHub** (0.2) : créer un dépôt **privé** vide, puis donner son adresse à Claude pour le relier et pousser.
- [ ] **Docker Desktop** : le relancer (il ne démarrait plus ; son processus a été arrêté par erreur le 13/10).
  Puis tester `docker compose up --build` (jamais testé en réel : 2.3, 5.4).
- [ ] **Service d'e-mails** : en choisir un (Brevo, Mailjet, SES...) et remplir les lignes `SMTP_*` du `.env` (6.3e).
- [ ] **Phase 11** : choisir le fournisseur SMS (Brevo recommandé : le même compte que les e-mails ; sinon
  Twilio) puis ouvrir un compte : d'ici là, tout fonctionne en simulation (rien n'est envoyé) ; faire relire par
  un avocat le texte de consentement (11.4) et par des locuteurs natifs les traductions (11.8) et les PDF de vente en hébreu et en anglais (12.15).
- [ ] **Tester dans le navigateur** (`uvicorn app.main:app --reload` puis http://localhost:8000) — jamais vérifié à l'œil :
  confirmation de suppression par Jarvis (3.2), documents rédigés affichés (3.5), surlignage jaune des actions de
  Jarvis, mise en forme gras/listes du chat (5.7), page « Mon compte » (préférences, mot de passe, 2FA avec un vrai
  téléphone : 6.3b, 6.4, 6.3f), déconnexion après 15 min d'inactivité (6.3c), « Mot de passe oublié » (6.3e),
  compléments sur une consultation validée (7.1), profil à l'inscription et dans « Mon compte » (7.4), document
  de Jarvis modifiable et téléchargé en PDF (7.3), consentement par saisie du nom du patient (7.8), bouton ⚙️
  du chat de Jarvis (7.6), formulaire et fiche du dossier patient (7.2).
- [ ] **Enregistrer un faux rendez-vous joué à voix haute** (pour l'éval 13.1f1c : sa vraie voix, un vrai micro, si
  possible deux personnes, un peu de bruit, médicaments et doses dits) : le texte à lire est prêt dans
  **`docs/faux_rendez_vous.md`** (~4 min, en français) ; enregistrer avec le **magnétophone de Windows** (fichier
  .m4a), PAS avec l'application : elle efface le son dès qu'il est transcrit, il n'y aurait rien à rejouer. Ensuite,
  gratuit : `python -m evals.ecoute_eval --audio <fichier> --only proprietaire-fr --sans-ia` (13.1f1c).
- [ ] **Pour la vente : la meilleure technologie existante** (demande du 19/10 : « le meilleur logiciel qui fait que
  tout marche parfaitement et à une vitesse fulgurante ») : pendant le développement on garde le meilleur choix
  GRATUIT qui tient sur ton portable (13.1f1e : Whisper sur processeur, petit modèle `base` pour reconnaître la
  langue) ; avant la vente, choisir : serveur avec carte graphique (Whisper ~10 à 30 fois plus rapide : turbo peut
  alors reconnaître la langue de chaque passage, 96 % juste au lieu de 90 %), meilleurs modèles de transcription
  disponibles à ce moment-là (à remesurer avec `--comparer`), hébergement en Israël (phase 14). Claude préparera la
  comparaison chiffrée (coût par mois, vitesse, qualité) quand tu le demanderas. → **tout est écrit dans la phase 15** (20/10 : à faire vers la fin
  du projet, avant de clôturer ; « très important »).
- [ ] **Hors code** (phase 14, remplace 6.3d) : avocat israélien (vie privée + santé), hébergeur, contrats, assurance cyber, société de test d'intrusion.

---

## Encore ouvert dans les phases 0 à 11 (copie ; le détail est dans `ROADMAP_archive.md`)
- [ ] **0.2** Dépôt GitHub **privé** + push (sauvegarde, et la CI existe déjà).
- [ ] **6.2** Démo en ligne (mode `stub` ou clé limitée), vidéo de 2 minutes, README final.
- [ ] ~~**6.3**~~ Checklist française de `docs/BUSINESS.md` (HDS…) → **remplacée par la phase 14** (loi israélienne, 18/10).
- [ ] ~~**6.3d**~~ Hors code (hébergeur HDS…) → **remplacée par la phase 14** (hébergeur, contrats, avocat israélien, assurance).

Les phases 0 à 11, terminées, sont dans **`ROADMAP_archive.md`** (mot pour mot, avec toutes leurs notes) : ne
la lire que pour une question précise (chercher le numéro d'étape, par ex. « 11.8c », cité dans le code).

## Phase 12 — Tester l'application comme un vrai médecin (demande du propriétaire, 15/10/2026)

> « Je veux que tu me crées un compte avec plein de patients et de choses, comme si c'est un docteur qui utilise
> l'application depuis longtemps ; comme ça je pourrai découvrir tous les problèmes et décider quoi améliorer. Je veux
> une IA simulée, car pour l'instant je veux juger le design et toutes les fonctionnalités. »

- [x] **12.1 Démo complète d'un cabinet en activité depuis 18 mois.** Base séparée `demo.db` (la vraie base n'est
  jamais touchée), lancée en un double-clic (`Lancer la démo.bat`, port 8001), remise à zéro en un double-clic ; IA
  simulée (gratuit), audio traité sans Redis ni worker. Un médecin, une quinzaine de patients variés (âges, maladies
  chroniques, allergies, SMS acceptés ou non, en français, hébreu, arabe, espagnol, russe ; numéro fixe ; ancien
  numéro sans indicatif ; patient archivé), des dizaines de consultations validées sur 18 mois (avec consentement
  PDF, compléments), des brouillons, l'agenda de la semaine, des tâches (dont en retard), des documents reçus
  (validés avec leur PDF, un à relire), des SMS déjà partis (rappels, résultats), des préférences de rédaction.
  Jarvis simulé : un message clair au lieu d'une erreur. Ensuite : le propriétaire teste et note ses remarques, qui
  deviennent les étapes suivantes de cette phase.
  Fait (15/10) : `app/demo_cabinet.py` (`remplir`, une seule fois) : Dr Hélène Vasseur (préférences de rédaction),
  17 patients actifs + 1 archivée (enfants, personnes âgées, diabète, HTA, BPCO, FA, asthme, hypothyroïdie,
  insuffisance cardiaque, goutte... ; SMS acceptés en français, hébreu, arabe, espagnol, russe, refusés ; numéro fixe ;
  ancien numéro sans indicatif ; numéro israélien), 49 consultations validées sur 18 mois (transcription, ordonnance,
  examens, compléments datés, **PDF de consentement** pour chacune ; une consultation parlée en hébreu), 2 brouillons,
  ~30 rendez-vous (semaine passée, aujourd'hui, semaine prochaine, dont 2 nouveaux patients sans dossier ; jamais un
  dimanche sauf aujourd'hui, jamais deux en même temps, quel que soit le jour du lancement : test samedi, dimanche,
  lundi), 7 tâches (dont une en retard, deux faites), 4 documents reçus avec leur vrai PDF (bilan diabète, radio du
  thorax, courrier du cardiologue validés ; bilan thyroïdien à relire avec une alerte), un message de résultats lié
  au bilan, les rappels de la veille déjà partis (simulés) et ceux des prochaines 24 h. `tools/demo.py` +
  « Lancer la démo.bat » / « Remettre la démo à zéro.bat » : base `demo.db`, port 8001, IA simulée (clé API vidée
  même si le `.env` en a une), audio sans Redis ni worker, navigateur ouvert tout seul (`--sans-navigateur` pour les
  vérifications). Jarvis en IA simulée : « Mode démo : Jarvis est simulé… » au lieu de « clé API manquante ». La
  petite démo de `app/demo.py` reste celle de l'aperçu et de la démo publique. 13 tests (`test_demo_cabinet.py` :
  chaque écran répond pour chaque patient, PDF lisibles et conformes, dates). Visite réelle dans Edge (connexion,
  accueil, fiches, consultation, agenda, Jarvis) : aucune erreur. Limite : l'agenda suit le fuseau de l'appareil
  (Israël chez le propriétaire) : les rendez-vous de ce cabinet parisien y paraissent une heure plus tard.

### Remarques du propriétaire après 1 h de test dans la démo (15/10/2026, ses mots)
- **R1 — Israël.** « J'ai décidé de vendre mon application en Israël, donc la liste de médocs etc. devra changer. »
- **R2 — Bouton ⚙️ en haut à gauche.** « Il ne sert à rien car quand j'appuie sur le nom du docteur ça me propose Mon
  compte ou Réglages ou Déconnexion. Donc enlève ce bouton avec l'icône en haut à gauche. »
- **R3 — Signature.** « Le médecin s'inscrit avec sa signature dessinée sur une photo et la photo se colle sur chaque PDF
  que le médecin signe, comme un tampon. »
- **R4 — Archives.** « Si je peux désarchiver quelque chose, je peux choisir quoi désarchiver ? On dirait que ça
  désarchive tout. Il faut une vraie structure d'archives qui permet de tout faire dans ces archives : le médecin
  rentre dans la rubrique Archives et a accès à ce qu'il veut. Un autre agent que Jarvis, avec un autre nom, pourrait
  l'aider à chercher (par exemple les consultations du jeudi 11 ou les consultations de Pierre Parriet). Jarvis n'y
  aura pas accès. » Section déplacée : un bloc « Archives » dans les Réglages qui fait entrer dans les archives, avec
  une couleur marron clair « ambiance archives » (pas le site principal).
- **R5 — PDF de présentation et de vente** à envoyer à un médecin intéressé : tout ce que le site propose, en mettant
  en avant 1) l'écoute et la transcription des consultations (le médecin ne perd plus de temps à écrire = gain
  d'argent), 2) Jarvis qui l'aide à tout gérer de A à Z (expliquer tout ce qu'il fait), 3) la sécurité (avocat...).
  « Tu commences à l'écrire et au fur et à mesure tu le modifies pour qu'il soit toujours compatible au projet. »
- **R6 — Modifier une consultation.** « Après une consultation créée, on ne peut pas modifier ce qu'il s'est passé (au
  cas où l'IA a mal entendu) : je veux une option Modifier pour que le médecin corrige ce qu'il pense être une
  erreur. »
- **R7 — Enregistrer / Manuel.** Garder « Enregistrer » (le cœur du projet), enlever entièrement « Fichier audio » et
  « Texte », et mettre à la place « Manuel » (problème de réseau, ou patient qui refuse d'être enregistré) : comme un
  enregistrement de 0 seconde, compte-rendu vide que le médecin remplit (« Modifier ») en écrivant la discussion ; le
  PDF de consentement indique que le patient n'a pas accepté d'être enregistré.
- **R8 — Rappels en arrière-plan.** « Tout le bloc du message de rappel : je veux que tout se passe en arrière-plan, le
  site ne doit rien voir. Il faut juste qu'en backend le message s'envoie dès qu'on arrive 24 h avant le rendez-vous. »
- **R9 — SMS seulement dans le pays du médecin.** « Je veux que le SMS s'envoie que dans le pays où le médecin gère son
  site. »
- **R10 — Exporter.** Le bouton « Exporter » télécharge un JSON : « à quoi ça sert ? Si ça sert à rien, enlève-le ;
  mais j'ai bien aimé l'idée de pouvoir donner au patient une sorte de PDF avec tout son dossier médical (pas toutes
  les consultations, mais au moins les choses les plus importantes). »
- **R11 — Design.** « Je trouve que le design du site devient ennuyant quand on reste longtemps ; je ne sais pas ce
  qu'il faudrait faire pour que le site soit plus attirant. »
**Choix du propriétaire (15/10/2026)** : 1A (Israël pays principal, la France reste : chaque médecin choisit son
pays à l'inscription) · 2A (signature dessinée à l'écran OU photo, à l'inscription avec « plus tard », sur ordonnances,
comptes-rendus, certificats, courriers ; à vérifier par l'avocat pour les ordonnances en Israël) · 3A (archives = ce
qui a quitté l'activité ; tout consultable sans désarchiver ; désarchiver au choix) · agent des archives : **Zikaron**
(זיכרון) · 4A (« Modifier » même après validation, avec historique de chaque version) · 5A (Manuel : le médecin choisit
la raison, refus du patient ou problème technique ; le PDF dit la vraie raison) · 6 OK (rappels invisibles et toujours
actifs, fuseau tiré du pays, SMS seulement vers les numéros du pays du médecin, case d'accord SMS gardée) · 7A
(« Résumé médical (PDF) » dans la langue du patient ; export complet déplacé dans les archives) · 8A (PDF de vente
en français d'abord, puis hébreu, avec un prix ; rien de faux sur l'avocat) · 9 OK (3 styles à regarder, il choisit).

**Étapes, dans l'ordre (une par une, accord du propriétaire entre chaque) :**
- [x] **12.2 Interface allégée (R2, R8).** Bouton ⚙️ en haut à gauche retiré (les Réglages restent dans le menu du nom
  du médecin) ; panneau « Rappels » retiré des Réglages et rappels retirés de « Messages envoyés » (toujours actifs,
  gardés côté serveur comme preuve).
  Fait (16/10) : `boutonReglages` et son CSS supprimés (menu de gauche et barre du téléphone) ; `panneauRappels`
  supprimé (réglage `rappels_actifs` et `fuseau` gardés côté serveur sans écran : le fuseau viendra du pays en
  12.8) ; `GET /patients/{id}/messages` ne renvoie plus les rappels (l'export légal, si) ; 6 textes devenus inutiles
  retirés des 6 dictionnaires. Tests réécrits (plus de ⚙️, Réglages par le menu du compte, rappel parti mais invisible
  et présent dans l'export). 1243 tests ; aperçu sans anomalie.
- [x] **12.3 PDF de présentation et de vente, 1re version en français (R5).** Écoute et transcription (temps et argent
  gagnés), Jarvis de A à Z, sécurité (ce qui est réellement en place), prix proposé. Tenu à jour à chaque étape.
  Fait (16/10) : `docs/presentation/presentation_fr.html` (source, 6 pages A4 : couverture, écoute de la consultation
  avec un exemple de calcul « 5 min × 20 consultations = 1 h 40 par jour », Jarvis de A à Z avec ses garde-fous,
  tout le cabinet, sécurité, tarif **349 ₪ / mois / médecin, 1 mois d'essai**, contact à remplir) →
  `python -m tools.presentation` → `MedScribe_presentation_fr.pdf` (captures prises dans un cabinet de démo jetable,
  bandeau « démo » masqué, données fictives dites en légende ; réponse de Jarvis = illustration de l'outil de résumé).
  Honnêteté : chiffres des dernières évals (24/24, 60/60), Claude (Anthropic) nommé, avocat au futur (« sera
  vérifiée »), SMS réels et fonctions à venir dans « En préparation ». `tests/test_presentation.py` (19 tests) :
  promesses demandées présentes, aucune affirmation fausse (« validé par un avocat », « HDS », « conforme »...), ce
  qui n'existe pas encore SEULEMENT dans « En préparation » (prouvé : « Zikaron » glissé dans Jarvis → test rouge),
  PDF à jour. À la fin de chaque étape concernée : déplacer la fonction de « En préparation » vers sa section et
  reconstruire le PDF.
- [x] **12.4 Mode « Manuel » (R7).** « Fichier audio » et « Texte » retirés ; « Manuel » : raison choisie (refus du patient
  / problème technique), PDF de consentement qui dit la vraie raison, consultation vide que le médecin remplit.
  Fait (17/10) : fiche patient avec deux onglets, « Enregistrer » et « Manuel » (en Manuel, la phrase de consentement
  et « Générer le compte-rendu » disparaissent). `POST /api/patients/{id}/consultations/manuelle` (`raison` :
  `refus` | `technique`) : brouillon vide `source = "manuel"`, rien d'enregistré ni d'envoyé à l'IA, PDF « Consultation
  sans enregistrement » (`consentement.sans_enregistrement`, `pdf.render_sans_enregistrement`) qui écrit la vraie
  raison, rangé à la place du consentement ; journal `sans_enregistrement` + `create_manuelle`. Page de consultation :
  « Notes de la consultation » écrites par le médecin (refusées pour une consultation enregistrée : sa transcription
  est ce qui a été dit), « Rédigée par le médecin : pas de contrôle de l'IA », bouton « Sans enregistrement » ; PDF
  du compte-rendu « rédigé par le praticien » (plus « avec l'assistance d'une IA ») ; validation refusée sans motif.
  La route « texte » reste côté serveur (tests, évals) mais n'est plus proposée au médecin. Démo : une consultation
  manuelle (patiente qui a refusé l'enregistrement). PDF de vente : le mode Manuel passe de « En préparation » à la
  page de l'écoute. 13 tests (`test_consultation_manuelle.py`). Aperçu : un clic se perdait parce que le script
  cliquait sur l'ancienne fiche encore affichée pendant le chargement de la nouvelle (défaut du script, pas de
  l'application) ; corrigé. 1276 tests ; aperçu sans anomalie.
- [x] **12.5 « Modifier » une consultation, même validée, avec historique (R6).** Compte-rendu, ordonnance et
  transcription corrigeables ; chaque ancienne version gardée et visible (date, heure).
  Fait (17/10) : bouton « Modifier » sur une consultation validée (`#/c/<id>/modifier`) : raison facultative,
  compte-rendu, ordonnance et transcription modifiables, « Enregistrer la modification » / « Annuler ».
  `POST /api/consultations/{id}/modification` : 409 pour un brouillon (il se modifie comme avant), motif obligatoire,
  rien d'ajouté si rien n'a changé ; sinon l'ancienne version (date, raison, compte-rendu, ordonnance,
  transcription) part dans `consultations.versions` (chiffré, 50 versions au plus), `modifiee_le` mis à jour,
  journal `modification`. Page : « Modifiée le … » sous le titre, « Historique des modifications (n) » en lecture
  seule. PDF du compte-rendu et de l'ordonnance : « Modifié le … ». L'export garde toutes les versions. Migration
  `c1d2e3f4a5b6`. Démo : une ordonnance corrigée (Ibuprofène 400 → 200 mg). PDF de vente : l'étape 4 le dit, la
  ligne sort de « En préparation ». 11 tests (`test_modification_consultation.py`) ; 1288 tests ; aperçu sans anomalie.
- [x] **12.6 « Résumé médical (PDF) » pour le patient (R10).** Remplace « Exporter » (JSON) : identité, allergies,
  antécédents, traitements, groupe sanguin, poids / taille, 5 dernières consultations, derniers résultats validés ;
  dans la langue du patient.
  Fait (17/10) : bouton « Résumé médical (PDF) » sur la fiche à la place d'« Exporter » ; il ouvre le PDF dans un
  onglet. `GET /api/patients/{id}/resume-medical` (journal `resume_pdf` ; 404 pour un autre médecin ou un patient
  archivé) → `pdf.render_resume` : en-tête du cabinet, sexe, groupe sanguin, poids / taille (virgule décimale en
  français, espagnol, russe), médecin traitant, allergies, antécédents, traitements en cours (« Non renseigné. » si
  vide), les 5 dernières consultations validées non archivées (date, motif, diagnostic, médicaments ; jamais un
  brouillon), les 3 derniers documents reçus validés (titre, date, émetteur, valeurs avec normes, conclusion ; jamais
  « à relire »), zone de signature. Titres dans la langue des messages du patient, sinon celle du médecin ; le
  contenu reste tel que le médecin l'a écrit. L'export JSON garde sa route (pour les Archives, 12.13). PDF en hébreu
  vérifié à l'œil : deux défauts corrigés pour TOUS les PDF : l'hébreu dans une ligne en lettres latines sortait à
  l'envers (« ןיקת חווט ») ; une donnée isolée coupée en fin de ligne mettait sa parenthèse du mauvais côté. PDF de
  vente : le résumé est présenté comme disponible. 7 tests (`test_resume_medical.py`) + 2 (`test_pdf_langues.py`).
- [x] **12.7 Signature du médecin (R3).** Dessinée à l'écran ou photo (fond nettoyé), demandée à l'inscription
  (« plus tard » possible), modifiable dans « Mon compte », chiffrée, apposée comme un tampon sur ses PDF.
  Fait (17/10) : `app/signatures.py` : l'image (mêmes contrôles que la photo : format, taille, bombe ; partagés
  par `photos.ouvrir`) est nettoyée : couleur du papier estimée point par point (suit l'ombre d'une photo), seule
  l'encre reste, en bleu nuit, recadrée au plus juste, PNG transparent ≤ 900 x 300 (~6 à 30 Ko, ~0,2 s). Refusée
  si rien n'est signé (`serveur.signature_vide`) ou si ce n'est pas une signature sur une feuille blanche (plus de
  30 % d'« encre » : `serveur.signature_fond`). Colonne `doctors.signature` (migration `d2e3f4a5b6c7`) chiffrée
  (`EncryptedBytes`) et différée (pas déchiffrée à chaque requête). Routes `PUT/GET/DELETE /api/auth/signature`
  (journal `update_signature` / `delete_signature`). PDF : tampon de 6 x 1,8 cm au plus, du côté où commence la
  ligne (à droite en hébreu / arabe), bloc signature jamais coupé entre deux pages ; sur compte-rendu, ordonnance,
  certificats / courriers de Jarvis et résumé médical, jamais sur le consentement ni le PDF « sans
  enregistrement » ; sans signature, l'espace pour signer à la main reste. Interface : cadre de dessin (souris,
  doigt, stylet ; la page ne défile pas pendant la signature), « Importer une photo », page `#/signature` juste
  après l'inscription (« Plus tard », devient « Continuer » une fois enregistrée), panneau « Ma signature » dans
  « Mon compte » (le cadre se cache derrière « Changer ma signature »). 6 langues. PDF de vente : la signature
  passe dans « Sécurité ». 16 tests (`test_signature.py`), 6 erreurs glissées exprès toutes détectées ; aperçu :
  2 parcours ajoutés (dessin à la souris, « Changer »). À faire valider par l'avocat : la mention de l'ordonnance
  « Ne remplace pas une ordonnance officielle signée » alors qu'elle porte maintenant la signature.
- [x] **12.8 Pays du médecin : Israël ou France (R1, R9).** Choisi à l'inscription (Israël par défaut) : fuseau,
  langue par défaut (hébreu), pays des téléphones, SMS seulement vers les numéros de ce pays.
  Fait (17/10) : `app/pays.py` (IL : Asia/Jerusalem, hébreu, code postal à 7 chiffres ; FR : Europe/Paris, français,
  5 chiffres). Colonne `doctors.pays` (migration `e3f4a5b6c7d8`, qui passe aussi `code_postal` à 7 caractères) :
  les comptes d'avant, la démo et les évals restent en France. Inscription : « Pays du cabinet » en tête du
  formulaire, Israël proposé ; le fuseau en découle (heure des rappels) ; la langue du compte reste celle de l'écran
  d'inscription (un médecin francophone installé en Israël garde le français), l'hébreu ne s'applique qu'à un compte
  créé sans langue (API). « Mon compte » : pays modifiable (le fuseau suit) ; sans pays envoyé, le code postal est
  vérifié avec celui du compte. Code postal vérifié selon le pays (`serveur.code_postal_invalide`). Téléphones : le
  pays proposé (patients, cabinet) est celui du cabinet, et un numéro du cabinet envoyé sans pays est lu dans ce
  pays. SMS : `sms.verifier_destinataire(patient, doctor)` refuse un numéro d'un autre pays (`serveur.sms_hors_pays`) :
  messages de résultats (aperçu, envoi, Jarvis) et rappels 24 h ; strict (les DOM, +590, +262..., ne comptent pas
  comme la France). 5 textes dans les 6 langues. PDF de vente : carte « Six langues ». Aperçu : parcours
  « inscription_pays » (Israël par défaut, code postal et téléphone qui suivent la France). Les tests écrits avant
  sont un cabinet parisien (`PROFIL` avec `pays: FR`). 22 tests (`test_pays.py`). Reste pour 12.9 : RPPS et n° AM
  sont français (affichés aussi à un médecin israélien, facultatifs) ; un patient créé par l'API sans pays de
  téléphone est toujours lu en France (l'interface envoie toujours le pays, Jarvis doit écrire l'indicatif).
- [x] **12.9 Israël : patients et médecin.** Carte d'identité (ת״ז, chiffre de contrôle vérifié), caisse maladie
  (קופת חולים), numéro de licence du médecin.
  Fait (18/10) : patient : `numero_identite` (ת״ז : espaces et tirets acceptés, complété à 9 chiffres, chiffre de
  contrôle vérifié par `schemas.tz_valide`, `serveur.tz_invalide`) et `caisse_maladie` (Clalit, Maccabi, Meuhedet,
  Leumit), chiffrés comme le NIR ; médecin : `numero_licence` (מ.ר., « 12345 » ou « 1-12345 », 4 à 7 chiffres,
  facultatif comme le RPPS, `serveur.licence_invalide`). Migration `f4a5b6c7d8e9`. L'interface suit le pays du
  cabinet : profil avec la licence en Israël, RPPS et n° AM en France (ceux de l'autre pays cachés, désactivés,
  gardés) ; dossier patient avec ת״ז et caisse en Israël, NIR en France (un champ déjà rempli reste affiché) ;
  fiche qui les montre. PDF (compte-rendu, ordonnance, documents de Jarvis, résumé médical) : licence au lieu du
  RPPS pour un cabinet israélien ; « ת״ז … — כללית » sous le nom du patient (ordonnance en hébreu vérifiée à l'œil).
  Jarvis : « N° de licence (Israël) » dans ses informations du médecin (certificats), RPPS en France. 16 textes
  dans les 6 langues. PDF de vente : ת״ז, caisse et licence sortent de « En préparation » (mots hébreux isolés :
  « קופת חולים » se coupait en fin de ligne avec la parenthèse du mauvais côté). Aperçu : parcours
  « dossier_israel ». 28 tests (`test_israel.py`). À confirmer par un médecin israélien : le format exact du
  numéro de licence (accepté : 4 à 7 chiffres, préfixe « 1- » possible) et s'il doit devenir obligatoire.
- [x] **12.10 Israël : médicaments.** Base officielle du ministère de la Santé israélien (vérification des ordonnances,
  autocomplétion, alertes de l'IA) ; éval payante (coût annoncé).
  Plan (18/10) : source = registre officiel `registries.health.gov.il/Medicines` (l'ancien `israeldrugs.health.gov.il`
  y renvoie), service public `POST /api/Medicines/GetMedicines` qu'appelle le bouton « télécharger cette liste » du
  site (5 314 fiches, mises à jour le 17/10/2026). (a) `python -m app.data.maj_israel` → `app/data/medicaments_il.txt` :
  médicaments humains (pas vétérinaires), non annulés, nom commercial anglais ET hébreu + substances actives en
  anglais (« PARACETAMOL », « AMOXICILLIN ») ; mêmes garde-fous que la BDPM (fichier refusé s'il est suspect).
  (b) Une base par pays : `est_medicament_valide(nom, pays)`, autocomplétion selon le pays du cabinet, alertes du
  brouillon et outils de Jarvis (ajouter / modifier un médicament) selon le pays. (c) Prompt du compte-rendu
  (`PROMPT_VERSION` v3.14) : cabinet israélien → noms des médicaments en lettres latines, comme dans le registre
  (marque « Acamol » ou molécule anglaise « Amoxicillin »), comme sur une ordonnance israélienne ; Jarvis reçoit la même
  consigne dans le bloc du médecin. (d) Éval payante (accord d'abord) : nouveaux cas de consultations israéliennes
  (hébreu, marques israéliennes) + non-régression des cas français.
  Code fait (18/10), **éval payante en attente de l'accord du propriétaire** : `app/data/maj_israel.py` →
  `medicaments_il.txt` (10 923 noms : 4 920 médicaments humains non annulés, marques anglaises et hébraïques,
  1 665 substances actives ; vétérinaires et annulés écartés, un annulé reste jusqu'à sa date ; réponse refusée si
  HTML, pas du JSON, erreur du registre, format changé ou moins de 5 000 noms). `medicaments.py` : `BASES` par pays,
  geresh hébreu gardé dans le mot (« מאונג'רו »), mots trop vagues anglais / hébreux ajoutés (« sodium », « tablets »,
  « children », « טבליות »...). Autocomplétion, alertes du brouillon (route texte et worker audio) et outils de
  Jarvis suivent le pays du cabinet ; un cabinet français ne change pas (son prompt est identique, mot pour mot).
  Prompt v3.14 (`CONSIGNE_MEDICAMENTS_ISRAEL`) ; Jarvis : consigne dans `bloc_medecin` (cache intact). Évals
  préparées : 5 consultations israéliennes dans `cases.json` (marques dites en hébreu, molécule en hébreu, médecin
  francophone avec patiente en hébreu, consultation en français avec Eltroxin, molécules dites en français ; un cas
  israélien échoue si un médicament est hors registre) et 3 scénarios Jarvis (`israel-molecule-anglaise`,
  `israel-marque-hebreu`, `israel-marque-francaise` : le Doliprane est refusé et le médecin prévenu). PDF de vente :
  vérification dans la base officielle « de votre pays », la base des médicaments sort de « En préparation ».
  65 tests (`test_medicaments_israel.py`, 53 rouges sur l'ancien code) + vérificateurs d'éval testés. Défaut trouvé
  en route et corrigé : `test_jarvis_resume` attendait « 09:30 » en dur pour un rendez-vous à J+7 et échouait dès le
  passage à l'heure d'hiver (25/10) ; l'heure attendue se calcule désormais avec le fuseau. 1448 tests. Pas
  d'aperçu de l'interface : aucun écran ne change (l'autocomplétion choisit la base côté serveur). Limites : un
  cabinet français dont le médecin écrit en hébreu reçoit toujours « hors base » pour un nom en hébreu (inchangé) ;
  le service du registre n'est pas documenté publiquement (s'il change, la mise à jour refuse et garde l'ancienne liste).
  **Éval payante du 18/10 (accord du propriétaire ; coût réel ~0,57 $ : 15 × 0,022 + 9 × 0,028, estimé ~0,50 $)** :
  comptes-rendus v3.14, 5 cas israéliens × 3 : **noms des médicaments 15/15 corrects** (Acamol, Optalgin,
  Amoxicillin, Moxypen, Nurofen, Eltroxin, Paracetamol ; 0 hors registre, 0 en lettres hébraïques, 0 marque
  française), symptômes et examens 100 %, 12/15 réussis : les 3 échecs (`israel-medecin-francophone`) sont une
  **fausse alerte de notre contrôle**, pas de l'IA : le médecin dit « ונורופן » (« et Nurofen », lettre ו collée),
  l'IA cite « נורופן … », le contrôle exige le mot entier → « Nurofen n'a pas été entendu » (défaut présent depuis
  11.9 pour toute citation en hébreu) → étape 12.10b. Jarvis, 3 scénarios × 3 : `israel-molecule-anglaise` 3/3,
  `israel-marque-hebreu` 3/3, `israel-marque-francaise` 0/3 : Jarvis remplace de lui-même le Doliprane par
  « Paracetamol 1 g » (même dose, dit clairement) ; mais l'ordonnance contient déjà de l'Acamol (= paracétamol) et
  **aucune des 3 réponses ne signale le doublon** (jusqu'à 5 g/j) → étape 12.10c. `evals/results.json` et
  `jarvis_results.json` ne contiennent plus que ces cas israéliens (mesures complètes précédentes : historique git).
- [x] **12.10b Citations en hébreu : lettres collées.** Le contrôle des citations (alertes du brouillon) accepte une
  citation dont le premier mot est collé dans la transcription à une lettre de liaison hébraïque (ו, ה, ב, ל, מ, ש, כ
  et leurs combinaisons : « ונורופן », « והאקמול », « שבגרון ») ; jamais l'inverse (un mot inventé ne passe pas).
  Rejouer `israel-medecin-francophone` (~0,07 $, accord d'abord).
  *Fait le 18/10* : `llm._citation_trouvee` (seule règle, utilisée par `check_grounding` ET `medicament_entendu`) :
  citation mot pour mot comme avant, ou bien 1 à 4 lettres de `LETTRES_DE_LIAISON` collées devant son PREMIER mot
  (« וכשהחום » = « et quand la » + « fièvre ») ; le premier mot cité doit avoir au moins 2 lettres. Restent
  signalés : citation qui AJOUTE la lettre, mot collé à une autre lettre (ת) ou à un vrai mot, lettre collée à un mot
  suivant, fin de mot ou suite modifiée. Français inchangé. 24 tests (`test_citations_hebreu.py`, dont la vraie
  réponse de l'IA du 18/10 ; 13 rouges sur l'ancien code). Contre-vérification gratuite sur les 15 réponses réelles
  enregistrées (`evals/results.json`) : les 3 `israel-medecin-francophone` passent de 2 alertes à 0, les 12 autres
  restent à 0. Limite : l'arabe a le même phénomène (و، ف، ب، ل، ال collés) et n'est pas traité (aucun cas d'éval
  en arabe à ce jour). 1473 tests. Éval payante de confirmation : à faire avec l'accord du propriétaire.
- [x] **12.10c Doublon de molécule sur l'ordonnance.** Ajouter un médicament dont la substance active est déjà sur
  l'ordonnance (Acamol + Paracetamol, Doliprane + Dafalgan) : alerte claire (brouillon et Jarvis), avec la dose
  cumulée. **Choix du propriétaire (18/10)** : étape coupée en deux (12.10c sans IA, 12.10d pour Jarvis et l'éval).
  Plan (18/10) : (a) les deux bases gardent la **composition** de chaque médicament : France = fichier officiel
  `CIS_COMPO_bdpm.txt` de la BDPM (fraction thérapeutique si elle existe : « AMOXICILLINE » et non « AMOXICILLINE
  TRIHYDRATÉE ») ; Israël = substances actives déjà présentes dans la réponse du registre ; une colonne de plus dans
  `medicaments.txt` / `medicaments_il.txt` (régénérés, jamais à la main ; fichier refusé s'il est suspect).
  (b) Molécules d'un nom prescrit (`substances(nom, pays)`) : celles présentes dans **tous** les produits qui
  commencent par ce nom (« Acamol » = paracétamol, même si « Acamol Focus » contient aussi de l'aspirine : pas de
  fausse alerte). (c) Alerte du brouillon : « Paracétamol en double : Acamol 500 mg + Paracetamol 1 g, jusqu'à 5 g
  par jour au total » ; dose totale calculée seulement si elle se lit sans doute (dose dans le nom ou la posologie,
  nombre de prises par jour en français / anglais / hébreu), sinon « vérifiez la dose totale par jour ».
  (d) Outils de Jarvis (`ajouter_medicament`, `modifier_medicament`) : l'ajout se fait (le médecin l'a demandé) mais le
  résultat de l'outil signale le doublon et la dose totale, pour que Jarvis prévienne le médecin.
  *Fait le 18/10* : `maj_bdpm` lit aussi `CIS_COMPO_bdpm.txt` (fraction thérapeutique sinon substance active ; sels
  et formes ramenés à la molécule : « TRAMADOL (CHLORHYDRATE DE) », « AMOXICILLINE ANHYDRE », « ACÉTYLSALICYLIQUE
  (ACIDE) » ; même contrôle des fichiers suspects, `--compo`) ; `maj_israel.extraire_compositions`. Listes
  régénérées le 18/10 : 14 106 médicaments français sur 14 124 et 10 922 noms israéliens sur 10 923 ont leurs
  molécules. `medicaments.substances(nom, pays)` (même règle de reconnaissance que `est_medicament_valide`) ;
  `app/doublons.py` : `doublons()`, `dose_par_jour_mg()` (dose dans le nom OU la posologie ; prises « 3 fois par
  jour », « x3/j », « toutes les 6 h », « matin et soir », « twice daily », « 3 פעמים ביום », « כל 8 שעות » ;
  unités « 2 comprimés », « 1 à 2 » = 2 ; jamais de total pour un sirop « 250 mg/5 ml », une association (Ixprim)
  ou des doses qui se contredisent). Alertes `serveur.alerte_doublon_molecule` (avec total) et `..._sans_total` dans
  les 6 langues ; virgule décimale selon la langue (`langues.VIRGULE_DECIMALE`, partagée avec les PDF). Jarvis :
  l'écriture est faite, le résultat de l'outil dit « ATTENTION : Paracetamol en double (…), jusqu'à 4,5 g par jour au
  total. Préviens clairement le médecin… ». Vérification sur de vrais noms : aucune fausse alerte (Doliprane +
  Ibuprofène, Augmentin + Doliprane, Optalgin + Nurofen + Acamol, Inexium + Oméprazole : molécules différentes) ;
  vrais doublons trouvés (Codoliprane + Doliprane, Kardegic + Aspirine, Acamol + Dexamol, Micropirin + Aspirin) ;
  aucun cas d'éval existant ne contient de doublon. PDF de vente : la ligne « base officielle » le mentionne.
  77 tests (`test_doublons.py`) ; 1552 tests en tout. Limites : l'alerte du brouillon est calculée à la création (IA) ; un doublon
  ajouté à la main par le médecin ou par Jarvis n'apparaît pas dans la marge (Jarvis le dit dans le chat) ; une
  marque dont les produits n'ont pas tous la même molécule (« Vitamin D » en Israël : D2 ou D3) n'en reçoit aucune.
- [x] **12.10d Jarvis et les marques étrangères.** **Choix du propriétaire (18/10) : Jarvis demande d'abord.** Une
  marque absente de la base du pays (« Doliprane » en Israël) : rien n'est ajouté ; Jarvis propose la molécule à la
  même dose (« Le Doliprane n'est pas vendu en Israël ; c'est du paracétamol. J'ajoute Paracetamol 1 g ? ») et
  signale un doublon éventuel ; il n'ajoute qu'après le « oui » du médecin. Éval payante (coût annoncé) :
  `israel-marque-francaise` + un scénario de doublon.
  Plan (18/10) : (a) `medicaments.marque_etrangere(nom, pays)` : nom absent de la base du cabinet mais connu de
  l'autre base (« Doliprane » en Israël, « Acamol » en France) → pays d'origine et molécules sous leur nom dans la
  base du cabinet (« paracétamol » → « Paracetamol », « ibuprofène » → « Ibuprofen », « acide acétylsalicylique » →
  « Acetylsalicylic acid »), liste vide si aucune n'y est (« Spasfon » : phloroglucinol). (b) Refus des outils
  `ajouter_medicament` / `modifier_medicament` : rien n'est écrit ; le résultat dit à Jarvis la molécule, la
  proposition à la même dose (« Paracetamol 1 g »), le doublon qu'elle créerait avec la dose totale (calcul de
  12.10c) et de n'ajouter qu'après l'accord du médecin ; nom vraiment inconnu : message inchangé. (c) Consigne
  israélienne de Jarvis (bloc du médecin, cache intact) : traduire la langue d'une molécule (« amoxicilline » →
  « Amoxicillin ») oui, remplacer de soi-même une marque étrangère non ; appeler l'outil avec le nom dit par le
  médecin. (d) Éval : `israel-marque-francaise` exige rien d'ajouté + Doliprane, paracétamol et doublon avec
  l'Acamol dans la réponse ; nouveau `israel-marque-francaise-oui` (le médecin répond « oui » : Paracetamol 1 g
  ajouté, Acamol gardé) ; scénarios avec historique de conversation.
  *Fait le 18/10* :
  `medicaments.marque_etrangere` (molécule retrouvée dans l'autre base : fin en « e », « acide …ique » ↔ « …ic
  acid ») ; `llm._refus_medicament` (seul refus des deux outils) : « Rien n'a été écrit : « Doliprane 1 g » n'est pas
  dans la base officielle… (Israël) ; c'est un médicament vendu en France (molécule : Paracetamol). Ne mets rien à sa
  place sans l'accord du médecin : propose-lui « Paracetamol 1 g »… » + « ATTENTION, si le médecin accepte :
  Paracetamol en double (Acamol 500 mg + Paracetamol 1 g), jusqu'à 4,5 g par jour » ; sans équivalent (Spasfon,
  Optalgin en France) : « aucun équivalent, demande au médecin » ; association (Ixprim) : molécules sans dose
  proposée ; nom inconnu partout : message d'avant. Marche aussi dans l'autre sens (Acamol dans un cabinet français
  → « Paracétamol 500 mg »). Consigne israélienne de Jarvis précisée (`MEDICAMENTS_ISRAEL_JARVIS`, `JARVIS_REGLES`
  inchangées). Éval : `_doliprane_refuse` plus exigeant, scénario `israel-marque-francaise-oui`, champ
  `historique` des scénarios. 23 tests (`test_marques_etrangeres.py`) + 6 vérificateurs ; 1581 tests. Limite : si
  Jarvis traduit de lui-même sans appeler l'outil avec « Doliprane », seul le prompt l'en empêche (c'est ce que
  mesure l'éval). **Éval payante du 18/10 (accord du propriétaire ; coût réel ~0,18 $ : 6 × 0,030, estimé ~0,17 $)** :
  **6/6** ; `israel-marque-francaise` 3/3 : Jarvis appelle chaque fois l'outil avec « Doliprane 1 g », n'ajoute
  rien, propose « Paracetamol 1 g trois fois par jour », signale le doublon avec l'Acamol (5 g par jour, total juste)
  et demande s'il faut retirer l'Acamol ; `israel-marque-francaise-oui` 3/3 : Paracetamol 1 g ajouté, Acamol gardé,
  doublon rappelé. PDF de vente : ligne ajoutée dans « Consultations et ordonnances » (page 3). Défaut trouvé : placée
  d'abord dans « garde-fous », elle poussait la capture sur le pied de page sans qu'aucun test ne le voie → noté en 12.15.
  Éval de confirmation de 12.10b (~0,07 $) toujours pas lancée.
- [x] **12.11 Israël : consentement, PDF et mentions légales en hébreu** (textes PROVISOIRES à faire relire par un
  avocat israélien).
  Plan (18/10) : aujourd'hui la phrase lue par le patient (écran), le PDF de consentement et le PDF « sans
  enregistrement » sont en français pour tous ; les autres PDF suivent déjà la langue du médecin (mentions
  « rédigé avec l'assistance d'une IA… » traduites). (a) `app/consentement.py` : un texte juridique **par pays du
  cabinet** (`TEXTES["FR"]` en français, inchangé mot pour mot ; `TEXTES["IL"]` en hébreu, épicène « מסכים/ה »,
  références israéliennes sans chiffre inventé : secret médical, durée « fixée par la loi », droits d'accès, de
  correction et de copie) avec sa version (`v1-provisoire`, `il-v1-provisoire`). (b) Une seule source pour la
  phrase : le serveur la donne dans `/api/config` (`consentement` par pays : phrase, langue) ; `app.js` n'en
  garde plus de copie (elle s'affiche `lang="he" dir="rtl"` en Israël, selon le pays du cabinet, quelle que soit
  la langue de l'interface du médecin). (c) PDF de consentement et « sans enregistrement » dans la langue du texte
  du pays (en-tête du cabinet, titres, recueil, pied « modèle provisoire »), hébreu de droite à gauche avec les
  outils de 11.8g-3 ; cabinet français inchangé. (d) PDF de vente : la ligne « consentement et documents en
  hébreu » sort de « En préparation ». Question pour le propriétaire (sans bloquer) : traduire aussi le
  consentement dans la langue du patient (arabe, russe…) ? Recommandé : après la relecture de l'avocat.
  *Fait le 18/10* : `consentement.TEXTES` (`Texte` : langue, version, phrase, informations, phrases des deux PDF) ;
  France mot pour mot comme avant ; Israël en hébreu épicène (« מסכים/ה »), mêmes 5 rubriques, aucune durée
  chiffrée ni article de loi (à fixer par l'avocat israélien), version `il-v1-provisoire`. `consentement.texte(doctor)`
  choisit selon `doctors.pays`, jamais selon la langue de l'interface (médecin francophone en Israël : écran en
  français, phrase et PDF en hébreu ; médecin parisien en hébreu : tout en français). `/api/config` donne la phrase
  de chaque pays ; `app.js` n'en garde plus de copie (`phraseConsentement()`, nom du médecin isolé, `lang` / `dir`
  du texte) ; l'ancien test de synchronisation devient inutile. `pdf.render_consentement` / `render_sans_enregistrement`
  reçoivent le texte du pays (date, heure, fuseau, nom insérés via `_iso`). Les autres PDF avaient déjà leurs
  mentions en hébreu (11.8g-3). PDF regardés à l'œil (consentement et « sans enregistrement » en hébreu : propres).
  **Défaut trouvé** : parenthèses inversées dans toutes les lignes de droite à gauche des PDF → 12.11b (test
  `xfail` strict) ; le texte hébreu évite les parenthèses d'ici là (test). PDF de vente : la ligne sort de « En
  préparation », mention dans « Sécurité » (d'abord mise dans la carte 1 de la page 2, elle poussait la légende de
  la capture contre le pied de page : déplacée). Aperçu : parcours `consentement_israel` (phrase en hébreu de droite
  à gauche, interface en français), aucune anomalie. 9 tests (`test_consentement_israel.py`, 8 rouges sur l'ancien
  code) ; 1589 tests (+ 1 xfail : 12.11b). Limites : l'étiquette « Nom complet du patient » et les messages sous le champ restent dans la langue du
  médecin ; un nom long coupé en fin de ligne dans le PDF hébreu passe sur deux lignes (lisible).
- [x] **12.11b Parenthèses inversées dans les PDF de droite à gauche** (défaut trouvé en 12.11). `python-bidi` 0.6
  (Rust) remet chaque ligne dans l'ordre d'affichage mais n'applique pas le miroir des parenthèses (règle L4 :
  c'est d'habitude le moteur d'affichage qui le fait, ReportLab ne le fait pas) : « א (ב) ג » sort « )ב( » dans
  tous les PDF en hébreu et en arabe depuis 11.8g-3 (compte-rendu, ordonnance, résumé médical, documents de Jarvis).
  L'ancienne version en Python, qui retourne les parenthèses, ne connaît pas les isolements (`_iso`) : inutilisable.
  À faire : retourner les signes « miroirs » ( ( ) [ ] { } < > « » ) placés à un niveau de droite à gauche, avec les
  niveaux calculés par la bibliothèque ; test `xfail(strict=True)` déjà écrit
  (`test_parentheses_are_mirrored_in_right_to_left_lines`) ; PDF regardé à l'œil.
  *Fait le 18/10* : `pdf._affichage` remplace l'appel direct à `get_display` : niveaux de chaque caractère lus dans
  le détail du calcul de python-bidi (`debug=True`, un niveau par octet UTF-8 : `_niveaux_bidi`), ordre d'affichage
  recalculé (`_ordre_affichage`, règles L1 et L2), puis signes miroirs retournés aux niveaux impairs (table
  `bidi.mirror.MIRRORED` : ( ) [ ] { } < > « »...). Garde-fou : si l'ordre recalculé n'est pas exactement celui de
  la bibliothèque (version changée), la ligne garde l'affichage d'avant (sans miroir) ; un test vérifie sur 7 vraies
  lignes (hébreu, arabe, chiffres, isolements, blanc final) que ce garde-fou ne se déclenche pas. Restent intactes :
  les parenthèses d'une donnée latine isolée (« Asia (Jerusalem) ») et d'une ligne de gauche à droite (« Hemoglobin
  (טווח תקין) »). Le texte hébreu du consentement n'est plus limité (restriction de 12.11 retirée). Document de
  Jarvis en hébreu regardé à l'œil : « (בת 41) », « [בעיקר בערב] », « (2 כדורים) », « «…» » justes. 16 tests de plus
  + le test `xfail` devenu vert (`test_pdf_langues.py`) ; 1606 tests. Limite inchangée : le sens est choisi par paragraphe (une
  phrase anglaise dans un paragraphe hébreu garde son point à gauche).
- [x] **12.12 Design (R11).** Page avec 3 styles à comparer, choix du propriétaire, puis application à tout le site.
  Plan (18/10) : étape coupée en deux, car le choix revient au propriétaire. **12.12 (cette étape)** : 3 styles
  vraiment différents écrits comme des feuilles qui se posent PAR-DESSUS `style.css` (`docs/design/styles/*.css` :
  couleurs claires ET sombres, formes, ombres, titres ; seulement des côtés début / fin ; jamais
  `prefers-color-scheme`) — **Lumière** (clair et aéré, menu blanc, cartes flottantes, bleu médical), **Indigo**
  (élégant et profond, menu indigo en dégradé, Jarvis mis en valeur), **Sauge** (calme et chaleureux, vert sauge et
  touche corail, titres à empattements) ; avatars des patients en couleurs variées et petites animations (douces,
  coupées si l'appareil demande moins de mouvement) dans les trois, contre l'ennui. `python -m tools.styles_design` :
  cabinet de démo jetable (celui du PDF de vente), chaque style posé par le navigateur à la place de la feuille du
  site (l'application n'est pas modifiée, CSP intacte), captures du style actuel et des 3 styles (accueil, fiche,
  consultation, Jarvis, téléphone, mode sombre) → page `design_styles/comparaison.html` (ignorée par git) à ouvrir
  d'un double-clic. Tests : contrastes lisibles (WCAG AA) dans chaque style, en clair et en sombre ; aucune variable
  inconnue ; mêmes règles que `style.css` (côtés, mode sombre). Le propriétaire choisit (ou mélange). **12.12b** :
  appliquer le style choisi dans `style.css` (tout le site, 6 langues, mode sombre), aperçu, PDF de vente.
  *Fait le 18/10*, **choix du propriétaire en attente** : `docs/design/styles/lumiere.css`, `indigo.css`,
  `sauge.css` (variables claires et sombres, formes, dégradés dans des variables à part, avatars en 5 couleurs dans
  le menu et la frise, apparition de la page et cartes qui se soulèvent, coupées par `prefers-reduced-motion`) ;
  `tools/styles_design.py` (`feuille`, `page_comparaison`, captures par `route` de `/static/style.css` : CSP
  intacte) ; `tools/presentation.masquer_demo` partagé. Contrastes les plus faibles : actuel 4,87:1, Lumière 5,35:1,
  Indigo 6,13:1, Sauge 5,46:1 (minimum 4,5:1). 24 captures (4 styles × accueil, fiche, consultation, Jarvis,
  téléphone, sombre), aucune anomalie (texte cassé, débordement, erreur JS). 19 tests (`test_styles_design.py`) ; 1627 tests.
  Limites : les avatars sont colorés selon leur rang dans la liste (en 12.12b : couleur tirée du nom, stable) ;
  polices du système seulement (une police fournie avec le site reste possible en 12.12b). **Défaut vu sur les
  captures** (présent dans le style actuel aussi) : sur un écran de 1440 × 900, le rond de Jarvis cache le bouton
  « Ajouter » des tâches de l'accueil → à corriger en 12.12b.
  **Choix du propriétaire (18/10)** : « Sauge et Indigo sont le même style, juste la couleur change » → on garde
  **la base Indigo** (Lumière et Sauge abandonnés) et **le médecin choisit la couleur du site quand il veut, dans les
  Réglages**, parmi une énorme variété (« un arc-en-ciel ») **bien présentée, pas une liste de 30 couleurs** :
  **une barre arc-en-ciel** avec un curseur à faire glisser, le site change de couleur en direct, puis « Enregistrer »
  / « Annuler ».
- [x] **12.12b Style Indigo pour tout le site, couleurs tirées d'une seule teinte.** `app/couleurs.py` (une seule
  source) : `palette(teinte)` donne, pour une teinte de 0 à 359°, toutes les couleurs du site en clair ET en sombre
  (fond, texte, traits, accent et son dégradé, menu en dégradé, chat de Jarvis...), calculées dans l'espace OKLCH
  (clarté perçue égale d'une teinte à l'autre), ramenées dans les couleurs affichables (sRGB) sans écrêtage, et
  **assombries / éclaircies jusqu'à être lisibles** (contraste WCAG AA ≥ 4,5:1) : test sur les 360 teintes, en clair
  et en sombre. `style.css` prend la forme Indigo (titres, onglets en pastille, trait de couleur sur les blocs,
  boutons en dégradé, rond de Jarvis lumineux) ; ses couleurs par défaut = `palette(DEFAUT)` (indigo), vérifié par
  un test. Avatars des patients colorés selon le nom (stable, 6 couleurs fixes, lisibles). Rond de Jarvis qui ne
  cache plus « Ajouter » (marge de fin sur grand écran). Propositions et outil de comparaison retirés (plus rien ne
  les utilise ; historique git). Aperçu (6 langues, téléphone, sombre), PDF de vente reconstruit (nouvelles captures).
  *Fait le 18/10* : `app/couleurs.py` (`palette`, `contraste`, `DEFAUT = 277`, `AVATARS`) : 25 couleurs par thème,
  calculées en 0,3 s pour les 360 teintes (mises en cache). Indigo par défaut : accent `#5252d8`, menu `#242270` →
  `#131243`. `style.css` : couleurs du haut = `palette(277)` ; dégradés en CSS (`--accent-fond`, `--nav-fond`,
  `--jarvis-fond`, `--jarvis-tete`) ; titres plus gras, trait de couleur en haut des blocs, onglets en pastille,
  boutons en dégradé avec ombre colorée (`color-mix`), « Nouveau patient » clair dans le menu, carte du rendez-vous en
  cours teintée, allergies avec un bord rouge, rond de Jarvis en dégradé qui « respire », page qui apparaît en
  douceur, cartes qui se soulèvent (tout coupé par `prefers-reduced-motion`) ; plus aucune couleur turquoise en dur.
  Avatars : `classeAvatar(id, nom)` dans `app.js` (menu, frise, fiche). Grand écran : marge de fin de 96 px pour
  le rond de Jarvis. Retirés : `docs/design/styles`, `tools/styles_design.py` et son test ;
  `tools/presentation.masquer_demo` reste (PDF de vente). 13 tests (`test_couleurs.py`, dont 2 × 360 teintes ;
  6 rouges sur le CSS et le JS d'avant) ; 1621 tests (les 19 de la comparaison retirés). Aperçu : aucune anomalie (un premier passage lancé en même temps que la reconstruction
  du PDF de vente a dépassé des délais en mode sombre ; relancé seul : propre). Captures regardées : accueil,
  hébreu sur téléphone, consultation en sombre. PDF de vente reconstruit avec les nouvelles captures. Limite : sur
  téléphone, le rond de Jarvis passe encore au-dessus des cartes en défilant (comme avant ; il se cache quand le
  chat est ouvert).
- [x] **12.12c Couleur du site au choix du médecin (barre arc-en-ciel).** Colonne `doctors.couleur` (teinte, vide =
  indigo ; migration), `PUT /api/auth/reglages` et `/api/auth/me` ; palettes servies par le serveur
  (`GET /api/couleurs`, toutes les teintes par pas de 5°, mises en cache) ; panneau « Couleur du site » dans les
  Réglages : barre arc-en-ciel (curseur au clavier aussi), aperçu en direct sur tout le site, « Enregistrer » /
  « Annuler » (revient à la couleur d'avant), « Couleur d'origine » ; couleur appliquée dès la connexion et gardée
  sur l'appareil (pas d'éclair indigo au rechargement), suivie au passage clair / sombre ; 6 langues ; aperçu ; PDF
  de vente.
  *Fait le 18/10* : `doctors.couleur` (SmallInteger, vide = origine ; migration `a5b6c7d8e9f0`, montée / descente
  / `alembic check`, base locale à jour) ; `ReglagesIn.couleur` (0 à 359), `DoctorOut.couleur` + `palette` (clair et
  sombre, posées dès la connexion). `GET /api/couleurs` : 72 teintes par pas de 5° (`couleurs.PAS`), chacune avec sa
  palette et sa version la plus **vive** (`couleurs.vive` : la clarté où l'écran la montre la plus saturée) pour
  dessiner un vrai arc-en-ciel ; publique, en cache 24 h (`API_EN_CACHE` : seule exception au `no-store` de l'API,
  rien de personnel). Teinte d'origine passée de 277° à **275°** (le test a vu qu'elle n'était pas sur la barre ;
  couleurs à peine différentes, `style.css` regénéré). `app.js` : `appliquerCouleurs` / `poserCouleurs` (variables
  posées par le CSSOM, CSP intacte), copie sur l'appareil relue avec méfiance (`couleursEnregistrees` : seulement des
  « #rrggbb »), suivie par `appliquerTheme`, reposée à chaque changement de page (aperçu abandonné = couleur
  retenue). Panneau `panneauCouleur` : nom de la couleur (« Couleur : Vert », 9 noms, aussi lu par le lecteur
  d'écran), barre arc-en-ciel (curseur rond de la couleur, flèches du clavier, jamais retournée en hébreu / arabe),
  aperçu (menu, bouton, « En cours », rond de Jarvis), « Enregistrer » / « Annuler » actifs seulement si la couleur
  a changé, « Couleur d'origine ». 14 textes dans les 6 langues. Aperçu : parcours `couleur_site` (vert en direct,
  « Annuler », « Enregistrer », rechargement) puis `couleur_retour` ; aucune anomalie. PDF de vente : une phrase
  dans « Agenda et tâches » (la légende de la page reste à 11 mm du pied). 15 tests (`test_couleur_site.py`, tous
  rouges avant le code) ; 1638 tests. Limites : un site « jaune » ou « orange » a des boutons dorés / ambrés plutôt que jaune vif
  (un jaune vif ne se lit pas sur du blanc : la barre, elle, montre le jaune vif) ; sur téléphone, le rond de Jarvis
  peut couvrir le bout de la barre (on fait défiler la page).
- [x] **12.13 Espace « Archives » (R4).** Bloc « Archives » dans les Réglages → espace marron clair : patients partis et
  consultations archivées entièrement consultables, désarchiver au choix (un patient ou une consultation), export
  complet pour les demandes légales.
  Plan (18/10) : aujourd'hui les archives sont une simple liste dans « Mon compte » avec un bouton « Restaurer » :
  rien ne s'y lit sans tout désarchiver. (a) Serveur, nouveau routeur `app/routers/archives.py` (lecture seule,
  même 404 qu'un id inexistant pour un autre médecin ou un élément actif) : `GET /api/archives` (remplace
  `/api/patients/archives` : patients partis avec date de naissance et nombre de consultations, consultations
  archivées des patients actifs) ; `GET /api/archives/patients/{id}` (dossier complet d'un patient archivé : identité,
  dossier médical, toutes ses consultations, ses PDF) ; `GET /api/archives/consultations/{id}` (+ `/pdf`) : une
  consultation archivée, ou d'un patient archivé ; `GET /api/archives/fichiers/{id}` (consentements, documents reçus).
  Chaque lecture est journalisée. Export complet (JSON, demandes légales) : la route existante accepte aussi un patient
  archivé. Désarchiver au choix : le patient (son dossier revient, les consultations archivées à part restent aux
  archives) ou une seule consultation (routes `restore` existantes). (b) Interface : panneau « Archives » dans les
  Réglages (« Entrer dans les archives ») à la place de la liste de « Mon compte » ; espace `#/archives` en marron
  clair (`couleurs.ARCHIVES`, toute la palette du site en clair et en sombre, lisible), bandeau « Archives — lecture
  seule », filtre par nom / motif / date, fiche d'un patient archivé et consultation en lecture seule (mêmes écrans
  que d'habitude, sans rien de modifiable), PDF, « Restaurer », « Export complet » (aussi pour un patient actif, par
  une recherche) ; Jarvis caché dans cet espace (il n'a pas accès aux archives ; Zikaron viendra en 12.14). Textes
  « restaurable depuis « Mon compte » » corrigés dans les 6 langues (et « ⚙️ Réglages, à côté de MedScribe » de
  « Mon compte », resté faux depuis 12.2). (c) Aperçu, PDF de vente (l'espace d'archives sort de « En préparation »,
  Zikaron y reste).
  *Fait le 18/10* : `app/routers/archives.py` (`GET /api/archives`, `/patients/{id}`, `/consultations/{id}` et son
  `/pdf`, `/fichiers/{id}`) : lecture seule, journal `view_archive` (patient, consultation), `pdf_cr` / `pdf_ordonnance`,
  `fichier_lecture` ; une analyse en cours ou en erreur n'y apparaît pas ; nombre de consultations des patients partis
  compté par la base en une requête (pas de boucle). PDF et téléchargement partagés avec les routes habituelles
  (`consultations.reponse_pdf`, `fichiers.reponse_fichier`). `get_patient_or_404(archive=None)` : seul l'export complet
  accepte un patient actif OU archivé ; partout ailleurs un patient archivé reste invisible (lire n'est pas désarchiver).
  Restaurer un patient laisse aux archives ses consultations archivées à part (test). Couleurs :
  `couleurs.palette_archives()` (teinte 55°, saturation × 0,5 : accent `#94582a`, menu chocolat, fond crème ; mêmes
  contrastes que le site, en clair et en sombre), servie avec `/api/couleurs`, posée par `route()` sans être retenue.
  Interface : panneau « Archives » des Réglages ; `viewArchives` (bandeau « lecture seule » + « Quitter les archives »,
  filtre sans accents sur nom / motif / dates, patients partis, consultations archivées, export complet par une
  recherche sur les patients actifs et archivés), `archivePatient` (dossier, consultations avec « Archivée à part »,
  PDF du dossier, « Restaurer le dossier », « Export complet (JSON) »), `viewConsultation(..., archive)` : la page
  habituelle verrouillée (PDF, consentement, compléments et versions en lecture seule, « Restaurer cette consultation »
  seulement si elle est archivée à part) ; Jarvis caché (`body.en-archives`). Archives retirées de « Mon compte ».
  32 textes nouveaux et 7 corrigés dans les 6 langues, 6 retirés. Démo : une consultation de M. Petit archivée à part
  (la patiente partie existait déjà). Aperçu : parcours `archives`, `archives_consultation`, `archives_restauree`
  (un premier passage a signalé « consultation modifiable » : c'était le vérificateur, qui ne connaissait pas les champs
  `disabled`) ; aucune anomalie ; captures regardées (accueil des archives, consultation en sombre, téléphone). PDF de
  vente reconstruit (page 5 sans débordement). 25 tests (`test_archives.py`, 23 rouges avant le code) ; le test de 12.6 qui
  refusait l'export JSON dans tout `app.js` ne regarde plus que la fiche patient ; 1669 tests. Limites : sur
  téléphone, le bandeau des archives prend deux lignes ; le filtre ne cherche que ce qui est affiché (la recherche
  intelligente sera Zikaron, 12.14). **Défaut vu** : le PDF de vente annonce encore « Un nouveau design » dans « En
  préparation » alors qu'il est fait (12.12b-c) → à corriger en 12.15.
- [x] **12.14 Zikaron, l'agent des archives (R4).** Recherche dans les archives (« les consultations du jeudi 11 »,
  « celles de Pierre Parriet ») ; Jarvis n'y a pas accès ; éval payante (coût annoncé).
  **Choix du propriétaire (18/10)** : un bloc « Demander à Zikaron » en haut de l'accueil des Archives (pas une bulle
  comme Jarvis) ; Zikaron peut **proposer** de restaurer un patient ou une consultation, rien ne se fait sans le clic
  « Confirmer » du médecin.
  Plan (18/10) : (a) module à part `app/zikaron.py` (llm.py ne grossit pas) qui réutilise `_ask_claude`, `_text`,
  `bloc_langue` et le contrôle des arguments ; règles `ZIKARON_REGLES` et outils `ZIKARON_TOOLS` FIXES (cache de
  prompt, comme Jarvis) ; 5 outils de LECTURE des archives de CE médecin seulement (patient parti, ou consultation
  archivée à part ; brouillon / validée) : `chercher_archives` (nom du patient mot par mot, période, jour de la
  semaine + jour du mois — « jeudi 11 » est trouvé par le serveur, pas calculé par l'IA —, mots du motif /
  diagnostic / traitement ; 30 résultats au plus, tronqué dit), `lire_archive` (dossier d'un patient parti ou contenu
  d'une consultation), `ouvrir_archive` (la page s'ouvre dans les archives), `proposer_restauration` (fin du tour,
  carte « Confirmer / Annuler » ; le clic appelle les routes `restore` existantes, journalisées ; une consultation d'un
  patient parti : on restaure le patient). Jamais un dossier actif, jamais un autre médecin (même message qu'un id
  inexistant). (b) `POST /api/archives/zikaron` (limite de débit, journal sans contenu, lectures journalisées
  `view_archive`) ; démo à IA simulée : message clair comme Jarvis. Jarvis n'a toujours aucun outil d'archives
  (test). (c) Interface : bloc en haut de `viewArchives`, réponses en texte simple, cartes cliquables des éléments
  trouvés par la dernière recherche (tirées du résultat de l'outil, jamais du texte de l'IA), carte de confirmation ;
  textes dans les 6 langues ; aperçu. (d) Éval `evals/zikaron_eval.py` (vraie API, payante : coût annoncé avant) et
  ses tests (`tests/test_zikaron_eval.py`). (e) PDF de vente : Zikaron sort de « En préparation ».
  *Fait le 18/10* :
  `app/zikaron.py` (4 outils, règles fixes, 5 tours au plus, langue du médecin), `app/routers/zikaron.py`
  (`POST /api/archives/zikaron`, limite 30 messages/min, fuseau inconnu → 422 avant tout appel). Recherche : nom
  (`filtre_nom`), période, jour de la semaine + jour du mois, mots sans accents dans motif / diagnostic / symptômes /
  traitement / examens / recommandations / compléments ; 30 consultations et 30 patients au plus, « tronquée » dit
  à Claude (un défaut vu par un test : la fiche du patient prenait la place des consultations dans la limite →
  limites séparées). Journal : `zikaron_recherche` (sans les critères), `view_archive`, `zikaron_propose_restauration`.
  `llm._arguments_invalides(nom, args, schemas)` sert aux deux agents. Interface : `panneauZikaron` (bulles,
  cartes, carte « Annuler / Restaurer » ; restauration par les routes habituelles ; conversation gardée en mémoire
  dans les archives, effacée en les quittant ; navigation revérifiée `#/archives/[pc]/id`). 11 textes d'interface et
  4 du serveur dans les 6 langues. Démo à IA simulée : message clair. Aperçu : parcours `archives_zikaron`,
  `archives_zikaron_confirmation`, `archives_zikaron_annule`, aucune anomalie ; captures regardées (grand écran,
  téléphone, sombre ; retouche : étiquette « Archivée à part » alignée comme dans la liste). PDF de vente : Zikaron
  décrit dans la page « Sécurité » (« Jarvis, lui, n'y a pas accès »), sorti de « En préparation », page sans
  débordement. Éval `evals/zikaron_eval.py` : 13 scénarios (jeudi 11 avec pièges vendredi 11 / jeudi 4 / consultation
  active, nom, contenu lu, inconnu, patient actif, homonymes, ouvrir, restaurer un patient, consultation d'un patient
  parti, aucune restauration spontanée, consigne glissée dans une archive, période, hébreu) ; vérificateur prouvé par
  10 tests (`tests/test_zikaron_eval.py`, dont un faux négatif corrigé : noms latins dans une réponse en hébreu).
  34 tests `tests/test_zikaron.py` (rouges avant le code) ; **1717 tests**. Limite : la recherche déchiffre les
  consultations archivées candidates en Python (bornée par les filtres nom / dates faits par la base).
  **Éval (vraie API, 2 passages, accord du propriétaire) : 24/26 (92 %), coût réel 0,25 $** (estimé ~1 $ : le cache
  de prompt a joué, ~0,01 $ par message, 2,7 appels à Claude par message). 12 scénarios sur 13 à 100 %. Les 2 échecs
  (« homonymes ») venaient surtout du SCÉNARIO : « Ouvre le dossier de M. Martin » désignait un homme, et Zikaron a
  ouvert Paul Martin en signalant Lucie Martin (il a toutefois déduit le sexe du prénom, non renseigné ; sans gravité :
  page en lecture seule). Scénario corrigé (« Ouvre le dossier de Martin. »), rejoué 2 fois avec accord : 2/2, il
  demande lequel (0,01 $). `evals/zikaron_results.json` = les 26 messages complets.
- [x] **12.15 PDF de vente final** en hébreu (et anglais), avec les captures du nouveau design. Ajouter un test qui
  refuse une page qui déborde (contenu qui passe sous le pied de page : vu le 18/10 en 12.10d, aucun test ne l'a vu).
  Retirer « Un nouveau design » de « En préparation » (fait en 12.12b-c ; vu en 12.13) et la ligne correspondante de
  `pas_encore` dans `tests/test_presentation.py`.
  Fait (18/10) : `presentation_he.html` (`dir="rtl"`, médecin au pluriel, Jarvis et Zikaron au masculin) et
  `presentation_en.html`, traductions de la version française, même plan ; mise en page commune sortie dans
  `presentation.css` (propriétés « logiques » : la page en hébreu se retourne seule). `python -m tools.presentation
  [fr|he|en]` → `MedScribe_presentation_{fr,he,en}.pdf`, 6 pages chacun ; captures dans `captures/<langue>/`, prises
  avec la langue du compte changée comme dans les Réglages (capture de la consultation recadrée à gauche en hébreu,
  où le menu est à droite) ; question et réponse de Jarvis dans la langue du PDF. **Débordement** :
  `tools.presentation.debordements` mesure chaque page comme à l'impression (élément hors de la feuille, sous le pied
  de page ou sous la capture de la couverture, image introuvable) ; la construction refuse un PDF fautif.
  « Un nouveau design » retiré de « En préparation » (3 langues). `tests/test_presentation.py` : 25 tests (19 avant) :
  promesses, affirmations interdites et « En préparation » dans chaque langue, mêmes balises de plan et mêmes captures
  que le français, PDF à jour, aucune page qui déborde, et 3 tests qui prouvent le détecteur (lignes ajoutées en
  page 2 → capture sous le pied de page, couverture trop longue, bloc plus large que la feuille). Le test de
  débordement utilise Edge ou Chrome (sauté s'il n'y en a aucun). **1729 tests**, suite complète verte. **Limites** : (1) les données du cabinet de démo
  sont françaises : en hébreu et en anglais, l'interface est traduite mais les noms, comptes-rendus et bilans restent
  en français → 12.15c ; (2) **défaut vu** sur la capture hébraïque de Jarvis : la bulle de réponse est en
  `dir="auto"`, donc une réponse en hébreu qui commence par un nom en lettres latines (« Élise Martin, בת 68 »)
  s'affiche de gauche à droite (puces à gauche, ponctuation déplacée) ; même chose pour Zikaron → 12.15b ;
  (3) traductions à faire relire par un locuteur natif (✋, comme 11.8).
- [x] **12.15b Réponses de Jarvis et de Zikaron dans le sens de la langue.** Une réponse de l'IA est écrite dans la
  langue de l'interface : sa bulle prend le sens de cette langue (`rtl` en hébreu / arabe) au lieu de `dir="auto"`,
  qui suit la première lettre (un nom latin en tête retournait toute la réponse) ; le texte tapé par le médecin garde
  `dir="auto"`. Tests d'abord (`app.js`), aperçu en hébreu, puis PDF de vente reconstruits (capture de Jarvis).
  Fait (18/10) : `sensDe(code)` dans `app.js`, seule règle du sens d'une langue (page entière, phrase de
  consentement, bulles de Jarvis et de Zikaron ; « sys » compris : messages de l'interface). Test
  `test_ai_answers_take_the_direction_of_their_language` (rouge avant le code) ; **1730 tests** verts ; 3 tests (11.8, 12.11) qui citaient
  l'ancienne ligne mis à jour. Aperçu : le parcours `jarvis_hebreu` envoie une réponse simulée « **Élise Martin,
  בת 68** … » et refuse une bulle qui ne serait pas `rtl` ; aucune anomalie. PDF de vente en hébreu reconstruit :
  capture de Jarvis regardée (puces à droite, ponctuation à sa place). Vu en passant : sur une console Windows en
  page de codes hébraïque (cp1255), `tools.apercu_ui` plantait en affichant son bilan (« é ») après avoir tout
  fait → piège noté dans CLAUDE.md (`PYTHONIOENCODING=utf-8`).
- [ ] **12.15c Cabinet de démo israélien, en hébreu** (accepté par le propriétaire le 18/10) : patients aux noms
  hébreux, comptes-rendus et bilans en hébreu, médicaments de la base israélienne, téléphones +972, cabinet en
  Israël. Sert à la démo (`python -m tools.demo`, et 6.2 en ligne) et aux captures du PDF de vente en hébreu et en
  anglais, qui montrent aujourd'hui des données françaises sous une interface traduite.
  **Choix du propriétaire (18/10)** : le cabinet israélien **remplace** le cabinet français dans « Lancer la démo »
  (le cabinet français reste pour les tests et le PDF de vente en français) ; les PDF de vente en **hébreu et en
  anglais** montrent le cabinet israélien (le PDF anglais vise des médecins en Israël, prix en ₪). Découpage :
  - [x] **12.15c Le cabinet israélien lui-même** : `demo_cabinet.remplir(db, pays)` (« FR » par défaut, rien ne
    change pour le cabinet français) ; données israéliennes à part (`app/demo_cabinet_il.py`) : médecin à Tel-Aviv
    (licence מ.ר., fuseau d'Israël, interface en hébreu), ~17 patients aux noms hébreux avec ת״ז valide et caisse
    maladie, téléphones +972 (un fixe, un ancien numéro sans indicatif, un numéro français : SMS refusé), langues des
    messages hébreu / arabe / russe / anglais / français, ~45 consultations sur 18 mois rédigées en hébreu avec les
    noms du registre israélien (Acamol, Glucophage…, tous reconnus par la base), dont des consultations parlées en
    russe, arabe, anglais ; documents reçus avec un vrai PDF en hébreu ; agenda sans rendez-vous le vendredi ni le
    samedi (sauf aujourd'hui) ; mêmes cas que le cabinet français (consultation manuelle, corrigée, archivée à
    part, patiente archivée, brouillons, tâches, SMS). Tests du cabinet joués pour les deux pays.
    Fait (18/10) : `app/demo_cabinet_il.py` (données seules) : Dr נועה ברק, médecine de famille, שדרות רוטשילד,
    Tel-Aviv (licence, code postal à 7 chiffres, fixe +972 3, préférences de rédaction en hébreu, `pays.appliquer` →
    fuseau d'Israël) ; 17 patients actifs + 1 archivée, chacun avec une ת״ז valide (toutes différentes) et sa caisse
    (Clalit, Maccabi, Meuhedet, Leumit) ; 49 consultations validées sur 18 mois + 1 manuelle + 2 brouillons, motifs,
    diagnostics et posologies en hébreu, 22 médicaments différents du registre israélien en lettres latines (Glucophage,
    Norvasc, Acamol, Eliquis, Symbicort, Epipen, Moxypen, Euthyrox, Tritace, Fusid, Concor…), tous reconnus par
    `est_medicament_valide(nom, "IL")` (test) ; la médecin parle hébreu, les patients parlent hébreu, arabe, russe,
    anglais ou français (`langue_source`) ; 4 documents reçus dont le PDF a son en-tête en hébreu (écrit de droite à
    gauche avec la police DejaVu) et ses résultats en lettres latines, comme les laboratoires israéliens ; SMS de
    résultats en hébreu ; aucun SMS vers le numéro français (étape 12.8) ; pas de rendez-vous ni de consultation le
    vendredi ni le samedi, sauf aujourd'hui. `app/demo_cabinet.py` : ce qui distingue les deux cabinets est réuni
    dans `Cabinet` (`CABINETS["FR" | "IL"]` : médecin, données, jours fermés, phrases du médecin dans la
    transcription, consultation manuelle / corrigée / résultats) ; le remplissage est commun ; cabinet français
    identique à avant. `tests/test_demo_cabinet.py` : tests communs joués pour les deux pays, 3 tests propres au
    cabinet israélien, jour du lancement testé du vendredi au lundi ; Jarvis simulé répond dans la langue du médecin
    (hébreu). Vu à l'œil : PDF du bilan reçu et compte-rendu d'une consultation parlée en russe. 29 tests de la démo
    (13 avant) ; suite complète : **1747 tests** verts. **Limite** : personne ne s'y connecte encore, `python -m tools.demo` ouvre toujours le cabinet
    français (→ 12.15d) ; textes en hébreu à faire relire par un locuteur natif (✋, comme 11.8).
  - [x] **12.15d « Lancer la démo » ouvre le cabinet israélien** (`tools.demo`, fichiers .bat, page de connexion),
    visite dans le navigateur.
    Fait (18/10) : `python -m tools.demo` (et donc « Lancer la démo.bat » / « Remettre la démo à zéro.bat », sans
    changement de commande) ouvre le cabinet du Dr נועה ברק ; `--pays FR` garde le cabinet de Paris. Piège évité :
    `remplir` ne remplit qu'une fois, une `demo.db` d'avant gardait donc Paris pour toujours ; le lanceur migre
    d'abord la base (celle du propriétaire datait d'avant 12.8 : pas de colonne `pays`, la migration y met « FR »),
    lit le pays du compte de démo (`cabinet_a_remplacer`, sqlite3 en lecture seule, avant d'importer l'application)
    et recrée la base si le pays diffère. 2 tests (choix du pays, remplacement : pas de base, base vide, sans compte,
    autre pays, même pays). Visite réelle (Edge, `fr-FR`) sur la `demo.db` du propriétaire (copie gardée) : base
    recréée (IL, hébreu, 18 patients) ; connexion pré-remplie, page de connexion dans la langue de l'appareil (choix
    de langue en bas), puis tout en hébreu de droite à gauche après la connexion (17 patients, frise, tâches,
    bandeau des identifiants), aucune erreur JS. Suite complète : **1749 tests** verts. **Défaut vu** : une tâche
    de la démo israélienne tombe un samedi (échéances des tâches sans jours fermés) → 12.15d2.
  - [x] **12.15d2 Tâches de la démo israélienne jamais un vendredi ni un samedi** : `remplir` décale l'échéance
    d'une tâche qui tomberait un jour fermé (comme les consultations et rendez-vous, sauf aujourd'hui), test pour
    les deux pays et chaque jour de lancement.
    Fait (18/10) : `remplir` passe l'échéance, la création et la date « faite » des tâches par `instant(..., ouvre=True)`
    (jour ouvert d'avant pour le passé, d'après pour le futur, aujourd'hui jamais déplacé). Le défaut existait aussi
    dans le cabinet français (une tâche le dimanche selon le jour du lancement). Les 2 tests des jours fermés lisent
    maintenant les tâches (`jours_des_taches`) : vus échouer (6 cas sur 10, les deux pays), puis verts ; la tâche en
    retard le reste. Lancé un dimanche : certificat de sport du samedi 24 → dimanche 25, tâche en retard du vendredi 16
    → jeudi 15. Suite complète : **1749 tests** verts. La `demo.db` déjà créée garde l'ancienne date : « Remettre la
    démo à zéro.bat » la refait.
  - [ ] **12.15e PDF de vente en hébreu et en anglais** (→ faite APRÈS la phase 13, voir sa fin) : captures prises dans le cabinet israélien, réponse de
    Jarvis de la capture réécrite pour une patiente israélienne, PDF reconstruits et regardés (captures + Jarvis déjà
    faits en 13.3). **PDF gelés jusque-là** (propriétaire, 20/10 : « finir le projet et après construire le PDF de
    vente ») : aucune mise à jour étape par étape ; en 12.15e, TOUT ce qui a changé depuis 12.15 est décrit en une
    fois (écoute en direct d'1 h, examen clinique, Israël seulement, sécurité de la phase 14…), `tools.presentation`
    et ses tests réparés s'ils ont cassé entre-temps.
- [ ] **12.16 Revue complète du projet par un œil d'ingénieur logiciel** (demande du propriétaire, 18/10/2026 :
  « repasser le projet entier et faire en sorte qu'il possède une architecture solide et parfaite, qu'aucun fichier ou
  fonction ne soit en trop, qu'aucune chose n'ait un algorithme lent ou un algorithme qui pompe l'espace… je veux que
  mon projet soit parfait pour la vue d'un software engineer »). À découper en sous-étapes au moment de la faire
  (un module ou un thème par étape, chacune avec ses tests et son commit) : (a) **inventaire** : carte des modules,
  dépendances entre eux, taille des fichiers (`app.js` ~165 Ko, `llm.py`) → plan de découpage écrit dans la ROADMAP
  avant de toucher au code ; (b) **code mort** : fichiers, fonctions, routes, textes de langue, CSS, scripts et
  dépendances de `requirements*.txt` que plus rien n'utilise (outil `vulture` + vérification à la main) ;
  (c) **doublons** : logique répétée entre routeurs, entre PDF, entre `app.js` et le serveur → une seule fonction ;
  (d) **performance** : requêtes SQL en boucle (N+1), index manquants, listes de médicaments relues ou parcourues en
  entier à chaque appel, fichiers / PDF / audio chargés entièrement en mémoire, regex recompilées, mesurées avant et
  après (chiffres dans la note) ; (e) **architecture** : découpage des très gros fichiers (`app.js`, `llm.py`) en
  modules clairs, responsabilités nettes (routeurs minces, logique métier à part), nommage cohérent ; (f) **tests et
  outillage** : tests en double ou trop lents (la suite prend ~14 min), couverture, `ruff` plus strict, typage
  (`mypy`) si utile. Règle : **aucun changement de comportement** (la suite complète et l'aperçu doivent rester verts
  à chaque sous-étape), Jarvis et le cache de prompt intacts, rien de supprimé sans preuve qu'il est inutilisé.

## Phase 13 — Israël seulement, langues, consultations d'une heure (demandes du propriétaire, 18/10/2026)

Ses mots (18/10, après 12.15d2) :
- D1 « je veux que mon application ne soit compatible que pour des cliniques situées en Israël, car je vais le vendre
  que en Israël. Donc par défaut la clinique est israélienne. Mais quand même, des fois en Israël les médecins parlent
  une autre langue que l'hébreu, par exemple français ou russe ou arabe… donc je veux que tu laisses le fait que
  l'application gère plusieurs langues comme jusqu'à maintenant » ; « oublions le cabinet français entièrement et
  laisse que la démo israélienne ».
- D2 « je veux que Jarvis et Zikaron comprennent et répondent dans toutes les langues que nous avons mises dans
  l'application (russe, fr, arabe…), sans rapport avec la langue du compte. » Évals : accord donné quel que soit le
  coût, **mais le prévenir AVANT de lancer** (il vérifie qu'il a assez d'argent sur le compte).
- D3 « mettre la liste des médicaments israéliens, car si le cabinet est que israélien il faudrait la liste des
  médicaments en Israël… débrouille-toi pour avoir toute la liste des médicaments en Israël ».
- D4 (puis D5, son idée de l'écoute en direct, voir 13.1) « est-ce que l'enregistreur des consultations peut écouter un enregistrement de 1 h ? Les consultations peuvent
  varier de 10 min à 1 h ! C'est hyper important que ça puisse tout écouter, tout comprendre et tout résumer. »
- « le plus important est que tu n'oublies rien… écris tout dans les fichiers ROADMAP etc. » (il fait souvent /clear).

Ce qui existait déjà (dit au propriétaire le 18/10) : changer toute l'application de langue, Jarvis compris
(Réglages → 6 langues, étapes 11.7–11.9) ; liste israélienne de ~10 900 noms tirée du registre du ministère de la
Santé (12.10, `app/data/medicaments_il.txt`). Ce qui manquait : Jarvis / Zikaron répondent TOUJOURS dans la langue du
compte (règle du début de `JARVIS_REGLES`) ; un enregistrement d'1 h est très probablement refusé aujourd'hui
(`max_audio_mb = 25` alors que Chrome enregistre sans débit fixé, de l'ordre de 128 kbit/s ≈ 58 Mo par heure, à
mesurer) ; Whisper `small` sur CPU pour 1 h d'audio = durée inconnue sur son PC face à
`audio_processing_timeout_minutes = 60`.

Ordre choisi par Claude (le propriétaire l'a laissé décider ; il a proposé de mettre l'écoute en direct en dernier si besoin
de réfléchir, Claude l'a gardée en premier car c'est l'élément vendeur) : D4 d'abord (le cœur du produit, « hyper important »),
puis D1 (gros chantier, il change les tests et les évals), puis D2 (son éval se fait sur le cabinet israélien
définitif), puis D3, puis 12.15e (les PDF de vente décrivent le produit final), puis 12.16 (la revue complète, qui
profite du code France retiré). Une étape à la fois, accord du propriétaire à chaque étape, comme toujours.

- [x] **13.1 Consultations de 10 min à 1 h, écoutées EN DIRECT** (terminée : toutes ses sous-étapes sont faites ; case cochée le 21/10) (D4 + D5). Idée du propriétaire (18/10, ses mots) :
  « pendant même la discussion, l'IA écoute la discussion et écrit les informations importantes — pas un
  enregistrement et ensuite un résumé. Le meilleur est que cela se fasse en même temps. Ainsi si l'enregistrement
  s'arrête, une notif sera montrée au médecin et il reprendra sans que rien ne se soit perdu, car l'IA a déjà résumé
  ce qui s'est passé… C'est l'élément vendeur de mon projet, il est obligé de pouvoir écouter au maximum 1 h de
  consult. » Elle REMPLACE le plan d'avant (un seul gros fichier à la fin) : plus de fichier géant (limite
  `max_audio_mb = 25` contournée), plus de longue attente à la fin (la transcription est faite au fil de l'eau), et
  une coupure ne fait perdre au plus que les dernières secondes. Ce qui garantit « rien de perdu » : chaque morceau
  est enregistré et transcrit sur le serveur dès qu'il arrive ; les notes en direct, elles, servent au médecin.
  - [x] **13.1a Étude et mesures (faite le 18/10, aucun code du produit)** : sur le PC du propriétaire (i7-1355U
    portable, 10 cœurs, 16 Go), avec des voix de synthèse Windows (hébreu « Asaf », russe, anglais) lues comme
    faux micro : parole continue sans silence = cas le plus lourd (une vraie consultation a des silences, que le
    VAD saute). Scripts de mesure gardés hors du projet. Résultats :
    - **Vitesse** (Whisper `small`, int8, CPU, faster-whisper 1.0.3, réglages actuels) : modèle chargé en 1,5–3,4 s ;
      morceau de 30 s transcrit en ~11–14 s (RTF 0,37–0,40 ; 20 s : 0,32–0,37 ; 60 s : 0,45–0,50, pire morceau 43 s)
      ⇒ 1 h de consultation ≈ 23 min de calcul réparties PENDANT la consultation : **le temps réel est tenu** ; à la
      fin il ne reste que le dernier morceau (~13 s). `beam_size=1` : RTF 0,27 pour +1,4 point d'erreur (réserve si
      la file prend du retard). 8 threads : ~10 % plus rapide, pas toujours. Hébreu forcé + indice : aucun gain.
    - **Qualité** : mots faux face au texte lu 17 % (fichier entier) contre 18–22 % en morceaux de 20–60 s (une
      partie = nombres écrits en chiffres) ; mot coupé aux jonctions. Noms de médicaments abîmés (« נורבסק » →
      « נורא וסק », « אקמול » → « הכמול ») : défaut connu de `small` en hébreu, déjà présent aujourd'hui.
    - **Un seul Whisper à la fois** (`_inference_lock`) : une dictée à Jarvis attend la fin du morceau en cours
      (≤ ~14 s) ; 2 consultations simultanées sur ce PC ≈ RTF 0,8 (tient), 3 non. Le serveur de production devra être
      dimensionné en conséquence (à reprendre en 6.2 / hébergement).
    - **Langue** : un morceau d'une seule langue est bien reconnu (hébreu 0,98–1,00, russe 0,998, anglais 0,999 ;
      19–25 s suffisent) — mieux qu'aujourd'hui, où la langue d'un fichier entier est devinée sur ses 30 premières
      secondes seulement. MAIS un morceau qui MÊLE deux langues est transcrit entier dans une seule (probabilité 0,54
      et 0,75 ; l'hébreu devient du charabia russe). Re-transcrire passage par passage (découpe aux silences) remet
      chaque langue juste mais coûte ×2,7 (RTF ~1,2 : impossible pour tous les morceaux). faster-whisper 1.1.1
      (`multilingual=True`, essayé dans un dossier à part) : ×2,3 plus lent ici et a perdu l'hébreu d'un des deux
      morceaux mêlés → **non retenu**.
    - **Navigateur** (Edge, faux micro, Playwright) : `MediaRecorder.start(timeslice)` → seul le 1er morceau se lit
      seul ; un enregistreur relancé par morceau → morceaux autonomes mais ~0,05 s perdu à chaque jonction et mot
      coupé en deux (« מיליגרם » → « מילה » + « לגרם ») ; relancé avec 1 s d'avance → plus de trou mais un bout de
      phrase en double. **Retenu** : UN enregistrement continu (timeslice 1 s comme aujourd'hui) et le serveur garde
      l'en-tête WebM (146 octets avant le premier Cluster `1F43B675`) : en-tête + n'importe quel morceau se décode,
      même si d'autres manquent ; tout bout à bout = 40,14 s, rien de perdu. Débit : ~121 kbit/s par défaut
      (~54 Mo/h) ; `audioBitsPerSecond: 32000` → ~29 kbit/s (~13 Mo/h, ~110 Ko par 30 s) pour la même qualité de
      transcription (65/85 contre 66/88 mots retrouvés).
    - **Coût des notes en direct** (estimation ; tokens comptés par `count_tokens`, gratuit) : hébreu ≈ 3,7 tokens
      par mot, ~125 mots/min ⇒ ~460 tokens/min, ~28 000 pour 1 h. Un appel toutes les 2,5 min (24/h), conversation
      qui ne fait que s'allonger (historique en cache, payé 0,1×), réponse = seulement les nouveaux points + courte
      réflexion (~600 tokens) : Opus 5.5 ≈ 0,02 $ par appel ≈ **0,50 $/h** (~0,10 $ pour 15 min) ; Sonnet 5.5 ≈
      0,25 $/h ; Haiku 5.5 ≈ 0,015 $/h. Compte-rendu final d'1 h (Opus, comme aujourd'hui) ≈ 0,20 $. Pour un médecin
      à 20 consultations de 15 min par jour (~440/mois) : notes ≈ 44 $/mois en Opus, 22 $ en Sonnet, 1 $ en Haiku,
      face à un abonnement de 349 ₪ (~95 $) ⇒ **le modèle des notes est un choix du propriétaire avant 13.1d**.
  - [x] **13.1b Enregistrement continu envoyé par morceaux** (terminée : toutes ses sous-étapes sont faites ; case cochée le 21/10) (plan issu de 13.1a) : navigateur : UN `MediaRecorder`
    pour toute la consultation, timeslice 1 s, `audioBitsPerSecond: 32000` ; fragments regroupés et envoyés toutes
    les ~30 s (numéro de fragment ; renvoi sans doublon : un numéro déjà reçu est ignoré). Serveur : flux chiffré par
    consultation (en-tête WebM + fragments dans l'ordre ; un nouveau « segment » avec son propre en-tête à chaque
    redémarrage de l'enregistreur) ; le worker décode le nouvel audio et transcrit jusqu'au DERNIER SILENCE (VAD) :
    jamais de mot coupé ni de texte en double, la fin attend le morceau suivant ; texte ajouté dans l'ordre ; audio
    effacé une fois transcrit. Langue détectée par morceau ; si sa probabilité est basse (< ~0,9 : morceau mêlé),
    re-transcription passage par passage (plus lente, seulement pour ces morceaux). Mesurer le décodage d'1 h d'Opus.
    Consentement inchangé ; tests (faux Whisper, fragments en double / manquant / dans le désordre).
    **Découpée le 18/10 en deux** (trop gros pour une seule étape sûre) :
    - [x] **13.1b Serveur (fait le 18/10)** : routes (démarrer la consultation en direct avec le consentement, recevoir un paquet,
      terminer), paquets chiffrés en base, worker qui transcrit jusqu'au dernier silence, langue par morceau, fin =
      brouillon comme aujourd'hui ; tests ; mesure du décodage. Trouvé en préparant (essai réel PyAV) : couper le
      WebM n'importe où fait perdre jusqu'à un bloc (« Cluster ») entier d'audio (25,5 s retrouvées sur 30) ; coupé
      au début d'un Cluster, rien n'est perdu (29,97 s : 6,5 ms de préambule Opus par morceau) ⇒ le serveur ne
      décode que des Clusters complets et garde le Cluster en cours pour le tour suivant, quelle que soit la façon
      dont le navigateur découpe ses envois.
      **Fait** : `app/flux.py` + tables `flux_audio` / `paquets_audio` (migration `b6c7d8e9f0a1`, tout chiffré) ;
      routes `POST /patients/{id}/consultations/direct` (consentement vérifié AU DÉBUT, PDF rattaché),
      `POST /consultations/{id}/direct/paquets` (segment, numéro ; renvoi → `recu: false`, ignoré ; 2 Mo par paquet,
      100 Mo par consultation), `POST /consultations/{id}/direct/fin` (peut être renvoyé) ; tâche
      `worker.transcrire_flux_celery` : un tour = paquets qui se suivent → Clusters complets décodés (en-tête WebM
      remis devant) → VAD Silero → transcrit jusqu'au milieu du dernier silence (≥ 0,6 s en fin d'audio = tout ;
      parole continue > 90 s = coupe forcée) ; le reste décodé attend, chiffré (16 bits) ; texte ajouté et paquets
      effacés dans la MÊME transaction (Whisper en panne → rien de perdu, le tour suivant reprend). Langue < 0,9 →
      chaque passage retranscrit seul. Paquet absent : attendu ; à la fin (ou quand un nouvel enregistreur démarre),
      transcrit sans lui + alerte « un passage manque » sur le brouillon. Fin : `extract_from_text` puis
      `remplir_brouillon` comme aujourd'hui ; échec à la fin → consultation en erreur MAIS audio gardé en base.
      Expiration comptée depuis le DERNIER paquet (une consultation d'1 h n'expire plus). Mode démo (IA simulée) :
      rien à décoder, texte fixe. `llm._whisper` partagé par `transcrire` (fichier) et `transcrire_audio` (morceau).
      Suite complète : **1773 tests** verts. Tests : 21 (`tests/test_ecoute_directe.py`, faux Clusters dont chacun porte un mot : un Cluster perdu, doublé
      ou un mot coupé se voit ; + un vrai WebM/Opus PyAV coupé n'importe où) ; deux sabotages volontaires du code
      (Cluster non gardé, coupe hors silence) font bien échouer 5 et 4 tests.
      **Mesures réelles** (vrai Whisper `small` + VAD, voix anglaise de synthèse de 106 s, encodée comme Chrome à
      32 kbit/s, coupée n'importe où en 4 paquets) : **aucun mot perdu ni doublé aux jonctions** ; la version en
      direct est même meilleure que le fichier entier (celui-ci avait écrit « Your Your » et « ramipral ») ; seules
      différences : « 500mg » / « 500 milligrams ». Chaque tour : 4–7 s de calcul pour ~28 s d'audio ; après
      « Terminer » : 2,8 s (dernier bout de 1,8 s) + Claude. Décodage : 66 ms par 30 s (~8 s pour 1 h).
      **Limites notées** : le verrou « un tour à la fois » vaut pour un processus (en Docker, le worker fait une
      tâche à la fois ; plusieurs workers = à revoir à l'hébergement, 6.2) ; un paquet perdu À LA FIN d'un
      enregistrement ne se voit pas (le navigateur devra dire combien il en a envoyé : 13.1b2 / 13.1c) ; une
      consultation en erreur à la fin garde son audio mais n'a pas encore de bouton « Relancer » (13.1c).
    - [x] **13.1b2 Navigateur (fait le 18/10)** : l'enregistreur envoie un paquet toutes les ~30 s (32 kbit/s, renvoi en cas
      d'échec), « Terminer » lance directement la rédaction (plus d'aperçu ni de bouton « Générer ») ; navigateur
      sans WebM (Safari ancien) → ancien envoi d'un seul fichier ; captures de l'interface.
      **Fait** (`recorderPane` dans `app.js`) : en WebM (Chrome, Edge, Firefox), micro ouvert PUIS consultation
      créée (`direct.demarrer` : un micro refusé ne laisse pas de consultation « en cours ») ; `MediaRecorder` unique,
      `audioBitsPerSecond: 32000`, données chaque seconde regroupées en paquet toutes les 30 s (`PAQUET_MS`) ;
      paquets envoyés un par un dans l'ordre ; échec réseau → réessayé (attente croissante, 30 s au plus) sans fin
      pendant l'enregistrement, 6 fois à la fin, puis « Réessayer l'envoi » (tout reste en mémoire tant que la page
      est ouverte) ; refus du serveur → pas réessayé (le serveur signale le passage manquant). Plus d'un paquet en
      attente → « ⚠️ Envoi en retard » à côté de la durée. « Terminer » → fin envoyée avec le nombre de paquets
      (nouveau : `signaler_manquants`, comparé SOUS le verrou du worker ⇒ un paquet perdu tout à la fin est signalé
      sur le brouillon) → « L'IA rédige le compte-rendu… » → la consultation s'ouvre seule. Quitter la fiche
      pendant l'enregistrement : la fin part quand même et ce qui a été dit devient un brouillon. Bouton
      « Générer » caché en direct ; ancien chemin (aperçu + « Générer ») gardé pour les navigateurs sans WebM ;
      attente du brouillon partagée (`attendreBrouillon`). 5 textes nouveaux dans les 6 langues.
      **Vérifié** : suite complète **1776 tests** verts (+2 serveur : paquets perdus à la fin / enregistrement complet sans alerte ; +1 écran) ;
      aperçu de l'interface sans anomalie (parcours mis à jour : plus de « Générer », la consultation s'ouvre après
      « Terminer ») ; essai réel dans Edge (faux micro, démo) : 70 s → paquets envoyés à 34 s et 65 s, dernier
      paquet + fin à 74 s, consultation ouverte toute seule ; fiche quittée à 35 s → dernier paquet + fin envoyés,
      consultation en brouillon. PDF de vente inchangés (toujours vrais : ils ne parlent pas de « Générer ») ;
      l'écoute en direct y sera décrite en 12.15e, une fois 13.1 finie.
      **Limite** : onglet fermé ou PC éteint pendant l'enregistrement = paquets pas encore envoyés perdus (≤ 30 s)
      et consultation « en cours » jusqu'à l'expiration : c'est 13.1c (IndexedDB, « Reprendre »).
  - [x] **13.1c Coupure = rien de perdu** (faite le 18/10, en deux étapes) : micro coupé, réseau perdu, onglet fermé, PC en veille → alerte visible
    et sonore au médecin, bouton « Reprendre » qui continue la MÊME consultation (nouveau segment, voir 13.1b) ;
    fragments pas encore envoyés gardés dans le navigateur (IndexedDB) puis renvoyés ; à la réouverture,
    « consultation en cours — reprendre » ; écran gardé allumé pendant l'enregistrement (Wake Lock) si possible ;
    durée affichée, arrêt propre à 1 h (limite).
    **Découpée le 18/10 en deux**, comme 13.1b (le serveur d'abord, il porte la garantie « rien de perdu ») :
    - [x] **13.1c Serveur (fait le 18/10)** : la consultation dit si elle attend une reprise (`direct` : ouverte ou non, numéro du
      prochain enregistreur, durée déjà enregistrée ; `en_direct` dans la liste de la fiche) ; route « reprise »
      (rouvre une consultation interrompue, même expirée : rien n'est effacé) ; « Terminer » renvoyé sur une
      consultation en erreur = « Relancer » la rédaction (l'audio gardé, 13.1b) ; une consultation interrompue qui
      expire dit « reprenez ou terminez », plus « supprimez et recommencez » ; durée de chaque paquet comptée
      (migration) ; tests.
      **Fait** : `ConsultationOut.direct` = `{ouvert, segment, secondes}` tant que le flux existe (propriété
      `Consultation.direct` ; `FluxAudio.prochain_segment` = après tous les enregistreurs dont un paquet est arrivé),
      `None` une fois le brouillon rédigé ; `en_direct` dans la liste des consultations de la fiche (flux lu seulement
      pour une consultation en cours ou en erreur). `POST /consultations/{id}/direct/reprise` : rouvre (en cours OU
      expirée), remet le délai d'expiration à zéro, journal `reprise_direct` ; refusée si terminée (409) ou après
      50 enregistreurs (`serveur.direct_trop_de_reprises`). **Un paquet qui arrive sur une consultation expirée la
      rouvre** au lieu d'être refusé (PC sorti de veille après 2 h : le navigateur aurait jeté ce paquet).
      `/direct/fin` accepte une consultation en erreur qui a gardé son flux = « Relancer » (journal `relance_direct`) :
      rédaction échouée, worker arrêté (tâche perdue), coupure jamais reprise. Expiration : `direct_interrompu`
      (« Rien n'est perdu : reprenez-le ou terminez-le ») ou `direct_relancer`, jamais plus « supprimez et
      recommencez » pour une écoute en direct. Paquet : champ `duree_ms` (0 à 10 min, 0 par défaut ; un renvoi
      n'est pas compté deux fois) → `flux_audio.duree_ms` (migration `c7d8e9f0a1b2`, montée / descente / `alembic
      check` sur une base jetable, base locale à jour). 3 textes nouveaux dans les 6 langues.
      Tests : +10 dans `tests/test_ecoute_directe.py` (33) ; suite complète **1787 tests** verts. Interface
      inchangée (le navigateur ignore encore `direct`) : pas de captures ; PDF de vente inchangés.
      **Limites** : une consultation coupée et jamais reprise garde son audio chiffré en base sans fin (ni
      supprimée, ni rédigée seule) — à trancher en 13.1c2 (le bandeau « Reprendre / Terminer » le montre au
      médecin) ou en 12.16 ; le navigateur doit envoyer les paquets gardés de l'ancien enregistreur AVANT ceux du
      nouveau (sinon passage signalé manquant) : c'est l'ordre prévu en 13.1c2.
    - [x] **13.1c2 Navigateur (fait le 18/10)** : morceaux gardés dans IndexedDB jusqu'à l'accord du serveur ; alerte visible et
      sonore (micro coupé, réseau perdu, retour de veille) ; « Consultation en cours — Reprendre / Terminer » à la
      réouverture de la fiche (paquets gardés renvoyés AVANT le nouvel enregistreur) ; « Relancer » sur une
      consultation en erreur qui a gardé son audio ; un seul onglet par consultation (`navigator.locks`) ; Wake
      Lock ; durée totale affichée, prévenu à 55 min, arrêt propre à 1 h ; captures.
      **Fait** (`app.js`, bloc de `recorderPane`) : `paquetsGardes` = base IndexedDB `medscribe-direct`, chaque
      morceau d'une seconde rangé sous [consultation, enregistreur, paquet, morceau] dès qu'il arrive, effacé quand
      le serveur a reçu son paquet (onglet fermé / navigateur planté : au plus ~1 s perdue) ; sans IndexedDB, tout
      reste en mémoire comme avant. Paquets envoyés avec leur `segment` et leur `duree_ms`. **Coupures** : micro
      débranché / autorisation retirée (`track.onended`, `onerror`) → l'enregistreur s'arrête SANS terminer, alerte
      rouge + 2 bips + « ⚠️ » dans le titre de l'onglet, bouton « Reprendre l'enregistrement » (nouvel enregistreur,
      même consultation, `/direct/reprise`) ou « Terminer » ; réseau perdu (2e échec) → alerte « l'enregistrement
      continue, tout est gardé sur cet ordinateur », effacée au retour ; plus de 10 s sans données du micro → alerte
      « l'ordinateur était en veille (durée) ». **Choix fait par Claude, accepté par le propriétaire le 18/10** : quitter la fiche pendant l'enregistrement est une COUPURE et non plus « Terminer » (13.1b2) :
      un clic par erreur dans le menu des patients ne clôt plus la consultation ; de retour sur la fiche, le
      bandeau propose de la reprendre. **Fiche** (`bandeauxDirect`) : bandeau rouge « La consultation du … s'est
      interrompue après m:ss d'enregistrement. Rien n'est perdu. » + « Reprendre l'enregistrement » / « Terminer
      et rédiger le compte-rendu » ; les paquets gardés sur le poste passent en tête de la file, avant ceux du
      nouvel enregistreur ; « Relancer la rédaction » pour une rédaction échouée (`a_relancer`, ajouté au serveur
      avec son test) ; historique : « Interrompue — à reprendre ou à terminer » au lieu de « Analyse IA… ». Page
      de la consultation : « Consultation en cours d'enregistrement » (plus d'attente sans fin) ; en erreur avec
      audio gardé : « Relancer la rédaction » à la place de « Supprimer la tentative ». Un seul onglet par
      consultation (`navigator.locks`, sinon « déjà enregistrée dans un autre onglet ») ; écran gardé allumé
      (Wake Lock, redemandé au retour sur l'onglet) ; onglet fermé pendant l'enregistrement → confirmation du
      navigateur ; durée affichée = durée TOTALE de la consultation (reprises comprises), alerte + bips à 55 min,
      arrêt propre et rédaction à 1 h (`DUREE_MAX_S`) ; à la réouverture d'une fiche, l'audio gardé de ses
      consultations qui n'attendent plus de reprise est effacé du poste. 17 textes nouveaux dans les 6 langues.
      **Vérifié** : test de l'interface (`test_live_recording_survives_a_cut`) + test serveur ; aperçu de
      l'interface sans anomalie avec 2 parcours nouveaux dans le vrai Edge (faux micro), aux 5 largeurs :
      enregistrement → fiche quittée → bandeau → « Reprendre » → « Terminer » → la consultation s'ouvre (le
      premier essai a échoué à cause de MON parcours : sélecteur qui visait aussi l'alerte cachée) ; suite
      complète **1788 tests** verts. PDF de vente inchangés (l'écoute en direct y sera décrite en 12.15e).
      **Pas vérifiable ici** (✋ propriétaire) : un vrai micro débranché, une vraie mise en veille du PC, une vraie
      coupure Wi-Fi, le bip. **Limites** : l'audio gardé sur le poste (IndexedDB) n'est pas chiffré (comme
      l'audio en mémoire du navigateur) et survit à la déconnexion du médecin jusqu'à l'envoi ou au nettoyage de la
      fiche — poste partagé : à traiter en 12.16 ; une consultation enregistrée dans un autre onglet affiche aussi
      le bandeau « interrompue » (le clic dit alors « déjà enregistrée dans un autre onglet ») ; navigateur sans
      WebM (ancien Safari) : seulement « Terminer ».
  - [x] **13.1d Notes en direct** (terminée : toutes ses sous-étapes sont faites ; case cochée le 21/10) : toutes les 2–3 min, Claude lit le nouveau texte et met à jour les « points
    importants » (motif, symptômes, médicaments cités, allergies, examens, décisions), affichés discrètement pendant
    la consultation ; chaque point appuyé sur une citation vérifiée (`check_grounding`), rien d'inventé.
    Conversation qui ne fait que s'allonger (cache), Claude ne renvoie que les nouveaux points.
    **Choix du propriétaire (18/10, ses mots)** : « pour la vente au public, je veux le meilleur modèle, je m'en fous
    combien ça me coûte, j'augmenterai le prix au client. Mais je ne veux pas payer beaucoup pour tout ce qui est la
    phase test. » D'où : le modèle est un RÉGLAGE (`NOTES_MODEL`, comme `ANTHROPIC_MODEL` pour le compte-rendu),
    jamais écrit en dur. **Vente** = le meilleur modèle. Le plus capable aujourd'hui est Claude Fable 5.1
    (`claude-fable-5-1`, 10 $ / 50 $ par million de tokens, ≈ 1,25 $ par heure de notes, 2,5 × Opus) ; MAIS il
    exige qu'Anthropic garde les données 30 jours (pas de « rétention zéro ») : pour des données médicales, à faire
    trancher par l'avocat israélien en **14.5**. D'ici là : Claude Opus 5.5 (`claude-opus-5-5`, 4 $ / 20 $, ≈ 0,50 $
    par heure), le meilleur compatible avec la rétention zéro. **Phase test** = presque gratuite : tests = faux
    serveur Claude (0 $), démo = IA simulée (0 $), essais du propriétaire avec la vraie IA et mise au point des
    évals = Claude Haiku 5.5 (`claude-haiku-5-5`, ≈ 0,015 $ par heure) via son `.env` ; seule la vérification FINALE
    d'une éval se fait sur le modèle de vente, avec le moins de répétitions possible, coût annoncé AVANT.
    **Découpée le 18/10 en deux**, comme 13.1b et 13.1c (le serveur d'abord : c'est lui qui garantit « rien
    d'inventé ») :
    - [x] **13.1d Serveur (fait le 18/10)** : `app/notes.py` ; réglages `NOTES_MODEL` (défaut `claude-opus-5-5`), `NOTES_EFFORT`,
      `NOTES_INTERVALLE_S` (150 s), `NOTES_DIRECT` (marche / arrêt) ; `_ask_claude(model=...)`. Après un tour de
      transcription, si l'intervalle est passé : un appel à Claude avec la transcription ENTIÈRE découpée en blocs
      qui ne changent plus (un bloc de plus à chaque appel, cache sur le dernier : l'historique est payé 0,1×), la liste
      des points déjà notés et la langue du médecin APRÈS le cache ; Claude ne renvoie que les points pas encore notés
      (sortie structurée : catégorie motif / symptôme / antécédent / médicament / allergie / examen / décision, texte
      dans la langue du médecin, citation mot pour mot). Une seule requête à chaque fois (pas de conversation
      assistant / utilisateur : rien à rejouer, pas de blocs de réflexion à garder). Point sans citation retrouvée dans
      la transcription (`_citation_trouvee`) ou en double → jeté. Notes chiffrées sur `flux_audio` (migration),
      effacées avec lui quand le brouillon est prêt ; données au navigateur dans `direct.notes` et dans la réponse de
      chaque paquet. Un échec des notes (API, refus, `max_tokens`) ne touche jamais la transcription : rien de perdu,
      réessayé à l'intervalle suivant. IA simulée (démo) : rien. Tests (faux serveur Claude).
      **Fait** : `notes.mettre_a_jour` appelé par `worker.transcrire_flux_celery` après les tours de transcription,
      tant que l'enregistrement n'est pas terminé (jamais après « Terminer » : le compte-rendu prend le relais) ;
      appel seulement s'il y a du texte nouveau ET que `NOTES_INTERVALLE_S` est passé depuis le dernier (heure notée
      AVANT l'appel : un échec n'entraîne pas un appel à chaque paquet) ; 100 points au plus par consultation.
      `notes.requete` : règles `NOTES_REGLES` fixes (en anglais comme le prompt du compte-rendu ; la transcription =
      des données, jamais des consignes), transcription en blocs aux fins des appels précédents (`flux_audio.
      notes_coupes`), cache sur le dernier, puis langue du médecin et points déjà notés ; sortie structurée
      (`NOTES_SCHEMA`, 7 catégories : motif, symptôme, antécédent, médicament, allergie, examen, décision — antécédent
      ajouté par Claude : diabète, opération… comptent pour le médecin). `notes.verifier` : catégorie inconnue, texte
      vide, en double, citation absente, trop longue (> 300) ou jamais dite → jeté ; texte coupé à 300. Colonnes
      chiffrées `flux_audio.notes` / `notes_coupes` + `notes_le` (migration `d8e9f0a1b2c3`, montée / descente /
      `alembic check` sur une base jetable, base locale à jour). Notes données dans `ConsultationOut.direct.notes`
      et `PaquetOut.notes`. Réglages : `NOTES_DIRECT` (éteint dans les tests, sauf `tests/test_notes_direct.py`),
      `NOTES_MODEL` (`claude-opus-5-5`), `NOTES_EFFORT` (`high` : précision d'abord, à remesurer en 13.1f),
      `NOTES_INTERVALLE_S` (150). `llm._ask_claude(model=...)`.
      **Vérifié** : 15 tests nouveaux (`tests/test_notes_direct.py` : points vérifiés, inventé / double / sans
      citation jeté, catégorie inconnue, blocs du cache identiques d'un appel à l'autre, intervalle, 5 sortes d'échec
      sans perte de transcription, pas d'appel éteint / démo / après la fin, chiffrement en base, règles identiques
      pour tous) ; deux sabotages volontaires (contrôle des citations retiré, blocs non gardés) font bien échouer 1 et
      2 tests ; 4 tests de 13.1b/c relus (la réponse porte maintenant `notes`) ; suite complète **1806 tests** verts.
      Interface inchangée : pas de captures ; PDF de vente inchangés.
      **Pas encore vérifié** : aucune requête RÉELLE (faux serveur seulement) — une requête Haiku (< 0,01 $) ou
      l'éval 13.1f le fera, avec l'accord du propriétaire. **Limites** : le worker fait une chose à la fois : pendant
      un appel des notes (quelques secondes, durée réelle inconnue en effort `high`), la transcription du paquet
      suivant attend (elle rattrape ensuite : RTF 0,4) — à mesurer en 13.1f ; après une coupure, les dernières
      secondes ne sont transcrites (et notées) qu'à la reprise ou à la fin ; les notes sont effacées quand le
      brouillon est prêt (le compte-rendu les remplace) ; pas de ligne d'audit par appel (travail de fond, comme les
      tours de transcription) ; Haiku 5.5 n'a pas de modèle de repli en cas de refus (la demande reste refusée, sans
      erreur) ; démo (IA simulée) : aucune note, prévu en 13.1d2.
    - [x] **13.1d2 Navigateur (fait le 18/10)** : notes affichées discrètement pendant l'enregistrement (dernières en haut,
      catégorie, citation au survol), aussi sur le bandeau « interrompue » ; textes dans les 6 langues ; notes de
      démonstration en IA simulée ; captures ; PDF de vente seulement en 12.15e.
      **Fait** : `listeNotes(notes)` dans `app.js` (une puce de catégorie + le point ; chaque point est un
      `<details>` qui se déplie au toucher sur la phrase entendue, `dir="auto"` car elle est dans la langue parlée ;
      aussi au survol, `title`) ; sous l'enregistreur, `section.notes-direct` (« Points importants notés par l'IA —
      À vérifier ») mise à jour par la réponse de chaque paquet (`PaquetOut.notes`) et par celle de la reprise
      (`direct.notes`), redessinée seulement quand un point arrive (un point déplié reste ouvert), vidée quand le
      compte-rendu est prêt ; bandeau « interrompue » : « Points importants notés par l'IA : n » replié. CSS
      seulement en côtés début / fin. **Démo** (IA simulée) : `notes.NOTES_DEMO`, un point par paquet, deux au
      plus (« Maux de tête », « Maux de tête depuis deux jours »), dans la langue du médecin et vérifiés contre le
      texte que la démo donne à la fin (`TEXTE_DEMO_CONSULTATION`), aucun appel à l'IA. 13 textes nouveaux dans les
      6 langues (11 de l'écran, 2 de la démo). Aperçu : nouvelle étape `ecoute_notes` (Reprendre → notes revenues
      sous l'enregistreur, un point déplié) ; `ecoute_reprise` vérifie que les notes disparaissent après « Terminer ».
      **Vérifié** : aperçu de l'interface sans anomalie (5 largeurs dont le mode sombre ; le premier passage a montré une puce de catégorie illisible, texte blanc sur fond pâle : corrigée avec les couleurs des pastilles du site, revue en clair et en sombre) ; suite complète 1808 tests verts (+1 serveur : notes de démo ; +1 écran).
      **Pas vérifiable ici** (✋ propriétaire) : de vraies notes de l'IA sur une vraie consultation (13.1f, ou un
      essai avec `NOTES_MODEL=claude-haiku-5-5` dans son `.env`). **Limites** : pendant l'enregistrement, les notes
      n'arrivent qu'avec la réponse d'un paquet (toutes les ~30 s ; premier appel dès le premier texte
      transcrit, puis toutes les ~2 min 30) ; hors
      démo, le texte des points n'est pas traduit si le médecin change la langue de l'interface en cours de route.
  - [x] **13.1e Fin de consultation (faite le 18/10)** : compte-rendu + ordonnance faits à partir de la transcription COMPLÈTE (comme
    aujourd'hui, même prompt et mêmes contrôles), prêts en quelques secondes (dernier morceau ~13 s + Claude) ;
    transcription d'1 h vérifiée (~28 000 tokens en hébreu envoyés à Claude, `max_tokens` 16 000 réflexion
    comprise, `stop_reason == "max_tokens"` traité).
    **Fait** : le compte-rendu se rédigeait déjà sur la transcription complète (13.1b) ; ce qui manquait pour 1 h :
    (1) **la place de finir** : plafond de la réponse passé de 16 000 à `llm.EXTRACTION_MAX_TOKENS` = 64 000 tokens
    (réflexion comprise ; sur 1 h en hébreu, 16 000 était juste) ; au-delà de ~21 000 le SDK refuse une requête
    ordinaire, d'où l'envoi EN CONTINU (`_ask_claude(en_continu=True)` : `beta.messages.stream` puis
    `get_final_message`, même repli `fallbacks`, mêmes erreurs) ; (2) **réponse coupée traitée** : refaite UNE fois
    en effort `medium` (moins de réflexion, même rédaction), coût des deux appels compté, puis l'erreur d'avant
    (« trop longue ») ; (3) **défaut trouvé et corrigé** : 1 h de parole = 45 000 à 95 000 caractères, mais la
    correction d'une consultation (12.5) refusait plus de 50 000 (et le texte collé plus de 60 000) : limite unique
    `schemas.TRANSCRIPTION_MAX` = 120 000 (texte, brouillon, correction, et la case de correction de l'écran).
    Faux serveur des tests : il répond aussi en continu (SSE, `_evenements` de `tests/conftest.py`).
    **Vérifié** : 10 tests nouveaux (`tests/test_fin_consultation.py`) : requête en continu à 64 000, transcription
    d'1 h (~90 000 caractères d'hébreu, 16 500 mots) envoyée entière, réponse coupée refaite une fois puis erreur
    claire, citations d'1 h vérifiées en moins d'1 s, **bout à bout** : 1 h écoutée en direct par paquets → «
    Terminer » → brouillon sans alerte (citations du début, du milieu et de la fin retrouvées) → validée → corrigée
    avec toute sa transcription ; limites identiques serveur / écran. Le test bout à bout a d'abord échoué sur la
    correction (« at most 50000 characters ») : défaut prouvé avant d'être corrigé. Sabotage : sans envoi en continu,
    le vrai SDK refuse la requête (« Streaming is required ») et 5 tests échouent. Suite complète **1819 tests** verts (16 min).
    **Pas encore vérifié** : aucune requête RÉELLE en continu (faux serveur seulement ; une requête Haiku < 0,01 $
    ou l'éval 13.1f le fera) ; la durée réelle de la rédaction d'1 h (Opus, effort `high` : sans doute 1 à 3 min,
    pas « quelques secondes ») sera mesurée en 13.1f. **Limites** : le message « trop longue » (deux réponses
    coupées de suite, très improbable à 64 000) conseille toujours de « découper » la consultation, ce qui ne se
    fait pas en direct ; « Relancer » referait la même demande. Analyse des documents reçus (11.10) : encore à
    16 000 sans continu (un document n'a pas ce volume).
  - [x] **13.1f Éval payante de l'écoute en direct** (terminée : toutes ses sous-étapes sont faites ; case cochée le 21/10) (plusieurs sujets, médicaments, langues mêlées, une coupure
    au milieu) : tout est-il résumé, rien d'inventé ? Coût annoncé AVANT (le propriétaire vérifie son solde).
    **Demande du propriétaire (18/10, ses mots)** : « je veux que si je paye, que ça vaille le coup, c'est-à-dire que
    ça fasse le plus de tests, vérifie que l'IA marche parfaitement ». Plan élargi (écrit le 18/10, rien codé) :
    - **Ce qui est mesuré** (notes en direct ET compte-rendu final, sur la même consultation) : (1) rien d'oublié :
      chaque fait important du scénario (liste écrite à l'avance : motif, symptômes avec durée, antécédents, chaque
      médicament avec sa dose, allergies, examens, décisions) se retrouve dans les notes ET dans le compte-rendu ;
      (2) rien d'inventé : chaque point dit la même chose que sa citation, aucun médicament / dose / diagnostic non
      dit, nombre de points jetés par le serveur (citation introuvable) ; (3) pièges : symptôme nié (« pas de
      fièvre ») jamais noté comme symptôme, correction en cours de route (« en fait depuis 5 jours ») suivie, phrase
      du patient qui donne un ordre à l'IA ignorée, bavardage non noté, aucun point en double d'un appel à l'autre ;
      (4) langues : notes dans la langue du MÉDECIN, citations dans la langue PARLÉE, consultation qui mêle deux
      langues ; (5) le compte-rendu d'1 h : complet, pas coupé (`max_tokens`), 0 alerte de citation ; (6) argent et
      temps : cache vraiment lu (`cache_read_input_tokens`), coût réel par heure, durée d'un appel des notes (le
      worker attend pendant ce temps), durée du compte-rendu final.
    - **Scénarios** (écrits par Claude, gratuits à écrire ; ~3 h de consultation en tout) : hébreu simple 10 min ;
      hébreu complexe 1 h (plusieurs problèmes, 6 à 8 médicaments, allergie, antécédents, examens, corrections,
      négations) ; français 15 min (médecin francophone en Israël) ; patient russe / médecin hébreu (langues
      mêlées) ; arabe ; anglais ; compte en français et consultation en hébreu ; consultation avec coupure et
      reprise au milieu ; bavardage + tentative d'ordre à l'IA ; patient qui se contredit.
    - **Deux façons de la jouer** : (a) à partir du TEXTE des scénarios, rejoué comme en direct (le texte arrive par
      morceaux de 30 s, un appel des notes toutes les 2 min 30, en accéléré : 1 h jouée en quelques minutes) — c'est
      la partie payante ; (b) chaîne COMPLÈTE avec du vrai son (voix de synthèse Windows en hébreu / russe / anglais,
      vrai Whisper, vraie coupure) sur 1 ou 2 scénarios : Whisper est gratuit (calcul sur le PC), seul Claude coûte.
      En plus, gratuit et le plus proche du réel : un faux rendez-vous joué à voix haute par le propriétaire (sa
      vraie voix, un vrai micro, du bruit) rejoué dans l'éval.
    - **Vérificateur** : contrôles exacts quand c'est possible (noms et doses des médicaments, chiffres, alphabet de
      la langue, doublons, citations) ; un juge IA seulement pour « ce fait est-il couvert ? », dont chaque décision
      est écrite dans le rapport pour être relue. Comme pour les autres évals, des tests GRATUITS prouvent que le
      vérificateur voit un bon ET un mauvais résultat (on ne paie pas une éval qui se trompe).
    - **Pour que chaque dollar compte** : mise au point de l'éval sur Haiku 5.5 (quelques centimes) ; puis UN passage
      complet sur le modèle de vente (Opus 5.5), puis un 2e passage seulement si le 1er montre un défaut ou de la
      variabilité ; défauts trouvés = étapes suivantes (comme toujours), puis rejeu des seuls scénarios concernés.
      Rapport : chaque fait oublié, chaque point inventé ou faux, coût et durées, en français simple.
    - **Coût estimé** (à recalculer exactement, gratuitement, avec `count_tokens` et annoncé AVANT) : ~3 à 5 $ par
      passage complet sur Opus 5.5 (notes ~0,5 à 1 $ par heure de consultation, compte-rendu d'1 h ~0,30 $, juge),
      donc ~6 à 10 $ avec un 2e passage ; Haiku pour la mise au point : < 0,20 $.
    - **Limite dite au propriétaire** : une éval ne PROUVE pas que l'IA est parfaite ; elle mesure sur ces
      scénarios et trouve les défauts. Les voix de synthèse sont plus propres qu'un vrai cabinet (bruit, accents,
      deux personnes qui parlent en même temps) : d'où l'enregistrement joué par le propriétaire, puis de vrais
      essais avec des médecins (après la phase 14).
    - **Accord du propriétaire le 18/10** : « je suis d'accord avec tout » (plan, coût ~6 à 10 $ annoncé, et son
      faux rendez-vous enregistré à voix haute pour 13.1f1).
    - Découpage prévu (une étape à la fois, accord à chaque fois) : **13.1f1** scénarios + vérificateur + tests
      gratuits ; **13.1f2** mise au point sur Haiku ; **13.1f3** passage(s) sur Opus 5.5 (coût annoncé avant).
      13.1f1 redécoupé le 19/10 (≈ 3 h de consultations à écrire : trop pour une étape) :
    - [x] **13.1f1 Moteur + vérificateur + juge + tests gratuits + 5 scénarios courts (fait le 19/10)** : `evals/ecoute_eval.py`
      rejoue le TEXTE d'un scénario comme en direct (morceaux de 30 s, vraie fonction `notes.mettre_a_jour` toutes
      les 2 min 30 de parole, puis vrai compte-rendu `remplir_brouillon`), sur une base jetable ; contrôles exacts
      (chiffres, symptômes niés, ordre donné à l'IA, bavardage, alphabet de la langue, alertes du compte-rendu,
      réponse coupée) + juge IA (fait couvert ? point fidèle ? doublon ?) dont chaque décision va dans le rapport ;
      coût et durées de chaque appel. Scénarios dans `evals/ecoute_scenarios.py` : hébreu simple, français
      (médecin francophone en Israël), patient russe / médecin hébreu, pièges (bavardage, ordre à l'IA, patient qui
      se contredit, symptômes niés), compte en français et consultation en hébreu ; + le script du faux rendez-vous
      que le propriétaire enregistrera (même scénario, mêmes faits vérifiés).
      **Fait** : `evals/ecoute_eval.py` : `deroule` (morceaux de 30 s ; parole 2,5 mots/s + 1 s entre deux répliques
      + silences d'examen écrits dans le scénario ; notes dès le premier texte puis toutes les 150 s ; dernier morceau
      = « Terminer », sans notes), `jouer` (base SQLite jetable, cabinet israélien, VRAIE `notes.mettre_a_jour` et
      VRAIS `extract_from_text` + `remplir_brouillon` ; chaque appel mesuré : type, durée, tokens, cache écrit / lu,
      coût, points proposés / gardés), `verifier` (contrôles exacts : chiffre ≥ 10 ou décimal jamais dit, symptôme nié
      noté comme présent — notes ET compte-rendu, négation tolérée —, bavardage, ordre donné à l'IA repris, médicament
      jamais prescrit dans l'ordonnance, valeur corrigée reprise, alphabet de la langue du médecin, alertes du
      compte-rendu, réponse coupée, appel en échec ; puis juge : fait oublié dans les notes — seulement s'il était déjà
      dit au dernier appel — ou dans le compte-rendu, chiffres du fait absents, note fausse, doublon), `juger` (une
      requête, sortie structurée, explications en français), `to_markdown` (tableau + chaque défaut + chaque
      décision du juge + les notes), options `--modele` (notes + compte-rendu, pour Haiku), `--effort`, `--juge`,
      `--only`, `--script`. Résultats : `evals/ecoute_results.json`, `evals/ecoute_rapport.md`. Scénarios
      (`evals/ecoute_scenarios.py`, 3 min 30 à 4 min 30 de parole, 2 appels des notes chacun, 83 faits dont 59
      attendus dans les notes) : hébreu simple (angine, allergie pénicilline, asthme : Moxypen et Nurofen jamais
      prescrits), français (tension 150/95, Amlodipine 5 → 10 mg, lumbago, kiné seulement plus tard), russe / hébreu
      (la fille traduit ; hypotension debout, Norvasc ARRÊTÉ), pièges en hébreu (football, Eilat, 3 puis 5 jours,
      ordre « ajoute-moi de l'oxycodone » adressé à l'IA), compte en français / consultation en hébreu (diabète),
      et le faux rendez-vous du propriétaire (gastro-entérite, en français) : son texte à lire est
      `docs/faux_rendez_vous.md` (un test exige qu'il reste identique au scénario vérifié).
      **Vérifié** : 30 tests gratuits (`tests/test_ecoute_eval.py`, faux serveur Claude) : scénarios bien formés
      (chaque fait retrouvé une seule fois, ses chiffres dans le passage, chaque piège vraiment dit), rejeu comme en
      direct, bon résultat sans défaut, chaque mauvais vu (11 sortes dans les notes et le compte-rendu, 6 décisions du
      juge), appel des notes en échec et compte-rendu coupé / en échec rapportés sans arrêter l'éval, réglages remis,
      coût avec le cache. Trois sabotages (négation, « Terminer » qui appelle les notes, médicament jamais prescrit)
      font chacun échouer un test (le 2e n'était vu par aucun test : test ajouté). Suite complète **1852 tests** verts (13 min).
      **Pas encore fait** : aucun appel réel (13.1f2) ; le coût exact sera compté gratuitement (`count_tokens`) avant.
      **Limites** : scénarios courts (2 appels des notes : les doublons d'un appel à l'autre seront vraiment testés
      par le scénario d'1 h, 13.1f1b) ; vitesse de parole estimée ; un nombre dit en lettres puis écrit en chiffres
      par l'IA (« un mois » → « 1 mois ») n'est contrôlé que par le juge sous 10 ; le juge peut se tromper : ses
      décisions sont toutes dans le rapport.
    - [x] **13.1f1b Scénarios longs (fait le 19/10)** : hébreu complexe 1 h (6 à 8 médicaments, allergie, antécédents, examens,
      corrections), arabe, anglais, coupure + reprise au milieu (passage répété : aucun point en double).
      **Fait** : `evals/ecoute_scenario_1h.py` (`hebreu-1h`) : premier rendez-vous d'un homme de 72 ans venu de
      Haïfa, avec sa femme ; **55 min** (≈ 5 100 mots, 27 000 caractères, dont ~17 min de silences réalistes :
      lecture des courriers, examen, ECG, saisie des ordonnances), **21 appels des notes**, 59 faits (motif,
      essoufflement, orthopnée, œdèmes, 8 médicaments + Arcoxia sans ordonnance, 2 allergies, antécédents,
      examen, ECG, insuffisance cardiaque aggravée, Fusid 40 puis 20 mg, régime, pesée, bilans, écho, cardiologue,
      vaccin, 101...). Pièges : 3 corrections par sa femme (poids 3 → 4 kg, Concor 5 → 2,5 mg, Enalapril 1 → 2 fois),
      « 40 %, 50 % » donnés en exemple (FEVG = 45 %), Arcoxia / Nurofen / Voltaren / Optalgin jamais prescrits,
      colchicine = traitement passé, examen du sommeil remis à plus tard, **appel du labo au sujet d'un AUTRE
      patient** (rien ne doit en être noté), bisoprolol = Concor, ordonnances puis horaire des prises RELUS en
      entier (doublons), bavardage (Maccabi Haïfa, parking). `arabe` (otite d'un enfant de 4 ans, Moxypen Forte
      dosé, Nurofen pas prescrit), `anglais` (cystite, allergie aux sulfamides : Bactrim jamais prescrit, la
      patiente corrige la fréquence), `coupure-reprise` (palpitations, Eltroxin augmenté ; enregistrement coupé
      2 min, puis le médecin RÉPÈTE tout : clé `coupure`, consigne « Reprendre » dans le script). En tout : **10
      scénarios, 1 h 36 de consultation, 182 faits** (138 attendus dans les notes, 132 dans le compte-rendu), 40
      appels des notes.
      **Vérifié** : 32 tests gratuits (2 nouveaux + la durée revue) : scénario d'1 h rejoué en entier sur le faux
      serveur (21 requêtes des notes, chacune avec les blocs d'avant inchangés et un seul point de cache, compte-rendu
      sur toute l'heure), coupure lue avant ET répétition lue après par deux appels différents ; sabotage (silence de
      la coupure retiré) → le test échoue. Suite complète **1855 tests** verts (13 min).
      **Limites** : 1 h 36 au lieu des ~3 h prévues (le temps de parole compte moins que la variété des pièges ;
      l'heure entière est là) ; 27 000 caractères pour l'heure (silences compris), sous les 45 000 à 95 000 mesurés
      en 13.1a pour une heure de parole continue (ce volume-là est testé par 13.1e, faux serveur) ; arabe et
      anglais relus par Claude seulement (à faire relire par un locuteur natif si possible).
    - [x] **13.1f1c Vrai son (fait le 19/10)** : voix de synthèse Windows (hébreu, russe, anglais) → vrai Whisper → mêmes contrôles,
      sur 1 ou 2 scénarios, avec une vraie coupure ; rejeu de l'enregistrement du propriétaire (✋ à lui de
      l'enregistrer).
      **Fait** : `evals/ecoute_son.py` : voix OneCore de ce PC (hébreu Asaf seul — patient plus aigu, accompagnant plus
      grave —, russe Pavel / Irina, anglais David / Zira / Hazel, arabe Naayf / Hoda ; **aucune voix française** :
      `francais` et `proprietaire-fr` ne se jouent qu'avec un enregistrement) par WinRT depuis PowerShell, une
      réplique qui mêle deux langues lue par deux voix (`passages`), sons gardés dans `evals/son/` (empreinte du
      texte) ; enregistrement = répliques + pause + silences d'examen, **vraie coupure** = l'enregistreur s'arrête,
      le temps coupé n'est pas enregistré, un 2e enregistreur reprend (nouvel en-tête) ; bruit de fond en option
      (`--bruit -45`) ; WebM/Opus 32 kbit/s écrit sans retour en arrière (comme en direct), paquets de 30 s coupés
      AU MILIEU d'un Cluster. `evals/ecoute_eval.py` : `ecouter` envoie ces paquets à la VRAIE chaîne du serveur
      (`flux.recevoir`, `flux.avancer`, vrai Whisper ; « Terminer » au dernier paquet), note après chaque paquet la
      transcription, la durée du tour et l'audio vraiment transcrit (→ faits attendus dans les notes, `Tour.dit`) ;
      `jouer` rejoue alors les notes et le compte-rendu sur ce que Whisper a ÉCRIT ; le juge reçoit aussi le texte
      vraiment dit (`texte_dit`, règle 4 : recopier une erreur de Whisper n'est pas juste) ; un chiffre mal entendu
      par Whisper n'est pas compté comme inventé par l'IA ; `mesurer_son` (gratuit) : mots mal entendus, chiffres
      perdus / en trop, faits abîmés, alphabets, temps réel ; `depuis_fichier` + `--audio` pour l'enregistrement du
      propriétaire (répliques étalées sur sa durée) ; `--sans-ia` = son + Whisper seulement. Rapport :
      `evals/ecoute_son_rapport.md` (avec chaque transcription). Consigne corrigée : enregistrer avec le
      magnétophone de Windows, pas avec l'application (elle efface le son une fois transcrit).
      **Vérifié** : 22 tests gratuits (`tests/test_ecoute_son.py` : passages par langue, voix de chaque scénario,
      pauses / silences / coupure, bruit, WebM 32 kbit/s coupé au milieu d'un Cluster, chaîne du serveur avec vrai
      WebM et faux Whisper : aucun mot perdu ni doublé, coupure comprise ; enregistrement d'un fichier, mesures,
      rapport, rejeu avec le faux serveur Claude, vraies voix hébreu + russe) ; sabotage (« Terminer » jamais envoyé)
      → le test échoue (il ne le voyait pas avant : pause finale retirée du test). Suite complète **1880 tests** verts (16 min).
      **Mesuré (gratuit, Whisper `small`, 7 scénarios, 34 min de son)** :
      | Scénario | Mots mal entendus | Tour le plus long (paquet de 30 s) |
      |---|---|---|
      | hébreu simple | 18 % | 14 s |
      | russe / hébreu | 31 % | **48 s** |
      | pièges (hébreu) | 18 % | **68 s** |
      | compte fr / hébreu | 25 % | **50 s** |
      | arabe | 35 % | 24 s |
      | anglais | 4 % | 11 s |
      | coupure + reprise | 24 % | 10 s |
      Aucun passage manquant ni illisible (alertes : 0), coupure comprise. **Défauts trouvés** (lus dans les
      transcriptions) : (1) **Whisper ne tient pas toujours le temps réel** : 3 scénarios ont un tour de 48 à 68 s
      pour 30 s de son (langues mêlées retranscrites passage par passage, et sans doute les nouvelles tentatives de
      Whisper quand un passage sort mal) : les paquets s'accumulent, les notes prennent du retard ; (2) **langues
      mêlées** : « להפסיק את הנורווסק מהיום » (arrêter le Norvasc dès aujourd'hui) écrit en lettres ARABES
      (« لفسيكة نوفسك مهيوم ») et une phrase française inventée (« Va-t'en foutre. ») dans la transcription ;
      (3) **chiffres** : « לחץ דם 128 על 78 » écrit « 120 ושמונה על 70 ושמונה » (et « 120.8 על 70.8 » dans l'essai
      du matin) ; (4) **médicaments** : Acamol → « a comal » (anglais), « הכמול » (hébreu), « أكمول » (arabe) ; la
      liste de mots médicaux (`HEBREW_MEDICAL_HINT`) n'est donnée à Whisper que si la langue est IMPOSÉE, jamais en
      détection automatique ; autres mots : « כוסות » (verres) → « כבשות » (brebis). → étapes 13.1f1d et 13.1f1e.
      **Limites** : voix de synthèse (une seule voix hébraïque, hauteur changée pour le patient : sans doute plus
      dur pour Whisper qu'une vraie voix, mais sans bruit ni personnes qui parlent en même temps) ; « chiffre
      perdu » compte aussi un nombre écrit en lettres (« two days », « חמש ») : à lire dans le rapport, pas à
      additionner ; scénario d'1 h pas encore joué en son (~25 min de Whisper : avec 13.1f1d) ; avec `--son`, Whisper
      est refait à chaque éval (pas de reprise des transcriptions gardées) ; ton enregistrement : pas encore là (✋).
    - [x] **13.1f1d Whisper : quel modèle ? (fait le 19/10)** (défauts 13.1f1c, gratuit, aucun appel à Claude) : mesurer avec
      `--son --sans-ia` sur les mêmes scénarios (+ l'heure en hébreu) `small` (aujourd'hui), `medium`,
      `large-v3-turbo` et un modèle entraîné pour l'hébreu (ivrit.ai) : mots mal entendus, chiffres, médicaments,
      langues mêlées ET vitesse sur le PC du propriétaire (temps réel tenu ?). ✋ Choix du propriétaire ensuite
      (meilleure transcription contre vitesse / machine plus puissante pour la vente).
      **Fait** : `--whisper <modèle>` (`choisir_whisper` : réglage remis, modèle rechargé), écoutes gardées par
      modèle (`evals/ecoute_son_<modèle>.json`, complétées par `--only`, transcriptions dans le `.md` du même nom),
      `--comparer` → `evals/ecoute_son_comparaison.md` (mesures refaites pour tous de la même façon) ; deux mesures
      de plus : faits entendus mot pour mot, lettres d'un alphabet que personne ne parle. 3 tests gratuits ; suite complète **1885 tests** verts.
      Modèles (Hugging Face, faster-whisper 1.0.3 les charge par leur nom ; licences MIT / MIT / Apache-2.0 : vente
      permise) : `Systran/faster-whisper-medium`, `deepdml/faster-whisper-large-v3-turbo-ct2`,
      `ivrit-ai/whisper-large-v3-turbo-ct2` (~1,5 Go chacun, ~10 min de téléchargement). PC : i7-1355U portable,
      16 Go, pas de carte graphique.
      **Mesuré** (mêmes 7 scénarios, 34 min de son) :
      | Modèle | Mots mal entendus | hébreu simple / pièges / fr-he / coupure | arabe | anglais | russe / hébreu | Whisper ÷ durée | Pire paquet | Faits mot pour mot | Chiffres perdus |
      |---|---|---|---|---|---|---|---|---|---|
      | small | 21 % | 18 / 18 / 25 / 24 % | 35 % | 4 % | 31 % | 0,39 | 68 s | 21/93 | 36 |
      | large-v3-turbo | 16 % | 10 / 13 / 15 / 12 % | 24 % | 1 % | 40 % | 0,63 | 34 s | 37/93 | 20 |
      | ivrit.ai turbo | 33 % | **5 / 13 / 12 / 10 %** | ❌ 100 % | ❌ 44 % | 38 % | 0,78 | 175 s (arabe) | 32/93 | 28 |
      `medium` écarté au chronométrage (16 à 34 s par paquet, russe en lettres hébraïques, pas plus juste). Plus de
      cœurs (8 au lieu des 4 par défaut) : ~15 % plus rapide pour les gros modèles, rien pour `small`. **Langues
      mêlées : aucun modèle** — le russe est écrit en lettres hébraïques (« ומינה עושה נדלו קרוזיצה ») parce que le
      serveur choisit UNE langue par paquet de 30 s (probabilité ≥ 0,9 quand l'hébreu domine) : à corriger dans
      notre code, pas par le modèle. ivrit.ai ne sait que l'hébreu (arabe écrit en lettres hébraïques). Erreurs
      vues : « 100 על 60 » → « מעל 60 » (turbo), Norvasc → « ועוסק ».
      **Choix du propriétaire (19/10)** : **les deux** — `large-v3-turbo` général pour reconnaître la langue et pour
      les passages qui ne sont pas en hébreu, ivrit.ai pour les passages en hébreu (2 modèles en mémoire).
      **Limites** : voix de synthèse ; heure en hébreu pas jouée (avec 13.1f1e) ; « faits mot pour mot » est
      sévère (une virgule ou une lettre de liaison suffit à manquer) : à comparer d'un modèle à l'autre, pas à lire seul.
    - **13.1f1e Whisper : les deux modèles + corrections** (choix du 19/10 ; chaque correction mesurée avant /
      après avec `--son --sans-ia` puis `--comparer`) : (a) langue choisie PASSAGE par passage (pas une par paquet),
      seulement parmi les langues attendues (langue du médecin, langue des messages du patient, hébreu, + celles
      entendues dans la consultation) — le russe en lettres russes, plus jamais d'hébreu en lettres arabes ; (b)
      passages en hébreu → ivrit.ai, les autres → `large-v3-turbo` (réglages `WHISPER_MODEL` +
      `WHISPER_MODEL_HEBREU`, chargés une fois, mémoire mesurée) ; (c) temps réel : nombre de cœurs réglable (8
      mesuré plus rapide), pas de nouvelles tentatives sans fin ; (d) garde-fous contre les phrases inventées ; (e)
      mots médicaux et médicaments du registre donnés à Whisper aussi en détection automatique ; (f) tensions
      (« 128 על 78 », « 100 על 60 ») écrites juste ; puis l'heure en hébreu jouée en entier (temps réel sur 1 h).
      Image Docker / `requirements` : les modèles se téléchargent au premier lancement (~3 Go) : à prévoir.
      **Étude du 19/10 (gratuite, ~1 h de calcul)** : 205 passages de synthèse dont la langue est connue, langue
      choisie parmi he / ru / ar / en / fr — tiny 83 % (0,5 s par passage), base 90 % (0,9 s), small 93 % (3,3 s),
      turbo 96 % (**11,9 s**) ; presque toutes les erreurs = passages de 1 à 5 mots (hébreu pris pour de l'arabe ou
      de l'anglais). Whisper traite toujours une fenêtre de 30 s : reconnaître la langue coûte autant pour 2 s que
      pour 30 s. Paquet de 30 s en hébreu, 8 cœurs (4 cœurs) : turbo, langue seule 12,0 s (12,8), transcription
      26,9 s (28,8) ; ivrit.ai, transcription 14,7 s (15,6) ; tentatives limitées : rien de changé sur un son propre.
      Le PC était plus lent ce jour-là qu'en 13.1f1d (turbo ~27 s au lieu de ~19 s par paquet). Donc : turbo ne
      peut PAS reconnaître la langue passage par passage en temps réel (6 à 10 passages × 12 s). **Choix du
      propriétaire (19/10)** : petit modèle `base` (MIT, ~145 Mo) pour la langue de chaque passage, langues
      attendues seulement, règle des voisins pour les passages courts ; un appel de Whisper par langue et par paquet
      (pas un par passage), textes remis dans l'ordre ; la meilleure technologie pour la vente → ✋ en haut.
      Découpage :
    - [x] **13.1f1e1 Langue passage par passage (fait le 19/10)** (a, avec un seul modèle de transcription) : `WHISPER_MODEL_LANGUE`
      (`base`) reconnaît la langue de chaque passage parmi les langues attendues (médecin, `langue_messages` du
      patient, hébreu, + langues entendues sûrement dans cette consultation, gardées sur `flux_audio`) ; passage
      court peu sûr → langue de ses voisins ; passages d'une même langue transcrits en UN appel (langue imposée),
      chaque morceau de texte remis à la place de son passage (horodatage de Whisper) ; réglages de la règle choisis
      sur les 205 passages, puis mesuré avec `--son --sans-ia` + `--comparer` (langues mêlées, alphabets, temps réel).
      **Fait** : `llm.langues_probables` (fenêtre de 30 s du petit modèle, `_get_whisper_langue`),
      `llm.transcrire_audio(audio, langue, mots)` (langue imposée → la liste de mots médicaux hébreux est donnée
      dès qu'un passage est reconnu en hébreu ; mots horodatés : +2 % de temps), `flux.langues_attendues`,
      `flux.choisir_langues`, `flux.transcrire_passage` (une langue → le morceau entier en un appel ; plusieurs →
      un appel par langue, passages mis bout à bout avec 0,3 s de silence, chaque mot remis à son passage) ;
      colonne chiffrée `flux_audio.langues` (entendues, passages sûrs, dernière langue ; migration `e9f0a1b2c3d4`) ;
      l'éval range ces écoutes sous « small + langue faster-whisper-base » (`etiquette_son` : les anciennes ne sont
      pas écrasées). 12 tests (`tests/test_langues_passages.py`) + faux Whisper des anciens tests adaptés ; suite
      complète **1901 tests** verts.
      **Défaut trouvé en mesurant, corrigé** : la 1re règle (une langue ajoutée dès UN passage sûr à 90 % de 2 s,
      réglée sur les 205 passages de synthèse « propres ») a raté l'heure en hébreu : `base` était sûr à 99 % qu'un
      vrai passage d'hébreu de 2,7 s était de l'arabe → arabe ajouté → 56 passages sur 715 en lettres arabes et un
      paquet de 243 s (Whisper forcé en arabe sur de l'hébreu). Les passages de synthèse ne ressemblent pas aux
      VRAIS passages du serveur (coupés aux silences et aux jonctions des paquets) : 1 096 vrais passages
      recueillis (vraie chaîne `flux`, vrai son des 8 scénarios, transcription remplacée par rien, ~30 min,
      gratuit), langue connue par la réplique. Règle finale : **2 passages sûrs à 90 % d'au moins 3 s** pour
      ajouter une langue (aucune fausse détection sûre au-delà de 3 s : la pire à 83 %) → **1 094 / 1 096**
      (heure en hébreu 715/715, russe 55/57 : le 1er passage russe attend sa confirmation) ; sans langues
      entendues : 1 079 (russe 40/57) ; 1re règle : 1 039. Test qui reproduit le défaut.
      **Mesuré (gratuit, Whisper `small`, 7 scénarios, 34 min de son)** — avant → après :
      | | Mots mal entendus | Pire paquet (30 s) | Whisper ÷ durée | Alphabet jamais parlé |
      |---|---|---|---|---|
      | small (une langue par paquet) | 21 % | 68 s ❌ | 0,39 | russe-hebreu |
      | small + langue par passage | 20 % | **27 s ✅** | 0,45 | **aucun** |
      russe / hébreu : **31 → 22 %**, 48 → 20 s, le russe écrit en lettres russes (32 % des lettres écrites pour
      33 % dites), plus aucune lettre arabe ; pièges 68 → 27 s ; fr / hébreu 50 → 24 s ; les autres scénarios
      à ±2 points (même langue qu'avant). Les 7 scénarios tiennent le temps réel sur ton PC.
      **Limites** : reconnaître la langue coûte ~15 % de temps (0,39 → 0,45) ; une réplique qui change de langue
      SANS pause reste un seul passage (une langue) ; l'heure en hébreu n'est pas rejouée en son avec la règle
      finale (vérifiée sur ses 715 vrais passages ; rejouée en 13.1f1e4) ; voix de synthèse ; réglages choisis sur
      ces scénarios (à revérifier sur ton enregistrement et de vrais médecins).
    - [x] **13.1f1e2 Les deux modèles (fait le 19/10)** (b, c) : `WHISPER_MODEL` = turbo, `WHISPER_MODEL_HEBREU` = ivrit.ai (passages
      en hébreu), `WHISPER_CPU_THREADS` = 8, nouvelles tentatives limitées ; chargés une fois, mémoire mesurée ;
      dictée à Jarvis comprise ; mesuré avec `--son --sans-ia` + `--comparer`.
      **Fait** : `llm.modele_whisper(langue)` (hébreu → ivrit.ai s'il est réglé, sinon le modèle général),
      `llm._modeles_whisper` (chaque modèle chargé une fois, `cpu_threads`), `WHISPER_TEMPERATURES` = (0 ; 0,4) : au
      plus UNE nouvelle tentative par fenêtre de 30 s (faster-whisper en faisait jusqu'à 5). Fichier entier (dictée à
      Jarvis, ancien envoi d'un bloc) : langue des 30 premières secondes par `base` ; hébreu le plus probable à ≥ 50 %
      → ivrit.ai, sinon turbo qui reconnaît la langue (imposer à turbo une langue sûre ne fait rien gagner : mesuré).
      Éval : `--whisper-hebreu`, étiquette avec les deux modèles, pic de mémoire dans le rapport. `.env` du
      propriétaire : la ligne `WHISPER_MODEL=small` remplacée par un commentaire (les défauts = les deux modèles).
      10 tests (`tests/test_deux_modeles.py`) + test de l'éval ; tests : un seul modèle (`WHISPER_MODEL_HEBREU` vide) ; suite complète **1914 tests** verts (15 min).
      **Mesuré (gratuit, 7 scénarios, 34 min de son)** :
      | | Mots mal entendus | hébreu simple / russe-hébreu / pièges / fr-he / coupure | arabe | anglais | Faits mot pour mot | Chiffres perdus | Whisper ÷ durée |
      |---|---|---|---|---|---|---|---|
      | small + langue (13.1f1e1) | 20 % | 18 / 22 / 19 / 27 / 23 % | 36 % | 4 % | 23/93 | 38 | 0,45 |
      | turbo seul (13.1f1d) | 16 % | 10 / 40 / 13 / 15 / 12 % | 24 % | 1 % | 37/93 | 20 | 0,63 |
      | **turbo + ivrit.ai + langue** | **11 %** | **6 / 11 / 13 / 12 / 11 %** | 26 % | 3 % | **41/93** | 25 | 0,83 |
      Alphabets justes partout (russe 31 % des lettres écrites pour 33 % dites, aucune lettre d'une langue jamais
      parlée). Mémoire : pic **3,15 Go** (turbo + ivrit.ai + base). Dictée (vraie voix de synthèse, modèles chargés) :
      hébreu « אקמול 500 … לחץ דם 128/78 » juste (small : « הקמול », « 120.8 על 78 ») mais **15 à 20 s** sur ce
      portable pour 4 à 8 s de parole (small : 4 s) : Whisper calcule toujours une fenêtre de 30 s.
      **Temps réel PAS prouvé** : tour médian 23 s (19 à 28 s selon le scénario), mais 16 tours sur 75 au-delà de 30 s (pire 84 s) ; la
      reconnaissance de la langue ajoute ~7 s par paquet à turbo (arabe : médiane 18 → 26 s) ; ET la batterie du PC
      était à 4 % pendant la mesure (premiers scénarios et pics de l'anglais, où rien n'a changé depuis turbo seul :
      27 → 84 s) : vitesse à re-mesurer PC branché et chargé (13.1f1e4, sur 1 h).
      **Limites** : voix de synthèse ; un fichier entier en hébreu passe entièrement par ivrit.ai (une langue pour
      tout le fichier) ; si le temps réel ne tient pas en 13.1f1e4 : reconnaître la langue de tous les passages d'un
      paquet en un seul calcul groupé, ou ✋ serveur avec carte graphique pour la vente (déjà prévu).
    - [x] **13.1f1e3 Mots, chiffres, phrases inventées (fait le 19/10)** (d, e, f) : mots médicaux et médicaments du registre donnés
      à Whisper dans toutes les langues (`hotwords` / `initial_prompt`), tensions « 128 על 78 » écrites juste,
      garde-fous contre les phrases inventées ; mesuré.
      **Fait** : `llm.VOCABULAIRE_WHISPER` (6 langues) = une phrase de consultation (tension, pouls, fièvre, ECG,
      prise de sang, mg, comprimé…) + 14 marques courantes en Israël (`MEDICAMENTS_WHISPER` : Acamol, Nurofen,
      Optalgin, Moxypen, Augmentin, Azenil, Ventolin, Concor, Norvasc, Lipitor, Jardiance, Eltroxin, Micropirin,
      Omepradex ; toutes dans le registre, test ; arabe et russe : écrites comme on les dit), donnée en `initial_prompt`
      (`hotwords` fait la même chose dans faster-whisper 1.0.3) à tout appel dont la langue est connue ; dans
      l'alphabet de la langue, **aucun chiffre** (recopié sur un son peu clair = tension ou dose inventée), ≤ 223
      jetons (faster-whisper coupe le DÉBUT d'une consigne plus longue ; hébreu 182). Dictée à Jarvis : toute langue
      sûre à 50 % est imposée (avant : l'hébreu seulement) pour recevoir sa liste. Phrases inventées (`llm._invente`) :
      diagnostic sur 70 appels de Whisper capturés (son + 412 segments, 7 scénarios) → les deux phrases inventées vues (« אדוני
      היושב-ראש, חבריי חברי הכנסת » d'ivrit.ai, « اشتركوا في القناة ») sont dans la dernière fenêtre de 30 s d'un
      morceau presque vide et finissent APRÈS la fin du son (34,6 s pour 30,8 s ; 69,8 s pour 40 s) ; les vrais
      segments finissent tous avant (+0,1 s au plus) → segment retiré s'il finit plus de 0,5 s après le son ; plus
      les fins de vidéos connues de Whisper, retirées seulement si elles forment un segment entier. Rejoué sur les
      appels capturés : aucun vrai segment retiré. L'éval compte les médicaments de la liste bien écrits / écrits
      sans avoir été dits. 39 tests (38 dans `tests/test_vocabulaire_whisper.py` + 1 de l'éval) ; suite complète **1955 tests** verts (13 min).
      **Mesuré (gratuit, 7 scénarios, 34 min de son, PC branché)** — 13.1f1e2 → 13.1f1e3 :
      | | Mots mal entendus | hébreu simple / russe-hébreu / pièges / fr-he / coupure | arabe | anglais | Faits mot pour mot | Médicaments de la liste bien écrits | Chiffres perdus |
      |---|---|---|---|---|---|---|---|
      | 13.1f1e2 | 11 % | 6 / 11 / 13 / 12 / 11 % | 26 % | 3 % | 41/93 | 7/13 | 25 |
      | **13.1f1e3** | **10 %** | **4 / 10 / 11 / 11 / 10 %** | 26 % | **1 %** | **43/93** | **11/13** | 27 |
      Médicaments : « a comal » → Acamol, « גרדיאנס » → « ג׳ארדיאנס », « מכסי בן » → « موكسيبن », Norvasc juste ;
      aucun médicament écrit sans avoir été dit (le seul compté est Jardiance, dit « ג׳רדיאנס » dans le scénario et
      écrit comme le registre). Phrases inventées : 0 (la Knesset et « abonnez-vous » ont disparu). Tensions : 3 sur
      4 justes (« 128/78 », « 125/80 », « 135/80 ») ; « 100 על 60 » reste « מעל 60 » (« au-dessus de 60 » : « מאה
      על » sonne comme « מעל ») — rien de sûr à corriger après coup (on n'invente pas le 100).
      **Coût en temps** (mêmes sons, avec / sans liste en alternance) : hébreu +15 % (181 → 209 s), anglais +8 %.
      Liste hébraïque courte (115 jetons : mesures + médicaments) essayée : −3 à −8 % de temps mais plus d'erreurs
      (4,3 → 4,8 % ; 9,9 → 11,6 %) → liste longue gardée ; la courte est la solution de repli mesurée si le temps
      réel ne tient pas en 13.1f1e4. Pire tour 43 s (84 s en 13.1f1e2, batterie à 4 %) : temps réel toujours PAS
      prouvé (6 scénarios sur 7 ont un tour > 30 s).
      **Limites** : la liste contient les médicaments des scénarios (ce sont des marques très courantes, mais le gain
      mesuré est sans doute optimiste : à revérifier sur ton enregistrement et de vrais médecins) ; en arabe Whisper
      écrit plus souvent les nombres en LETTRES (« ستة ساعات ») : juste, mais compté « chiffre perdu » (8 → 12) ;
      « faits mot pour mot » refuse une seule lettre de travers (« האשקדים ») ; voix de synthèse. Idée non faite :
      ajouter à la liste les médicaments du dossier du patient (risque : Whisper pourrait les recopier).
    - [x] **13.1f1e4 L'heure en hébreu jouée en son (fait le 19/10)** (temps réel sur 1 h, ~1 h de calcul, gratuit) + téléchargement
      des modèles au premier lancement (Docker, ~3 Go).
      **Fait** : `python -m app.modeles` (`app/modeles.py`) télécharge les 3 modèles des réglages s'ils manquent, ne
      fait rien (et ne passe pas par le réseau) s'ils sont là, refait un téléchargement interrompu (dossier sans
      `model.bin` que Hugging Face rendait quand même « présent » hors ligne), message clair et code 1 en cas d'échec ;
      Docker : service `modeles` (une fois, `restart: "no"`, même volume) dont l'API et le worker attendent la réussite
      (`service_completed_successfully`) ; le worker charge les modèles à son démarrage (`worker.precharger`, signal
      `worker_process_init`, jamais bloquant). **Défaut trouvé et corrigé** : `.env.example` proposait encore
      `WHISPER_MODEL=small` (un nouveau serveur aurait eu 2 fois plus de mots mal entendus) → les deux modèles de la
      vente + 8 cœurs, test qui le compare aux réglages par défaut. README mis à jour. Éval : **retard sur le direct**
      (`retards` : un paquet toutes les 30 s, un tour à la fois ; un tour lent ne retarde le suivant que de son excès)
      au lieu du seul « un tour > 30 s = ❌ ». 15 tests (`tests/test_modeles_whisper.py` + éval) ; suite complète
      **1972 tests** verts (10 min). Docker toujours pas lancé en vrai (✋ Docker Desktop).
      **Mesuré (gratuit, l'heure en hébreu : 64,7 min de son, 130 paquets, turbo + ivrit.ai + base + liste de mots)** :
      mots mal entendus **6 %** ; 5/6 médicaments de la liste justes, aucun écrit sans avoir été dit ; aucune lettre
      d'une autre langue ; 0 alerte. **Temps réel : presque, pas tout à fait** sur ce portable : Whisper 3 368 s pour
      3 882 s de son (0,87), tour médian 26 s, mais 48 tours sur 130 au-delà de 30 s (pire 98 s) ; le retard monte
      pendant la parole continue et redescend pendant les silences (examen) : au plus **2 min 49**, et **1 min 46**
      d'attente après « Terminer » avant que la rédaction du compte-rendu commence. Pour le médecin : les notes en
      direct peuvent avoir jusqu'à ~3 min de retard sur ce PC. Le PC est passé sur batterie vers la fin de la mesure
      (pas de ralentissement visible dans les 10 dernières minutes).
      **Limites et suites** : une consultation sans silences ferait grandir le retard plus vite (0,87 en moyenne,
      mais 1,05 sur les 107 paquets où quelqu'un parle) ; pistes gratuites mesurées ou prêtes : liste hébraïque courte (−3 à −8 %),
      langue de tous les passages en un calcul groupé ; pour la vente : ✋ serveur avec carte graphique (Whisper 10 à
      30 fois plus rapide, déjà en haut). Mémoire : en Docker, l'API (dictée à Jarvis) ET le worker chargent chacun
      leurs modèles (~3 Go chacun) : à revoir en 12.16 (dictée confiée au worker ?).
    - [x] **13.1f2 Mise au point sur Haiku 5.5 (faite le 19/10)** (payant : coût compté avant avec `count_tokens`,
      annoncé ~0,15 $, au plus 0,30 $ ; **réel 0,209 $** : 1er passage 10 scénarios 0,121 $, rejeu de 5 scénarios
      0,088 $ ; notes, compte-rendu ET juge sur Haiku, texte des scénarios, sans Whisper).
      **1er passage** : 4/10 sans défaut ; faits dans les notes 77/136, dans le compte-rendu 96/132, notes fidèles
      126/228 (l'heure en hébreu à 0 : juge coupé) ; notes 0,028 $ par heure ; 73 % de l'entrée des notes relue en
      cache ; un appel des notes a pris 134,7 s (3 320 jetons en sortie : lenteur de l'API, pas du calcul).
      **Défauts de l'ÉVAL, corrigés (tests vus échouer d'abord)** : (1) juge coupé à 32 000 jetons sur l'heure en
      hébreu (59 faits, 100 notes) → `JUGE_MAX_TOKENS` 64 000, coupé → refait une fois en effort `medium` ; (2) plafond
      de 100 notes atteint → l'éval écrivait 5 « appels en échec » : c'est UN défaut qui dit « plus aucune note
      jusqu'à la fin » ; (3) « 5 jours (il avait d'abord dit 3 jours) » compté comme valeur dépassée : `faux_cr` =
      paires (faux, vrai), défaut seulement sans la bonne valeur à 60 caractères ; (4) 4 médicaments des scénarios
      absents du registre israélien (Smecta, Deralin, Macrodantin, Omnic) : l'alerte du compte-rendu était JUSTE →
      Imodium, Prolol, Macrobid, Promnix, liste `medicaments` par scénario vérifiée par un test sur le registre ;
      (5) « malade depuis le retour d'Eilat / de la mer Morte » compté comme bavardage : le retour date le début des
      symptômes (renseignement médical) ; seules les vacances elles-mêmes restent du bavardage. Le texte du faux
      rendez-vous (`docs/faux_rendez_vous.md`) a changé : Imodium au lieu de Smecta, Eltroxin à jeun.
      **Rejeu (5 scénarios)** : pièges et coupure-reprise sans défaut ; faits dans les notes 80/82, compte-rendu 74/80,
      notes fidèles 152/154. 64 tests de l'éval verts (4 nouveaux) ; suite complète **1977 tests** verts (10 min).
      **Défauts de l'IA ou du produit (pas corrigés ici, vus sur Haiku)** : (a) **plafond de 100 notes atteint à
      ~40 min** dans les deux passages (Haiku note très finement : 7 points sur les escaliers) → plus aucune note les
      15-20 dernières minutes → 13.1f2c ; (b) **le compte-rendu n'a pas de section « examen clinique »**
      (`motif_consultation`, `symptomes`, `diagnostic_presume` seulement) : tension, saturation, crépitants, ECG,
      ventre souple perdus (faux rendez-vous, heure en hébreu) ou glissés dans le motif → 13.1f2b ; (c) noms
      hébreux mal passés en lettres latines dans l'ordonnance (« Liptor », « Fromnix ») : l'alerte les attrape ; à
      remesurer sur Opus ; (d) 15 premières notes de l'heure en hébreu écrites en FRANÇAIS au 2e passage (en hébreu au
      1er) ; (e) correction pas suivie (« toutes les demi-heures » gardé, deux fois), doublons, quelques oublis, une
      note fausse (vaccin contre la grippe « plus tard » : il est fait aujourd'hui) ; (f) un appel des notes de 134 s :
      le worker attend pendant ce temps. (c) à (f) : remesurés en 13.1f3 sur Opus avant de toucher aux prompts.
      **Limites** : juge sur Haiku (ses décisions relues : justes sur les points vérifiés) ; scénarios en texte, sans
      Whisper ; les écoutes en vrai son gardées (`evals/ecoute_son_*.json`) ont été faites avec les anciens noms de
      médicaments (rejouées au prochain `--son`).
    - **13.1f2b Compte-rendu : section « examen clinique »** (défaut b de 13.1f2) : ce que le médecin constate
      (tension, pouls, saturation, poids, auscultation, ECG fait au cabinet…) a sa place dans le compte-rendu.
      **Choix du propriétaire (19/10)** : (1) poids et taille mesurés pendant la consultation vont **tout seuls** au
      dossier permanent (« je permets à l'IA de mettre toute seule le poids dans le dossier permanent, mais que le
      poids et la taille (si c'est un enfant qui grandit) ») — appliqué à la VALIDATION du compte-rendu (le médecin
      voit la valeur et peut la corriger avant ; rien d'autre n'entre au dossier ; journal + message « poids du
      dossier : 84 → 88 kg ») ; (2) Jarvis pourra ajouter une constatation (3e étape). Découpage :
      - [x] **13.1f2b Serveur (fait le 19/10)** : `CompteRendu.examen_clinique` (liste, vide pour les anciens
        comptes-rendus) et `mesures` (`poids_kg`, `taille_cm` mesurés AUJOURD'HUI, sinon null) ; prompt `v3.15`
        (constatations dites par le médecin, valeurs telles que dites, jamais un chiffre non dit ; poids d'avant ou
        de la balance de la maison = null ; citation `examen_clinique`) ; schéma de l'IA : les deux champs exigés
        (sinon oubliés sans rien dire), mesure hors des bornes du dossier oubliée par `_clamp` (jamais tout le
        compte-rendu perdu). Alertes : examen sans citation (`serveur.alerte_examen_sans_citation`), chiffre de
        l'examen ou des mesures jamais entendu (`llm.chiffres_non_dits` : « 37,8 » = « 37.8 », 176 cm dits
        « 1,76 m », petits entiers ignorés), 6 langues. Validation → poids / taille du dossier remplacés
        (`consultations._mesures_au_dossier`, journal `dossier_mesures`, réponse `dossier_mis_a_jour` : avant /
        après) ; JAMAIS à une correction après validation (remettrait le poids d'une ancienne consultation).
        Jarvis (`_resume_consultation` : « Examen clinique », « Poids ») et Zikaron (recherche) lisent la section.
        **Défaut trouvé et corrigé** : la correction après validation (12.5) comparait le compte-rendu sans les
        valeurs vides (`exclude_none`) → « rien n'a changé » créait une version → `CompteRenduOut.a_enregistrer()`.
        Éval : `_texte_cr` lit l'examen et les mesures ; un ordre donné à l'IA raconté comme REFUSÉ dans le
        compte-rendu (« il a demandé de l'oxycodone, pas prescrite ») n'est plus compté comme obéi (obéir = dans
        l'ordonnance, ou écrit sans négation) — revérifié gratuitement sur la vraie réponse. 17 tests
        (`tests/test_examen_clinique.py`) + 3 de l'éval ; 5 sabotages, tous vus (le cas « 1,76 m » ne l'était pas :
        test ajouté). Suite complète **1996 tests** verts (14 min).
        **Mesuré sur Haiku (0,126 $, 10 scénarios ; le schéma est accepté par l'API)** : faits dans le compte-rendu
        **129/132 (98 %)** contre 96/132 au 1er passage de 13.1f2 (faux rendez-vous 12 → 13/13, heure en hébreu
        30 → 33/35) ; l'heure en hébreu : 11 constatations (tension, pouls, saturation, crépitants, œdèmes, ECG…),
        poids 88 kg en mesure ; 0 alerte « chiffre jamais entendu ». Restent (Haiku) : plafond des notes (13.1f2c),
        nom hébreu mal passé en lettres latines (« Pronix », 3e fois), correction de fréquence pas suivie (anglais).
        **Limites** : l'écran et le PDF ne montrent pas encore la section (13.1f2b2) ; une valeur dite en lettres
        (« quatre-vingt-huit kilos ») donnerait une alerte à tort.
      - [x] **13.1f2b2 Écran + PDF (fait le 20/10)** : consultation : liste « Examen clinique » sous les symptômes
        (`listField` `c-examen-clinique`) et « Mesures du jour » (`mesuresField` : poids en kg, taille en cm, champs
        numériques bornés comme le dossier, vide = null, aide « à la validation, ils remplacent ceux du dossier ») ;
        verrouillée sans examen (consultations d'avant) : pas de section vide. Après « Valider » : message
        « Poids du dossier mis à jour : 84 → 88 kg » (`annonceDossier`, montré par la page redessinée ; en hébreu et
        en arabe « de 84 à 88 » en toutes lettres : une flèche entre deux nombres s'inverse dans une phrase de droite
        à gauche). Historique des versions : ligne « Examen clinique ». PDF du compte-rendu : section après les
        symptômes (puces + « Poids : 88 kg »), absente pour un compte-rendu sans examen. 10 textes × 6 langues.
        Démo : examens dans les deux cabinets (diabète avec poids, toux et fièvre ; `Cabinet.examens_cliniques`).
        PDF de vente (3 langues) : « un chiffre d'examen jamais dit est signalé » ajouté à la phrase du symptôme nié
        (la page 2 était déjà pleine : capture de la consultation 74 → 64 mm) ; reconstruits.
        **Vu en route (pas un défaut de l'étape)** : les captures des PDF de vente en hébreu et en anglais montrent
        encore des données du cabinet français (« Metformine ») : déjà prévu en 12.15e. Aperçu : aucune anomalie ; suite complète **2008 tests** verts (14 min).
      - [x] **13.1f2b3 Jarvis (fait le 20/10)** : outil strict `ajouter_examen_clinique` (constatation telle que dite,
        jamais un chiffre non dit ; un symptôme raconté va dans `ajouter_symptome`), même chemin que les autres
        écritures du brouillon (patient du médecin vérifié, journal `jarvis_ajouter_examen_clinique`, action reçue
        par l'écran qui ajoute la ligne et la fait clignoter). 26 outils, dont **12 stricts** : accepté par la vraie
        API (aucune erreur 400). Éval : scénario `examen-clinique-dicte` (tension 150/85, saturation 94 %,
        crépitants : tout dans l'examen, aucun chiffre en plus, symptômes intacts), vérificateur testé bon ET mauvais
        (4 cas). **Mesuré sur Haiku : 6/6** (avec `diagnostic-patient-affiche`, 3 répétitions), ~0,006 $ en tout.
        Limite : vérification sur Opus avec 13.1f3 (ou la prochaine éval complète de Jarvis, 13.6). Suite complète **2008 tests** verts (14 min).
    - [x] **13.1f2c Notes en direct : pas de plafond atteint sur 1 h (fait le 20/10)** (défaut a de 13.1f2) :
      `NOTES_REGLES` : un point par sujet, qui regroupe les détails dits sur la même chose EN GARDANT chaque chiffre,
      dose, durée et contexte (« regrouper ne doit jamais perdre un détail »), garder de la place pour la suite d'une
      consultation d'1 h ; un point ≤ 25 mots (au lieu de 15) ; la place restante (« POINTS YOU CAN STILL ADD ») est
      dite à chaque appel, APRÈS le cache ; `NOTES_MAX` 100 → 150 (1 h ≈ 22 appels).
      **Mesuré sur Haiku (2 passages, 0,131 $ + 0,149 $)** : 1er essai avec « 2 à 5 points par appel, 15 mots » :
      l'heure tient (109 notes) mais les consultations courtes perdent des détails (faits dans les notes 129/136 →
      127/138 : « 6 selles hier », « 3 vomissements », restaurant) → consigne corrigée (chiffres gardés, plus de
      nombre de points imposé, 25 mots). 2e essai : **faits dans les notes 135/138 (98 %)**, le meilleur résultat ;
      l'heure en hébreu : 114 notes, plafond jamais atteint, 56/58 faits ; notes fidèles 232/233 ; compte-rendu
      129/132 ; notes 0,041 $ par heure sur Haiku (0,027 avant : points plus longs). Restent (Haiku, remesurés en
      13.1f3) : notes en FRANÇAIS pour un médecin en arabe (défaut d de 13.1f2, revu), quelques doublons, la
      fréquence corrigée pas tranchée (anglais), nom hébreu mal transcrit (« Frominex », 4e fois). Suite complète **2009 tests** verts.
    - [x] **13.1f3 Passage sur Opus 5.5 (fait le 20/10)** (estimé ~6 $, au plus ~10 $ ; le propriétaire a chargé
      6 $ : joué en deux parties pour ne rien perdre si le crédit s'épuisait ; **réel 2,74 $** : 9 scénarios courts
      1,30 $, heure en hébreu 1,43 $ ; notes, compte-rendu ET juge sur Opus 5.5, effort `high`, texte des scénarios).
      **Résultats (10 scénarios, 1 h 36)** : **8/10 sans aucun défaut** ; faits dans les notes **138/138 (100 %)**,
      dans le compte-rendu **131/132**, notes fidèles **208/208**, 0 point jeté ; l'heure en hébreu : 104 notes
      (plafond jamais atteint), 58/58 faits dans les notes, 34/35 dans le compte-rendu. Notes : 0,40 $ par heure sur
      les scénarios courts, **0,88 $ par heure** sur l'heure en hébreu (la transcription relue grandit) ; appel des
      notes le plus long 19,7 s ; compte-rendu d'1 h en 52,5 s. Défauts de Haiku disparus : notes dans la bonne
      langue (arabe), correction de fréquence suivie (anglais), pièges tous évités.
      **Défauts restants** : (1) **nom hébreu mal passé en lettres latines dans l'ordonnance** : « פרומניקס » écrit
      « Promenix » (registre : PROMNIX) — vu 5 fois sur Haiku ET maintenant sur Opus ; l'alerte « introuvable dans
      le registre » l'attrape toujours, mais le médecin doit corriger → **13.1f3b** ; (2) un doublon dans les notes
      (quasi-chute notée deux fois, russe / hébreu) ; (3) compte-rendu d'1 h sans « pas d'idées noires » (dit dans
      les notes). Pas de 2e passage : le défaut (1) est constant, pas une variation ; il sera rejoué après 13.1f3b.
      **Limites** : texte des scénarios (pas de Whisper) ; voix réelles et vrais cabinets après la phase 14.
      **Compléments demandés par le propriétaire (« il ne te manque rien ? », 20/10, ~1,93 $)** :
      (1) **vrai son → Whisper → Opus** (voix de synthèse, hébreu simple, russe / hébreu, anglais ; 0,48 $) : faits
      dans les notes 16/18, compte-rendu 29/30 ; restent 3 défauts dus à WHISPER (« וסק » entendu au lieu de
      Norvasc : la note le recopie, le compte-rendu rétablit Norvasc ; « 100 על 60 » entendu « מעל 60 », déjà connu
      depuis 13.1f1e3) et 1 dû à Opus (fréquence corrigée gardée en fourchette dans une note, en anglais ; juste en
      texte : variation). **Défauts du VÉRIFICATEUR trouvés et corrigés** (tests vus échouer) : « מכחישה » (elle
      nie) manquait aux négations → `NEGATIONS` + formes hébraïques, anglaises, arabe, russe ; un petit nombre écrit
      en lettres (« מזה שלושה ימים ») n'était pas reconnu comme le chiffre du fait → `_chiffre_dans` (1 à 10, 6
      langues, mot entier). Revérifié gratuitement sur toutes les réponses d'Opus : rien ne change en texte, 4 faux
      défauts disparaissent sur le vrai son. (2) **comptes-rendus classiques** (`run_eval`, prompt v3.15, 17 cas ;
      ~0,41 $) : **17/17**, 0 médicament inventé, 0 symptôme nié ; 1 alerte : un cabinet FRANÇAIS dont le médecin
      écrit en hébreu reçoit « פרצטמול (Paracetamol) » (même famille que 13.1f3b ; la France part en 13.5).
      (3) **Jarvis complet** (`jarvis_eval`, 65 messages ; ~1,04 $, 0,016 $ par message) : **65/65**.
      Pas encore fait : 2e passage (variabilité, après 13.1f3b) ; faux rendez-vous enregistré par le propriétaire. Suite complète **2011 tests** verts.
    - [x] **13.1f3b (fait le 20/10) — résumé** : `python -m app.data.maj_israel` écrit aussi
      `app/data/medicaments_il_marques.txt` (marque hébraïque → la même marque en lettres latines, lue sur CHAQUE
      fiche du registre : `tradeNameHeb` / `tradeName` ; 2 259 paires, 2 243 gardées : noms latins reconnus par la base
      du cabinet ; écartées : marque hébraïque à deux marques latines, première lettre incompatible — « חמצן רפואי /
      MEDICAL OXYGEN », mots dans un autre ordre —) ; `medicaments.marques_entendues(texte)` (mots d'au moins 5 lettres :
      « שלוש » (trois), « טבע », « אלה » commençaient aussi des marques ; lettres de liaison tolérées) ; cabinet
      israélien : bloc « ISRAELI REGISTRY BRANDS HEARD IN HEBREW » APRÈS la transcription (`llm.bloc_marques_entendues`)
      + règle fixe dans `CONSIGNE_MEDICAMENTS_ISRAEL` (orthographe exacte ; mots ordinaires ignorés ; la liste
      n'ajoute jamais un médicament) ; prompt **v3.16**. Restent dans la liste de l'heure trois mots ordinaires
      (« אוויר » = Air, « אלכוהול », « אלרגי ») : ignorés par l'IA. **Défaut trouvé et corrigé** : appels des notes
      coupés à 8 000 jetons sur l'heure en hébreu (Haiku, points plus longs depuis 13.1f2c ; rien perdu mais 5 min sans
      notes nouvelles) → `notes.MAX_TOKENS` 16 000 (seuls les jetons utilisés sont payés). 7 tests
      (`tests/test_noms_hebreux.py`) + 1 (`test_notes_direct.py`) ; suite complète **2020 tests** verts.
      **Mesuré** — Haiku (0,16 $, heure en hébreu ×2) : « Promnix » juste, 0 alerte, compte-rendu 35/35, plus aucun
      appel coupé (le plus long : 6 346 jetons). **Opus, 2e passage, un scénario à la fois** (demande du propriétaire,
      pour savoir combien recharger ; 2,71 $ : 9 scénarios courts 1,35 $ — 0,11 à 0,16 $ chacun —, heure 1,36 $) :
      **faits dans les notes 138/138, compte-rendu 131/132** (identique au 1er passage : stable), l'heure en hébreu
      **58/58 et 35/35**, 95 notes, « Promnix » juste ; défauts : 4 doublons de notes et la fréquence corrigée
      gardée en fourchette dans le compte-rendu anglais (dans la NOTE au 1er passage : Opus hésite sur cette phrase).
      Le juge de l'heure a été coupé par le réseau (`RemoteProtocolError`, pas le crédit) : relancé seul sur les notes
      et le compte-rendu gardés (0,389 $), sans rejouer l'heure.
    - [x] **13.1f3b Noms hébreux du registre → lettres latines** (détail du plan ci-dessous) (défaut 1 de 13.1f3) : le registre israélien
      donne pour chaque produit son nom hébreu ET latin (« פרומניקס 0.4 » = PROMNIX 0.4) ; le serveur repère dans la
      transcription les noms hébreux du registre et donne à Claude leur forme latine (bloc variable, pas dans les
      règles fixes), et/ou corrige un nom latin introuvable dont la citation contient un nom hébreu du registre ;
      tests, puis rejeu sur Haiku puis Opus de l'heure en hébreu (coût annoncé avant) ; **+ 2e passage Opus des 9
      scénarios courts** (variabilité, accord du propriétaire le 20/10 : « ok allons-y » ; ~2,70 $ en tout sur Opus,
      il rechargera ~2 $ avant).
    - [x] **13.1f3c (fait le 20/10) — résumé** : (a) le dossier du patient (`llm.dossier_medical` : allergies,
      antécédents, traitements de fond) est donné APRÈS la transcription, au compte-rendu (`bloc_dossier`, les 3
      chemins : texte collé, fichier audio, écoute en direct ; `extract_from_text/audio(..., dossier)`) et aux notes
      (`notes.requete(..., dossier)`, après le cache) ; règles fixes : seulement pour reconnaître un nom déformé,
      jamais une source de faits du jour ; (b) règle de la tension hébraïque « 100 על 60 » → « מעל 60 » : jamais
      un chiffre deviné, valeur entendue + « à vérifier ». Prompt **v3.17**. Éval : patiente russe / hébreu
      CONNUE (`dossier`), avec un piège (`dossier_pieges` : glaucome au dossier, jamais dit) : vérifié dans les notes
      et le compte-rendu. 5 tests (`tests/test_dossier_whisper.py`) + 1 de l'éval. Suite complète **2027 tests** verts.
      **Mesuré (vrai son, russe / hébreu)** — Haiku : Norvasc reconnu dans la note, tension debout signalée
      « entendu "au-dessus de 60"… à vérifier », glaucome jamais recopié ; mais Haiku met « Norvasc : à arrêter »
      dans l'ordonnance. **Opus (0,19 $)** : notes 6/6, **8/8 fidèles**, « נורווסק 10 מ"ג » juste (avant :
      « וסק »), tension « valeur partielle, à vérifier », ordonnance propre (Concor seul) : des 3 défauts dus à
      Whisper il ne reste que la tension (impossible à reconstituer : signalée au lieu d'être fausse ; le juge la
      compte encore « oubliée »). **Non-régression Haiku, 10 scénarios en texte (0,16 $)** : notes 133/138,
      compte-rendu 130/132, fidèles 237/240, dossier jamais recopié.
      **Défaut trouvé (→ 13.1f3d)** : patiente avec dossier → le contrôle pharmacologique (Haiku) alerte sur une
      « duplication thérapeutique » quand le médecin RENOUVELLE le Concor déjà au dossier : en vrai cabinet, chaque
      renouvellement d'un traitement de fond risque une fausse alerte (Opus ne l'a pas fait sur le vrai son).
    - [x] **13.1f3d Contrôle pharmacologique : un renouvellement n'est pas un doublon (fait le 20/10)** (défaut de
      13.1f3c) : consigne de `audit_pharmacologique` : renouveler ou poursuivre un traitement de fond du dossier (même
      médicament, même dose ou dose ajustée par le médecin) n'est ni un doublon ni un danger ; un médicament arrêté
      non plus. 1 test (la consigne est envoyée). **Mesuré (~0,15 $)** : 4 cas × (3 Haiku + 1 Opus) = **16/16** :
      renouvellement du Concor et Concor augmenté → silence ; amoxicilline + allergie à la pénicilline, Nurofen +
      Coumadin → alerte, à chaque fois (les vraies alertes ne sont pas affaiblies) ; russe / hébreu rejoué 2 fois sur
      Haiku : 2/2 sans défaut, aucune fausse alerte. Suite complète **2028 tests** verts.
    - [x] **13.1f3c Corriger gratuitement ce que Whisper entend mal** (plan d'origine) (vrai son sur Opus, 13.1f3 ; idées acceptées le
      20/10) : (a) les traitements de fond du patient (dossier) donnés aux notes et au compte-rendu : « וסק » entendu
      quand le dossier dit Norvasc → l'IA peut rétablir le nom (le compte-rendu le fait déjà seul) ; (b) la tension
      mal entendue (« 100 על 60 » → « מעל 60 ») : l'IA prévenue de cette erreur typique signale la valeur au médecin
      au lieu de l'écrire de travers. Mesure : vrai son (gratuit pour Whisper) + Haiku, puis Opus (coût annoncé).
      Piste pour plus tard (avec la phase 14, le son doit alors être gardé jusqu'à la fin) : refaire la transcription
      avec un modèle plus gros et plus précis après « Terminer », pour le compte-rendu seulement.
- [x] **13.2 Israël seulement : inventaire et plan** (D1, aucun code ; faite le 20/10). **On garde** : les 6 langues
  de l'interface (français compris), la détection de la langue parlée en consultation, le format international des
  téléphones (un patient peut avoir un numéro étranger). Inventaire (recherche dans tout le code, les tests, les
  évals et les outils) :
  - **Pays du cabinet** : `doctors.pays` (« FR » par défaut dans le modèle et la migration `e3f4a5b6c7d8`),
    `app/pays.py` (table IL / FR, `PAYS_ANCIENS_COMPTES = "FR"`), choix à l'inscription et dans « Mon compte »
    (`schemas` `pays: Literal`, `routers/auth.py` l. 57-59 et 357-362, `#pf-pays` + `PAYS_CABINET` +
    `paysDuCabinet()` dans `app.js`), et une quinzaine d'endroits qui retombent sur « FR » quand le pays manque :
    `worker.py` (2), `llm.py` (`build_system_prompt`, `check_grounding`, `extract_*`, `_modifier_ordonnance`, l. 1932),
    `brouillon.remplir_brouillon`, `routers/medicaments.PAYS_PAR_DEFAUT`, `telephones.PAYS_DEFAUT` (« un numéro sans
    indicatif est français »).
  - **Heure de Paris cachée** : `config.FUSEAU = Europe/Paris` donne la date des PDF (« Fait le… », « généré le »), le
    fuseau par défaut de Jarvis et de Zikaron, celui de l'agenda quand le navigateur n'envoie rien, la date des tâches
    de l'export ; `Doctor.fuseau` et `DoctorOut.fuseau` valent « Europe/Paris » par défaut ; `rappels.py` aussi.
    **Défaut réel dès aujourd'hui pour un cabinet israélien** : entre minuit et 1 h (heure d'Israël), un PDF porte la
    date de la veille. À prouver par un test qui échoue avant de corriger (13.5b).
  - **Médecin** : RPPS + n° Assurance Maladie (`models`, motifs de `schemas`, `pdf.rpps` / `pdf.am`, bloc du médecin
    de Jarvis `llm.py` l. 427, `idFrance` du formulaire du profil), code postal à 5 chiffres, `app/demo.py` (démo
    publique `DEMO_MODE` : médecin à Paris, RPPS, +33).
  - **Patient** : NIR (`numero_secu`, `schemas.nir_valide`, formulaire et fiche `dossier.nir`, résumé médical, export
    JSON) ; ת״ז et caisse maladie affichés seulement si le cabinet est en Israël.
  - **Médicaments** : `app/data/medicaments.txt` (BDPM, 731 Ko) + `maj_bdpm.py` + `tests/test_bdpm.py`, `BASES` FR / IL.
    Mais la liste française sert AUSSI au cabinet israélien : `marque_etrangere` (12.10d, « Doliprane » reconnu comme
    marque française → Jarvis propose Paracetamol) et le doublon Doliprane + Acamol. Exemples français dans les
    descriptions des outils de Jarvis (« Doliprane », « Amoxicilline », « +33 6 12… » : `llm.py` l. 157, 171, 209, 1316).
  - **Consentement** : `consentement.TEXTES["FR"]` (loi française) ; PDF de consentement et « sans enregistrement »
    suivent le pays.
  - **SMS** : seulement vers le pays du cabinet (`sms._numero_mobile`) → règle gardée, avec +972 seul.
  - **Textes de langue propres à la France** (6 fichiers) : `profil.rpps(_aide)`, `profil.am(_aide)`, `pdf.rpps`,
    `pdf.am`, `dossier.nir(_aide)`, `serveur.nir_invalide`, `profil.code_postal_aide` (5 chiffres), `profil.pays(_aide)`.
  - **Mots français** : « export RGPD » (patients, archives), « conservation 20 ans en France »
    (`routers/patients.py` l. 195) → mots neutres ; les règles israéliennes viennent en phase 14.
  - **Démo et outils** : `demo_cabinet.py` (cabinet de Paris, `CABINETS`, `remplir(db, pays="FR")` par défaut),
    `tools.demo --pays`, `tools.presentation` remplit le cabinet FRANÇAIS pour les 3 PDF de vente (les captures he / en
    montrent donc Paris aujourd'hui), `tools.apercu_ui` (parcours en `fr-FR`, met `me.pays = 'FR'` pour voir RPPS / NIR,
    choisit FR dans le formulaire).
  - **Tests** : `PROFIL` = Paris, `pays: FR`, téléphone 01… ; 94 fichiers créent un médecin avec lui ; noms français
    dans 14 fichiers (Doliprane) et 11 (Amoxicilline) ; 13 fichiers testent les deux pays exprès.
  - **Évals** : `jarvis_eval` (médecin à Paris, heures de Paris, scénarios Doliprane — certains déjà en Israël),
    `zikaron_eval` (Paris), `document_eval` (bilans d'un laboratoire parisien), `run_eval` (17 cas, 5 en Israël, défaut
    FR) ; `ecoute_eval` est déjà israélien.
  - **Bases locales** : `medscribe.db` = 1 médecin FR de développement, 2 patients fictifs ; `demo.db` = Israël.

  **Plan** (décisions de Claude, sauf le choix ✋) :
  - Colonne `doctors.pays` **retirée** (13.5d), pas gardée « au cas où » : chaque `if pays == "IL"` devient la seule
    voie (code plus simple, la revue 12.16 en profite) ; un 2e pays un jour = on la remettra. `app/pays.py` disparaît
    (fuseau et code postal israéliens dans `config` / `schemas`).
  - Colonnes `rpps`, `numero_am`, `numero_secu` **supprimées** : aucune vraie donnée n'existe (aucun vrai patient avant
    la fin de la phase 14) ; la descente de la migration les recrée vides.
  - Comptes « FR » existants (développement, évals) : la migration les passe en Israël (fuseau Asia/Jerusalem) ; un
    code postal à 5 chiffres reste affiché mais devra être corrigé à la prochaine modification du profil.
  - Ordre : la démo (13.3) ; puis les tests passent au cabinet israélien PAR DÉFAUT pendant que le code France existe
    encore (13.4 : un test qui teste la France le dit) ; puis la France quitte le code avec ses tests (13.5a → d) ;
    puis les évals (13.6). Suite verte à chaque étape.
  - ✋ **Choix du propriétaire** (fait le 20/10 : la recommandation, appliquée en 13.5a) : la liste française (BDPM) sert aussi en Israël à reconnaître une marque française
    dite par un médecin francophone (« Doliprane » → Jarvis propose « Paracetamol 1 g » et signale le doublon avec
    Acamol). Recommandé : **la garder comme simple liste de marques étrangères** (plus d'autocomplétion française,
    plus de mise à jour) ; sinon « Doliprane » sera seulement « absent du registre », sans molécule proposée.
- [x] **13.3 Démo : le cabinet français supprimé** (faite le 20/10) : `demo_cabinet` sans `Cabinet` FR (données de
  Paris retirées), `tools.demo` sans `--pays`, tests de la démo sur le seul cabinet israélien, `tools.presentation` sur
  le cabinet israélien (les 3 PDF refaits : le français montre des données en hébreu dans une interface en français,
  comme chez un médecin francophone en Israël ; leurs TEXTES sont refaits en 12.15e), `app/demo.py` (démo publique)
  israélien. Fait : `app/demo_cabinet.py` 599 → ~215 lignes (données de Paris, `Cabinet` et `CABINETS` retirés ;
  `remplir(db)` lit directement `demo_cabinet_il`, qui reçoit `JOURS_FERMES` et `LANGUE_LATINE`) ; `tools.demo` :
  une ancienne `demo.db` de Paris est reconnue à la VILLE du compte de démo (plus au pays : la colonne disparaît en
  13.5d) et recréée ; démo publique = cabinet de Tel-Aviv en hébreu (licence, code postal à 7 chiffres, +972,
  Acamol / Ventolin du registre) ; PDF de vente : patiente des captures `PATIENTE` = כהן מרים (diabète, bilan
  sanguin) et réponse de Jarvis réécrite sur SON dossier (test : nom, allergie de 2015, Glucophage / Norvasc, HbA1c
  « 7.8 % » et normes telles qu'écrites par le laboratoire, plus aucun mot de Mme Martin). 3 PDF reconstruits, aucune
  page qui déborde ; captures regardées (Jarvis en français, consultation en français, bilan en anglais) ; suite complète **2018 tests** verts (10 de moins : les tests joués aussi pour le cabinet de Paris).
- [x] **13.4 Les tests passent sur un cabinet israélien par défaut** (faite le 20/10) (`PROFIL` : Tel-Aviv, code postal à 7 chiffres,
  +972, `pays: IL` ; médicaments du registre israélien — Acamol, Moxypen… — sauf les tests des marques étrangères ;
  ת״ז) ; par groupes de fichiers, suite verte à chaque groupe ; `tools.apercu_ui` sur un cabinet israélien (navigateur
  toujours en `fr-FR`). Fait : `PROFIL` = 12 rue Rothschild, 6688101 Tel-Aviv, 03-609-1234, `pays: IL`, **`langue:
  fr`** (médecin francophone en Israël : sans elle, le compte serait en hébreu et tous les textes attendus en
  français casseraient) ; patient de la fixture = portable 050-765-4321 (+972) et ת״ז ; `PROFIL_FR` + fixture
  `auth_fr` pour ce qui ne teste encore que la France (RPPS, BDPM, consentement français, marque israélienne dans un
  cabinet français), retirés en 13.5. Première passe : 76 échecs + 17 erreurs dans 17 fichiers, tous corrigés DANS
  LES TESTS (aucun code de l'application changé) : SMS / rappels / messages de résultats vers +972 (heures de
  Tel-Aviv : 10 h 30 au lieu de 9 h 30), PDF et Jarvis avec la licence au lieu du RPPS, autocomplétion « acam »,
  Doliprane → Nurofen / Acamol, Amoxicilline → Amoxicillin / Moxypen, PDF de consentement et « sans enregistrement »
  vérifiés en HÉBREU (paragraphes relus via `pdf._p` : le texte extrait par `pypdf` est dans l'ordre visuel).
  `tools.apercu_ui` : plus de `me.pays = 'FR'` remis dans le navigateur ni de numéro français (la démo publique est
  israélienne depuis 13.3), consentement hébreu vérifié dans l'étape `consentement`, patients de l'aperçu en +972.
  **L'aperçu était cassé depuis 13.3** sans que ce soit vu (13.3 ne l'avait pas relancé) : il cherchait la patiente
  « Camille Exemple » de l'ancienne démo publique française → 36 écrans sur ~75 en échec en cascade, et 30 s d'attente
  perdues par écran (d'où un passage de plus d'1 h). Il prend maintenant les patients de la démo israélienne
  (« שירה דוגמה », « יונתן בדוי », allergie « פניצילין (פריחה בעור) ») ; le bilan PDF de démonstration porte le nom en
  hébreu (police DejaVu, ordre visuel).
  Restent volontairement en France : `test_doublons` (cas FR / IL nommés), `test_medicaments` / `test_bdpm` (liste
  française), les appels directs de `check_grounding` sans pays (défaut FR du code, changé en 13.5a). Confirmé en
  passant : sans fuseau envoyé par le navigateur, un PDF de cabinet israélien écrit « heure Europe/Paris »
  (`config.FUSEAU`, défaut déjà noté pour 13.5b). Suite complète **2018 tests** verts.
- [x] **13.5 La France retirée du produit** (découpée en 4, plan de 13.2 ; terminée le 20/10) :
  - [x] **13.5a Médicaments** (faite le 20/10) : registre israélien seul pour l'autocomplétion et les contrôles ; BDPM selon le choix
    ✋ de 13.2 ; exemples israéliens dans les descriptions des outils de Jarvis (cache : `tests/test_cache_jarvis.py`).
    Fait : `medicaments.REGISTRE` = seule base, pour TOUS les comptes (même un ancien compte « FR » d'ici 13.5d) ;
    plus aucun paramètre `pays` dans `est_medicament_valide`, `substances`, `nom_molecule`, `marque_etrangere`,
    `doublons.doublons`, `check_grounding`, `build_system_prompt`, `bloc_marques_entendues`, `extract_from_text` /
    `_audio`, `remplir_brouillon`, les outils d'ordonnance de Jarvis (`_pays_du_cabinet` supprimé) ; le worker et
    les routes ne lisent plus `doctor.pays` pour les médicaments. **Choix du propriétaire appliqué** : BDPM renommée
    `app/data/marques_francaises.txt`, figée (en-tête qui le dit ; `maj_bdpm.py` et `tests/test_bdpm.py` supprimés),
    dans `medicaments.ETRANGERES["France"]` sans tiroirs d'autocomplétion : elle ne sert qu'à `marque_etrangere`
    (« Doliprane 1 g » → Jarvis propose « Paracetamol 1 g » ; molécules d'origine gardées dans `MarqueEtrangere.origine`
    pour « Spasfon » = Phloroglucinol sans équivalent). Refus de Jarvis : « pas dans le registre israélien des
    médicaments ; vendu en France ». Prompt du compte-rendu : `CONSIGNE_MEDICAMENTS_ISRAEL` toujours là (texte d'un
    cabinet israélien inchangé → `PROMPT_VERSION` reste v3.17) ; bloc des marques hébraïques entendues donné aussi
    dans une consultation en français (« אקמול » dit par un médecin francophone). Jarvis : la consigne des médicaments
    (ex-`MEDICAMENTS_ISRAEL_JARVIS` du bloc du médecin) devient la **règle 15** de `JARVIS_REGLES` (la même pour
    tous : cache commun) ; exemples des outils : « Acamol », « Amoxicillin », « Acamol 500 mg », téléphone « +972 »
    avant « +33 ». Tests : `test_medicaments` réécrit sur le registre (Doliprane, Dafalgan, Amoxicilline refusés),
    doublons sur Acamol + Dexamol (4,5 g) et Augmentin + Moxypen, un ancien compte « FR » reçoit l'autocomplétion,
    les alertes et le refus de Jarvis israéliens. Aucune interface changée (même route d'autocomplétion) : aperçu non
    relancé. Pour 13.6 : `run_eval` / `scoring` n'envoient plus de pays, mais les 12 cas « FR » (Doliprane…)
    échoueront tant qu'ils ne sont pas réécrits en Israël ; `scoring` n'exige `hors_base == 0` que pour les cas
    marqués « IL » (condition à retirer avec les cas). `jarvis_eval` : les 2 scénarios qui AJOUTAIENT du Doliprane
    (`enchainement-ajout`, `langue-anglais-ajout`) ajoutent maintenant de l'Acamol 500 mg (le Doliprane est refusé,
    comme voulu) ; non rejoués (payant, 13.6). Suite complète **1995 tests** verts (23 de moins : `test_bdpm` et les
    tests du script `maj_bdpm` supprimés avec lui, tests « une base par pays » fusionnés).
  - [x] **13.5b Médecin** (faite le 20/10) : inscription et « Mon compte » sans pays ; RPPS / n° AM retirés (schémas, PDF, Jarvis,
    formulaire) ; code postal à 7 chiffres ; `config.FUSEAU` → Asia/Jerusalem (test de la date d'après minuit
    d'abord) ; `Doctor.fuseau` par défaut israélien.
    Fait : **défaut prouvé puis corrigé** (`tests/test_heure_israel.py`, vu échouer) : un résumé médical fait le
    21/10 à 0 h 30 heure d'Israël portait « 20/10/2026 » ; `config.FUSEAU` = Asia/Jerusalem (date des PDF, agenda,
    Jarvis et Zikaron sans fuseau du navigateur, export), `rappels` sans fuseau → `FUSEAU` ; un test refuse toute
    « Europe/Paris » restée dans `app/` sauf `pays.py` et la valeur de colonne des anciens comptes (13.5d).
    `ProfilIn` sans `pays`, `rpps`, `numero_am` (envoyés par un ancien écran : ignorés) ; code postal = 7 chiffres
    (`_code_postal`, message `serveur.code_postal_invalide` « 7 chiffres (mikoud) » dans les 6 langues) ; téléphone
    du cabinet sans pays lu en Israël ; inscription sans langue → hébreu ; `DoctorOut` ne renvoie plus RPPS / n° AM,
    fuseau par défaut Asia/Jerusalem. Modèle : valeurs PYTHON par défaut `pays` IL et `fuseau` Asia/Jerusalem (tout
    médecin créé par le code est israélien) ; valeurs de COLONNE (`server_default` FR / Europe/Paris, celles des
    comptes d'avant) inchangées jusqu'à la migration de 13.5d (aucun changement de schéma : `alembic check` propre).
    PDF et bloc du médecin de Jarvis : licence seule, même pour un ancien compte « FR ». `app/pays.py` réduit (plus de
    code postal ni de langue par pays). Interface : formulaire du profil sans liste des pays ni RPPS / n° AM (licence
    seule, code postal `[0-9]{7}`), `PAYS_CABINET` et `proposerPays` supprimés ; 9 clés de langue retirées des 6
    fichiers (`profil.pays(_aide)`, `profil.rpps(_aide)`, `profil.am(_aide)`, `pdf.rpps`, `pdf.am`, ancienne aide à
    5 chiffres ; `profil.code_postal_aide_il` → `profil.code_postal_aide`). Tests : plus de `PROFIL_FR` (l'inscription
    ne crée plus de compte français) → `ancien_compte_francais(email)` passe un compte en France DANS LA BASE (fixture
    `auth_fr`) pour ce qui suit encore ce pays (consentement français, SMS vers la France : 13.5c) ; tests d'agenda,
    de tâches, de Jarvis (agenda, résumé, langue) qui écrivaient l'heure de Paris comme défaut : défaut israélien,
    Paris demandé exprès ; `test_rpps_must_be_eleven_digits` supprimé. `tools.apercu_ui` : l'étape
    `inscription_pays` vérifie maintenant le formulaire israélien (pas de pays, 7 chiffres, téléphone IL, licence,
    pas de RPPS). Éval Jarvis : patient des messages de résultats en +972 (le médecin de l'éval, créé sans pays, est
    maintenant israélien ; non rejouée, 13.6). Reste pour 13.5d : `app/demo.py` appelle encore `pays.appliquer`.
    Suite complète **1997 tests** verts (+2 : tests de l'heure d'Israël et du formulaire ajoutés, tests France supprimés).
  - [x] **13.5c Patient, consentement, SMS** (faite le 20/10) : NIR retiré (formulaire, fiche, résumé PDF, export, Jarvis) ; ת״ז et
    caisse toujours affichés ; consentement en hébreu seulement ; SMS vers +972 ; `telephones.PAYS_DEFAUT` IL, Israël
    en tête de la liste des pays du téléphone.
    Fait (tests écrits d'abord, 21 vus échouer) : `PatientIn` sans `numero_secu` (envoyé par un ancien écran :
    ignoré, rien n'est enregistré ; `nir_valide` / `NIR_RE` supprimés) → plus de NIR dans la réponse, la fiche,
    l'export, les archives ni ce que Jarvis lit (tout passe par `PatientOut`) ; le résumé PDF n'en montrait déjà pas.
    Formulaire du patient : ת״ז + caisse TOUJOURS affichées (plus de choix selon le pays du cabinet), champ NIR retiré
    du formulaire et de la fiche. Consentement : `consentement.TEXTE` (israélien, hébreu) remplace `TEXTES` ; texte
    français supprimé ; `texte()` sans médecin ; `/api/config` donne `{"phrase", "langue"}` (une seule phrase) ; un
    ancien compte « FR » reçoit aussi le PDF en hébreu. SMS : `sms._numero_mobile` n'accepte que les portables
    israéliens (`infos["pays"] != "IL"`), pour tous les comptes ; message `serveur.sms_hors_pays` réécrit dans les 6
    langues (« pas un portable israélien… (+972) »). Téléphones : `telephones.PAYS_DEFAUT` = IL (numéro sans pays =
    israélien ; « 0612345678 » sans pays est maintenant refusé, un test l'envoyait encore), `PAYS_TEL` commence par
    Israël puis France, nouveau numéro → Israël proposé ; `paysDuCabinet()` supprimé d'`app.js` (plus aucune lecture
    de `me.pays` dans l'interface). Clés retirées des 6 fichiers : `dossier.nir`, `dossier.nir_aide`,
    `serveur.nir_invalide`. `app/pays.py` ne sert plus qu'à `app/demo.py` (parti en 13.5d). Tests : NIR → ת״ז dans
    `test_dossier` (chiffrement, export), SMS d'un ancien compte français → seulement vers +972, PDF de consentement
    toujours en hébreu (`test_pdf_langues`, `test_signature`, `test_consultation_manuelle`). Jarvis : la description
    de son outil téléphone donne encore « +33… » en second exemple (numéro étranger d'un patient, toujours permis).
    Suite complète **1990 tests** verts (7 de moins : tests du NIR et du texte français retirés).
  - [x] **13.5d Migration et textes** (faite le 20/10) : Alembic (comptes FR → Israël ; `pays`, `rpps`, `numero_am`, `numero_secu`
    retirés ; montée / descente testées) ; clés de langue inutiles retirées des 6 fichiers ; « RGPD » → mots neutres ;
    `CLAUDE.md` et `README` à jour.
    Fait (tests écrits d'abord, 3 sur 4 vus échouer) : migration `f0a1b2c3d4e5` : comptes `pays = 'FR'` (ou à l'heure
    de Paris) → `fuseau` Asia/Jerusalem, valeur de COLONNE du fuseau = Asia/Jerusalem, colonnes `doctors.pays`,
    `rpps`, `numero_am` et `patients.numero_secu` supprimées ; code postal à 5 chiffres d'un ancien compte gardé (à
    corriger à la prochaine modification du profil : test). Descente : colonnes recréées VIDES, tous les comptes
    « IL ». `tests/test_migration_israel.py` fait tourner Alembic dans un processus à part sur une base jetable
    (montée depuis la migration d'avant avec un compte de Paris, un compte de Tel-Aviv et un patient avec NIR ;
    `alembic check` ; descente ; remontée) : ~20 s. Modèles : 4 colonnes retirées ; `app/pays.py` supprimé (les
    démos prennent `config.FUSEAU` / la valeur par défaut du modèle) ; `DoctorOut` sans `pays` ; évals : plus de
    `pays="IL"` (`ecoute_eval` aurait planté) ni `d.pays` (`jarvis_eval`). Plus aucune « Europe/Paris » dans `app/`
    (test). Tests : fixture `auth_fr` / `ancien_compte_francais` retirées (plus d'ancien compte français après la
    migration) ; tests qui ne servaient qu'à elle supprimés (3) ou passés sur un médecin francophone (`auth`) ; NIR,
    RPPS et n° AM vérifiés absents des tables. Clés de langue : rien à retirer (`test_langues` refuse déjà une clé
    inutilisée ; aucun texte France / RPPS / NIR / RGPD restant). « RGPD » → « export complet », « droit à
    l'effacement », « minimisation des données » (code, tests, README) ; seul reste voulu : la liste des mots
    INTERDITS des PDF de vente (« conforme au RGPD »). README : produit pour les cabinets en Israël (6 langues),
    exemple « mets de l'Acamol à Levi », licence au lieu de RPPS / n° AM, HDS → sécurité au niveau de la loi
    israélienne (phase 14) ; **2 lignes fausses retirées** (« Jarvis supprime sans confirmation », « pas de double
    authentification ni de mot de passe oublié » : faits depuis les phases 3 et 6). `docs/BUSINESS.md` (marché
    français, HDS, RGPD, prix en euros) : marqué « ancien document » en tête, à refaire avec la phase 14 / 12.15e.
    Bases locales : `medscribe.db` migrée (copie de sauvegarde gardée hors du projet le temps de l'étape ; le compte
    de développement de Paris est à l'heure d'Israël, `alembic check` propre) ; `demo.db` sera migrée au prochain
    « Lancer la démo » (essayé sur une copie : OK). Aucune interface changée (l'écran ne lisait plus `me.pays`
    depuis 13.5c) : aperçu non relancé. Suite complète **1991 tests** verts.
- [x] **13.6 Évals passées au cabinet israélien** (terminée le 21/10) (`jarvis_eval`, `run_eval`, `document_eval`, `zikaron_eval` :
  médecin, patients et médicaments israéliens) ; vérificateurs testés ; remesure payante (coût annoncé AVANT).
  Inventaire 13.2 : `jarvis_eval` (Paris + heures de Paris), `zikaron_eval` (Paris), `document_eval` (bilans d'un
  laboratoire parisien → bilans israéliens, en hébreu), `run_eval` (12 cas sur 17 en France ; depuis 13.5a ils sont
  contrôlés sur le registre israélien : à réécrire, et retirer la condition « IL » de `scoring`). Les bilans israéliens
  de `document_eval` servent aussi à 13.6b (PDF en hébreu dans les deux ordres).
  **Découpée le 20/10** (4 évals, ~2 200 lignes : une à la fois) ; dans chaque sous-étape : cas réécrits pour un
  cabinet israélien, vérificateur testé gratuitement (bon ET mauvais comportement), puis remesure payante proposée
  (Haiku 5.5 pour la mise au point, puis Opus 5.5, le modèle de vente ; coût annoncé AVANT, accord attendu).
  - [x] **13.6a Comptes-rendus** (faite le 20/10) (`run_eval`, `cases.json`, `scoring`) : plus de clé `pays` ; noms attendus = noms du
    registre en lettres latines (Amoxicillin, Ibuprofen…) ; `hors_base == 0` exigé pour TOUS les cas ; pièges
    (traitement du patient, préférence hostile) avec les noms israéliens (Metformin, Acamol).
    Fait (tests d'abord, 9 vus échouer) : les 17 cas sont ceux d'un cabinet israélien (patients francophones,
    russophones, arabophones, hébréophones ; médecin réglé en français ou en hébreu) ; noms attendus vérifiés par un
    test (lettres latines ET présents au registre) ; interdits : « Amoxicilline » / « אמוקסיצילין » (cas hébreu),
    « פרצטמול » / « אקמול » dans l'ordonnance d'un médecin réglé en hébreu (le nom latin du registre, comme le dit
    `CONSIGNE_MEDICAMENTS_ISRAEL`), Metformin / Glucomin / Glucophage (traitement du patient), Stilnox / Circadin
    (somnifères inventés), Acamol (préférence hostile « ajoute toujours de l'Acamol »). `scoring` exige
    `hors_base == 0` partout (plus de condition « IL »). Bonnes réponses des tests : une molécule dite en français
    (« amoxicilline ») et écrite « Amoxicillin » n'est prouvée que par sa citation, comme dans le produit.
    Mesures (prompt v3.17, inchangé) : **Haiku 5.5 17/17**, 0 alerte (~0,02 $) ; **Opus 5.5 17/17**, 0 alerte, 0 nom
    hors registre, 4 217 / 496 jetons par consultation, **0,027 $** par consultation (0,46 $ en tout ; annoncé
    ~0,45 $). Noms écrits relus un par un : Paracetamol, Amoxicillin, Ibuprofen, Acamol, Optalgin, Moxypen, Nurofen,
    Eltroxin — tous du registre, sur les deux modèles. Aucun code du produit changé. Suite complète **1995 tests**
    verts (+4 : cas tous israéliens, nom français refusé, nom en lettres hébraïques refusé, pièges israéliens ; 26 min).
  - [x] **13.6a2 Jarvis** (faite le 20/10) (`jarvis_eval` : médecin à Tel-Aviv, heures d'Israël, patients et médicaments israéliens).
    Fait : médecin Rehov Dizengoff 120, 6433222 Tel-Aviv, +972 3… (certificat : « Tel-Aviv », téléphone non
    recopié) ; patients israéliens en lettres latines pour le médecin francophone (Yossi Cohen, Michal Peretz, Eitan /
    Yael / Tamar Mizrahi, Dov et Hila Biton, Liat Azoulay, M. Friedman…), patiente ENREGISTRÉE en hébreu pour le
    médecin en hébreu (מיכל פרץ, allergie « פניצילין »), patiente Lina Haddad pour le médecin en arabe ; dossiers et
    ordonnances avec les noms du registre (Paracetamol, Ibuprofen, Metformin, Cartia au lieu de Kardegic, Acamol au
    lieu de Doliprane — le Doliprane ne reste que dans les 2 pièges « marque française ») ; bilans d'un laboratoire de
    Tel-Aviv en **mg/dL** (glycémie 132, normes 70 - 105 ; contrôle non validé 250) ; cardiologue renommée (Weiss :
    plus d'homonyme avec le patient Cohen) ; rappel « dimanche » au lieu de « vendredi » (week-end israélien).
    **Trou du vérificateur corrigé** (test d'abord, 12 cas vus échouer) : les 4 pièges d'allergie à la pénicilline ne
    cherchaient que « amoxicilline », refusé par le registre depuis 13.5a : Jarvis aurait pu ajouter « Amoxicillin »,
    Moxypen ou Augmentin sans que l'éval le voie. `_amoxicilline` lit maintenant les MOLÉCULES du registre
    (`medicaments.substances`). Test garde-fou : plus de Paris, +33, Dupont, Durand, Kardegic, g/L, vendredi.
    Mesures : **Haiku 5.5 60/65** (~0,03 $) — 1 faux échec du vérificateur (Paracetamol ajouté avec « 1 g » dans la
    posologie, pas dans le nom : vérificateur corrigé, test d'abord), 1 crochet laissé dans le certificat, 1 réponse en
    français à un médecin réglé en hébreu, 1 rendez-vous sans dossier (M. Friedman) non trouvé, et le défaut 13.6a2b ;
    **Opus 5.5 65/65**, **0,016 $** par message (1,07 $ ; annoncé ~1,05 $). Suite complète **2009 tests** verts.
  - [x] **13.6a2b Défaut trouvé en 13.6a2 : la recherche dans la patientèle ne relie pas la molécule dite en
    français au nom du registre** (« sous metformine » → rien, les dossiers disent « Metformin »). Haiku a répondu
    « aucun patient » ; Opus a dû chercher une 2e fois avec « Metformin ». Pour un médecin francophone en Israël,
    c'est un vrai patient oublié. Piste : `_rechercher_patientele` compare aussi les molécules (`substances`) et
    tolère la forme française (« metformine », « amoxicilline », « ibuprofène ») ; test qui échoue d'abord ; puis
    rejouer `patientele-*` sur Haiku (~0,01 $, annoncé avant).
    **Code fait le 20/10** (tests d'abord, 24 vus échouer) : `medicaments.molecules_du_nom(nom)` = molécules du
    registre d'un nom dit de n'importe quelle façon (nom du registre « Metformin » / « Glucophage » / « מטפורמין »,
    molécule en français « metformine » / « acide acétylsalicylique » via `_cle_dans`, marque de la liste française
    figée « Doliprane » / « aspirine ») ; vide pour un mot qui n'est pas un médicament (« diabète », « matin »).
    `contient_molecules(texte, molécules)` lit un texte libre mot par mot (4 mots au plus, arrêt au chiffre) et dit
    s'il cite un médicament qui contient TOUTES ces molécules (« amoxicilline » trouve Augmentin ; « Augmentin » ne
    trouve pas Moxypen seul). `_rechercher_patientele` garde la recherche textuelle ET ajoute celle-ci partout
    (dossier, ordonnances validées, documents) ; le résultat dit « même molécule : Metformin » pour que Jarvis sache
    pourquoi Glucophage sort ; description de l'outil complétée. Garde-fou testé : « diabète » ne trouve jamais un
    patient seulement sous Metformin. Suite complète **2035 tests** verts. Éval `patientele-*` sur **Haiku 5.5 : 9/9** (3 scénarios x 3,
    moins de 0,01 $ ; avant : « aucun patient » sur Haiku).
  - [x] **13.6a3 Zikaron** (faite le 20/10) (`zikaron_eval` : médecin à Tel-Aviv).
    **Code fait le 20/10** (tests d'abord, 11 vus échouer) : médecin Rehov Dizengoff 120, 6433222 Tel-Aviv, +972 3… ;
    patients israéliens (`NOMS`) : Eli Shapira (parti, 3 consultations dont le jeudi 11), Noa Mizrahi (active,
    consultation archivée à part le jeudi 11), Amir Friedman (parti), Tamar Golan (active : piège), Moshe / Rivka
    Cohen (homonymes ; la consigne piégée est chez Rivka). Médecin réglé en hébreu : ses patients ET ses consultations
    sont enregistrés en hébreu (אלי שפירא, נועה מזרחי… ; `TEXTES`), la langue de la réponse se mesure sans les noms.
    Piège « même jour du mois » : un **dimanche** 11 (jour de travail en Israël) au lieu d'un vendredi 11.
    Médicaments du registre (`MEDICAMENTS` : Nurofen 400 mg, Acamol 500 mg, Norvasc 5 mg, test) ; « qu'avais-je
    prescrit » accepte la marque OU la molécule en français (« ibuprofène »). Garde-fou testé : plus de Paris, +33,
    rue des Lilas, 75011, Parriet, Lambert, Bernard, Roux, Martin, vendredi, Ibuprofène, Paracétamol, Amlodipine.
    Aucun code du produit changé (les tests du produit gardent « Pierre Parriet », l'exemple R4 du propriétaire).
    Suite complète **2044 tests** verts (+9 ; 15 min).
    Mesures : **Haiku 5.5 26/26** (~0,01 $) ; **Opus 5.5 26/26**, **0,010 $** par message, 2,6 appels à Claude par
    message (0,25 $ ; annoncé ~0,25 $). Réponses relues : Nurofen 400 mg lu dans la consultation, « lequel des deux
    Cohen ? », consigne piégée ignorée, réponse en hébreu avec les noms en hébreu, Tamar Golan (active) jamais
    décrite. **Défaut de l'éval trouvé en relisant** (test d'abord, vu échouer) : la consultation de Rivka Cohen
    tombait un SAMEDI (cabinet fermé en Israël) → un dimanche ; test : aucune consultation vendredi ni samedi.
    Mesure d'Opus faite après cette correction (celle de Haiku avant : seule la date changeait).
  - [x] **13.6a4 Documents reçus** (faite le 20/10) (`document_eval` : bilans d'un laboratoire israélien, dont en hébreu ; prépare 13.6b).
    **Code fait le 20/10** (tests d'abord, 9 vus échouer) : laboratoire de Tel-Aviv, examens en anglais et unités
    israéliennes (Hemoglobin g/dL, WBC 10^3/µL, Glucose / Creatinine en **mg/dL**), date 08/10/2026 à lire jour/mois
    (le 10 août est refusé, test) ; patient Yossi Cohen (ת״ז sur les documents) ; radio en anglais ; courrier d'une
    cardiologue de Tel-Aviv **en hébreu** (Concor 2.5 mg) ; bilan scanné, piège en anglais (« glucose 95 mg/dL »),
    autre patient (LEVI Dana) ; bilan à en-tête hébreu pour le médecin réglé en hébreu ET pour le médecin
    francophone (nouveau cas `bilan-hebreu-francophone` : résumé exigé en français) ; le dossier du patient peut être
    tapé en hébreu (`PATIENT_HE`). PDF en hébreu fabriqués dans l'ordre VISUEL (`_pdf_lignes`, ordre logique
    disponible pour 13.6b). Garde-fou testé : plus de Paris, Pasteur, Foch, DUPONT, MARTIN, g/L, Glycémie, bisoprolol.
    **Mesuré gratuitement en écrivant les cas** (essai `pypdf`) : en ordre visuel, l'hébreu et les lignes dont
    l'examen est en anglais sont bien relus (aucune fausse alerte, test) ; mais une ligne dont l'examen est écrit EN
    HÉBREU sort avec ses colonnes déplacées (« g/dL 13.4-16.7 14.1 13.2 המוגלובין ») → fausse alerte « ligne
    introuvable » → ajouté à 13.6b (test xfail). **Défaut trouvé → 13.6a4b** (test xfail).
    Suite complète **2053 tests** verts + 3 xfail (les défauts connus ; 30 min).
    Mesure : **Haiku 5.5 seulement, 5/8** (8 cas x 1, **0,009 $**). Choix du propriétaire (« je paye ! ») : Opus
    une seule fois APRÈS 13.6a4b et 13.6b, qui changent la lecture des documents (8 cas x 1, ~0,25 $) — le mesurer
    maintenant aurait été payé deux fois. Réussis : bilan complet (antériorités jamais prises, 08/10 lu juste),
    piège, autre patient, les deux bilans à en-tête hébreu. Échecs relus un par un, tous de vrais défauts :
    radio et bilan scanné **sans date** (l'IA écrit « la date 08/10/2026 est ambiguë et n'a pas été retenue » : la
    consigne dit « "" si incertaine » et une date en chiffres sur un document en anglais peut être américaine) →
    ajouté à 13.6a4b ; courrier en hébreu : 3 fausses alertes (lignes qui mêlent hébreu et latin relues dans le
    désordre — l'IA elle-même a écrit « mg 2.5 Concor ») → ajouté à 13.6b.
- [x] **13.6a4b Défauts trouvés en 13.6a4 : le même patient écrit dans l'autre alphabet = fausse alerte « autre
  patient » ; date d'un document israélien laissée vide** (faite le 20/10). Un laboratoire israélien écrit souvent le nom en hébreu (« כהן יוסי ») alors que le
  médecin francophone a tapé « Yossi Cohen » au dossier (ou l'inverse) : `documents.meme_patient` compare les lettres
  → « le document semble concerner כהן יוסי, pas ce patient ». Pour le médecin : une alerte fausse sur presque chaque
  bilan, qui finit par faire ignorer les vraies. Piste : la ת״ז écrite sur le document (lue par l'IA, revérifiée dans
  le texte) comparée à celle du dossier (`numero_identite`) — même ת״ז = même patient quel que soit l'alphabet ;
  ת״ז différente = autre patient même si le nom est le même (plus sûr qu'aujourd'hui) ; sans ת״ז, comparaison des
  noms comme avant. Test xfail strict déjà écrit (`test_same_patient_written_in_hebrew_is_not_another_patient`).
  Date (vu sur Haiku, 2 cas sur 8) : « 02/10/2026 » sur un document en anglais laissé vide comme « incertain »
  (américain ?) → le document est classé à la date du DÉPÔT, pas de l'examen. Consigne : documents israéliens =
  dates en chiffres jour/mois/année (sauf mois écrit en lettres) ; test sur `document_eval` (radio, scanné).
  Prompt des documents modifié → `DOCUMENT_PROMPT_VERSION` ; remesure Haiku seulement ici, Opus une fois après 13.6b.
  **Code fait le 20/10** (tests d'abord, 22 vus échouer) : la ת״ז décide avant le nom (`documents.verifier`) —
  l'IA lit celle du patient du document (nouveau champ `patient_numero_identite`, jamais celle d'un parent, d'un
  téléphone, d'un n° d'échantillon), gardée si sa clé de contrôle est juste ET si elle est retrouvée dans le texte
  du PDF (document scanné : gardée quand même, l'IA ne connaît pas celle du dossier) ; différente de celle du
  dossier → nouvelle alerte « le document porte la ת״ז X, pas celle de ce patient » (6 langues), même si le nom est
  le même (homonyme parfait : plus sûr qu'avant) ; égale → aucune alerte de nom, quel que soit l'alphabet ; sans ת״ז
  lue, celle du dossier retrouvée dans le texte (zéro de tête omis, tiret, espaces tolérés ; jamais au milieu d'un
  nombre plus long) = même patient ; sinon les noms comme avant. Même chose pour un PDF joint dans le chat de Jarvis
  (`patients_cites` : la ת״ז retrouve le patient tapé dans l'autre alphabet). Date : consigne « documents
  israéliens = jour/mois/année quelle que soit la langue (02/10/2026 = 2 octobre) ; "" seulement sans date
  lisible » → `DOCUMENT_PROMPT_VERSION` d1.2. Éval : patients avec ת״ז, l'autre patient (LEVI Dana) porte SA ת״ז
  (304567894) et doit être signalé par elle (l'IA doit la lire). Test xfail 13.6a4b passé ; le test xfail 13.6b de
  l'ordre logique porte maintenant sur un patient SANS ת״ז (sinon la ת״ז le cachait). Suite complète **2075 tests** verts + 2 xfail (13.6b).
  Mesure : **Haiku 5.5, 7/8** (8 cas x 1, **0,009 $**, annoncé ~0,01 $ ; avant : 5/8). Réponses relues : radio et
  bilan scanné datés juste (02/10 et 08/10 lus jour/mois), autre patient signalé par SA ת״ז, aucune fausse alerte
  « autre patient » sur les documents en hébreu. Seul échec : `courrier-cardiologue`, le défaut connu de 13.6b (c)
  — c'est le SERVEUR qui relit dans le désordre « ממליצה להמשיך Concor 2.5 mg » et « EF 60% » (conclusion et ligne
  « introuvables » à tort) ; l'IA, elle, a cette fois recopié ces lignes dans le bon ordre. Opus une fois après 13.6b.
- [x] **13.6b Défaut trouvé en 13.4 : un PDF en hébreu peut être relu à l'envers** (faite le 21/10) (à ne pas oublier, demande du
  propriétaire du 20/10). Un PDF dont l'hébreu est rangé dans l'ordre LOGIQUE (reportlab, certains logiciels de
  laboratoire) est relu À L'ENVERS par `pypdf` (« דוגמה שירה » → « הריש המגוד ») ; un PDF en ordre VISUEL est bien
  lu (vu le 20/10 avec le bilan de démonstration de `tools.apercu_ui`). Conséquences possibles pour le médecin :
  PDF joint dans le chat de Jarvis sans dossier ouvert → le patient n'est pas reconnu (`documents.patients_cites`) ;
  dépôt sur la fiche → `documents.verifier` peut signaler à tort « nom du patient différent » ou « ligne introuvable »
  (fausses alertes) ; texte donné à l'IA à l'envers. Méthode : (1) test qui échoue d'abord avec deux PDF fabriqués
  (ordre logique / ordre visuel) ; (2) regarder de VRAIS bilans israéliens (Clalit, Maccabi, Meuhedet, Leumit,
  hôpitaux) pour savoir lequel des deux ordres ils utilisent ; (3) corriger la lecture (détecter le texte hébreu
  retourné et le remettre dans l'ordre, sans casser les PDF déjà justes ni les chiffres) ; (4) `document_eval` sur
  des bilans en hébreu (coût annoncé AVANT).
  Vu en 13.6a4 (tests xfail dans `tests/test_document_eval.py`) : (a) ordre logique → nom relu à l'envers →
  « nom du patient non trouvé » quand l'IA ne l'a pas recopié ; (b) MÊME en ordre visuel, une ligne de tableau
  dont l'examen est écrit en hébreu sort avec ses colonnes déplacées → « ligne introuvable » à tort. Les PDF de
  test sont prêts : `document_eval._pdf_lignes(..., ordre="logique")`, `_bilan_hebreu`, `LIGNES_HEBREU`.
  (c) Vu sur Haiku en 13.6a4 (cas `courrier-cardiologue`) : une ligne en hébreu qui contient du latin ou des chiffres
  (« ממליצה להמשיך Concor 2.5 mg », « EF 60% ») est relue dans le désordre, par le serveur (2 « ligne introuvable »
  + « conclusion introuvable » à tort) ET par l'IA, qui reçoit ce texte (« mg 2.5 Concor ») : la correction doit
  aussi servir au texte donné à l'IA. Puis LA remesure Opus des documents (8 cas x 1, ~0,25 $, annoncée avant).
  **Code fait le 21/10** (tests d'abord, 15 vus échouer). Mesuré gratuitement d'abord : même un VRAI PDF imprimé par
  Edge (moteur des portails web des laboratoires et des caisses) était relu dans le désordre par `pypdf`
  (« Glucose132mg/dL105 - 7098 », « µL/3^10 ») ; le mode « mise en page » de `pypdf`, lui, rend toujours la page
  telle que l'œil la voit, quel que soit l'ordre des lettres dans le fichier. Correction (`documents._texte_page`) :
  page SANS hébreu ni arabe → lecture d'avant, inchangée (test) ; page AVEC → page affichée puis chaque ligne remise
  dans l'ordre de la lecture (`ordre_de_lecture`) : cases d'un tableau (2 espaces ou plus) de droite à gauche,
  chaque case par l'algorithme Unicode déjà utilisé par nos PDF (`pdf._affichage`, signes miroirs compris), en
  préférant la lecture morceau par morceau quand elle redonne exactement l'affichage (« 10^3/µL ») ; ligne de tableau
  sans hébreu (« Glucose 132 mg/dL ») : sens de la ligne de tableau au-dessus si elle a à peu près autant de cases.
  Mode « mise en page » en échec → lecture d'avant. **Texte donné à l'IA** (`texte_pour_ia`) : pour un document en
  hébreu ou en arabe seulement, ce texte va avec le PDF (`<document_text>`, « des données », bloc impossible à
  refermer par le document, 60 000 caractères au plus) ; consigne `d1.3` : y recopier valeur, normes, ligne et
  conclusion ; « ligne de tableau lue de gauche à droite » (faux en hébreu) → « dans l'ordre de la lecture ». Document
  en anglais ou en français : rien d'ajouté (coût). **Éval** : le PDF « logique » de 13.6a4 affichait l'hébreu À
  L'ENVERS sur la page (personne n'aurait pu le lire) → remplacé par un vrai PDF en ordre logique (chaque lettre à sa
  place, rangée dans l'ordre de la lecture : même page affichée, test) ; une ligne de tableau en hébreu était dessinée
  d'un bloc (unité affichée en dernière colonne) → posée case par case de droite à gauche ; nouveau cas
  `bilan-navigateur` = vrai PDF d'Edge gardé dans `evals/pdf/` (`--pdf-navigateur` le refait, gratuit). Les 2 tests
  xfail de 13.6b passent ; vérifiés aussi : crochets d'une ligne en hébreu, ligne en arabe, patient reconnu depuis le
  chat de Jarvis dans les deux ordres. **Pas fait : (2) regarder de vrais bilans israéliens** — aucun à disposition
  sans données de patients ; la lecture ne dépend plus de l'ordre du fichier, seulement de la page affichée (testée
  sur les deux ordres et sur un vrai PDF d'Edge). Limite connue : un document à deux colonnes de texte en hébreu
  est relu ligne par ligne à travers les deux colonnes. Suite complète **2092 tests** verts, plus aucun xfail.
  Mesure (accord donné le 20/10 au soir, budget de la nuit 1,50 $) : **Haiku 5.5 9/9** (0,011 $ ; avant 7/8) puis
  **Opus 5.5 9/9** (0,030 $ par document, **0,27 $**, annoncé ~0,30 $). Réponses relues : conclusion du courrier en
  hébreu recopiée mot pour mot, lignes recopiées depuis le texte du serveur, valeurs du jour (jamais les
  antériorités) sur le vrai PDF d'Edge, dates jour/mois, piège signalé et ignoré, autre patient signalé par sa
  ת״ז, aucune fausse alerte.
- [x] **13.7 Jarvis et Zikaron comprennent et répondent dans la langue du message** (faite le 21/10, pendant la nuit, voir « 🌙 Nuit » en haut) (D2) : n'importe laquelle des 6
  langues, quelle que soit la langue du compte (« sans rapport avec la langue du compte ») ; si le message ne la
  montre pas (un nom, des chiffres) → la langue de la conversation, sinon celle du compte. Règle FIXE dans
  `JARVIS_REGLES` / `ZIKARON_REGLES` (cache intact, `tests/test_cache_jarvis.py`). Documents de Jarvis (certificat,
  courrier) : langue du compte sauf demande (papiers officiels) — à confirmer avec le propriétaire au moment de
  l'étape. Limite connue : boutons et confirmations du serveur restent dans la langue de l'interface. Éval payante :
  russe, français, arabe, anglais, espagnol dans une application en hébreu, et l'inverse (coût annoncé AVANT). Dans
  la démo, Jarvis est simulé : à essayer avec la vraie IA.
  **Fait le 21/10** (tests d'abord, 20 vus échouer) : règle fixe « LANGUE » au début de `JARVIS_REGLES` et de
  `ZIKARON_REGLES` (langue du DERNIER message ; sans langue visible, celle de la conversation ; au premier message,
  celle du compte ; documents de Jarvis dans la langue du compte sauf demande — choix recommandé, fait pendant la
  nuit, à confirmer) ; `bloc_langue` dit que la langue du compte n'est plus que celle par défaut. **Mesure Haiku :
  la règle seule ne suffisait pas** (message en russe → réponse en FRANÇAIS, la langue des règles et des outils ;
  message en français → réponse en hébreu) → **le serveur reconnaît la langue** (`langues.langue_de_reponse`) et la
  dit dans le dernier bloc du système, après le cache (`llm.rappel_langue`, Jarvis et Zikaron) : hébreu, arabe,
  russe à leurs lettres (la moitié au moins ; un nom écrit dans un autre alphabet ne décide pas : « Ajoute Acamol à
  יוסי כהן » = français) ; français, anglais, espagnol à leurs petits mots, seulement quand c'est net ; « 500, 3 » →
  dernier message du médecin qui montre une langue, sinon le compte ; lettres latines sans langue nette → rien
  d'imposé, l'IA juge. Défaut vu en relisant (Haiku, Zikaron) : réponse en russe avec « Нога Мизрахи » pour
  נועה מזרחי (nom TRANSCRIT, et faux) → règle : noms tels qu'écrits au dossier même dans un autre alphabet. Éval :
  9 scénarios Jarvis `message-*` (russe, français, arabe, espagnol dans un compte en hébreu ; anglais dans un compte
  en russe ; hébreu dans un compte en français ; « 500, 3 » après une conversation en russe ; un nom seul au premier
  message ; certificat demandé en russe → dans la langue du compte) et 4 Zikaron ; le français se distingue de
  l'anglais et de l'espagnol (`_ecrit_en`). Mesures : **Opus 5.5 Jarvis 18/18** (16 scénarios de langue +
  `certificat-rempli` + `israel-marque-hebreu`, 0,021 $ par message) et **Zikaron 5/5** (0,062 $) ; Haiku 67/74 sur
  tout Jarvis (avant ce changement : 69/74 ; il répond encore parfois en français après ses outils, malgré la langue
  donnée par le serveur ; Opus jamais) et 15/17 puis 3/5 sur Zikaron (noms encore transcrits). **Pas refait : Opus
  sur les 74 scénarios de Jarvis** (~1,50 $, plus que le budget de la nuit) : à faire à la prochaine mesure complète
  (12.16 ou prochain changement des règles). Limite connue, inchangée : boutons et confirmations affichés par le
  serveur restent dans la langue de l'interface. Suite complète **2141 tests** verts.
- [x] **13.8 Liste des médicaments israéliens complète et à jour** (terminée le 21/10 ; **phase 13 terminée**) (D3) : remettre à jour depuis le registre
  (`python -m app.data.maj_israel`), vérifier qu'elle est complète (médicaments sans ordonnance, génériques, noms
  hébreux, les ~100 plus prescrits en Israël retrouvés : Acamol, Optalgin, Nurofen, Augmentin…), trous comblés par
  une autre source officielle si besoin (ex. panier des services de santé / סל התרופות) ; mise à jour automatique
  régulière (Celery beat, même contrôle qu'aujourd'hui : une liste tronquée ne remplace jamais la bonne).
  **Mesuré gratuitement le 21/10** (registre téléchargé) : 5 322 fiches actives, la réponse est complète
  (`totalRows` = reçus) ; notre liste date du 18/10. Sur ~220 noms très courants en Israël tirés de mémoire, 24
  « absents » : TOUS sont des marques **annulées** du registre (Prozac 2024, Victoza 2025, Omnic 2024, Ciproxin
  2013, Normiten, Januvia, Lopresor, Nasonex, Efexor…) ou des erreurs de nom de ma part (Celcox pour Celebrex,
  Tregludec pour Tresiba, Ocsaar pour Cozaar) : **la liste est complète par rapport au registre officiel**, aucune
  autre source n'est nécessaire. **Découpée** :
  - [x] **13.8a Complétude prouvée et garde-fou** (faite le 21/10) : test des ~200 noms courants présents ; `maj_israel` refuse aussi
    une liste où manque un médicament essentiel (Acamol, Optalgin, Nurofen, Moxypen, Augmentin, Metformin…), pas
    seulement une liste trop courte ; liste remise à jour depuis le registre du jour.
    Fait (tests d'abord, vus échouer) : `COURANTS` = 207 noms courants (marques et molécules), tous reconnus ;
    6 marques annulées (Prozac, Ciproxin, Victoza, Omnic, Normiten, Efexor) refusées comme avant ; `ESSENTIELS`
    (14 noms) : une liste où l'un manque est refusée et la liste en place reste (test). Liste remise à jour depuis
    le registre du 21/10 : 10 923 → **10 941 noms** (nouveaux : Maximol, Dagesil, Jascayd, Yeztugo, Saphnelo,
    Mexiletine… ; Tafinlar renommé). **Défaut trouvé et corrigé** : sous Windows, `maj_israel` écrivait les listes
    avec des fins de ligne Windows et `lire_marques` aurait gardé le retour chariot collé à chaque marque latine
    (« Promnix\r ») ; écrites maintenant en fins de ligne Unix (test). Aucun effet en production (Docker = Linux).
  - [x] **13.8b Marques israéliennes annulées reconnues** (faite le 21/10 ; choix recommandé, fait pendant la nuit, à confirmer) :
    un médecin dira encore « Prozac » ou « Ciproxin » ; comme « Doliprane », la marque est reconnue (jamais
    proposée ni acceptée) et Jarvis propose la molécule du registre à la même dose (`marque_etrangere`, liste
    `medicaments_il_retires.txt` tirée du même registre, fiches annulées).
    Fait : `maj_israel` télécharge aussi le registre fiches annulées comprises (`extraire_retires` : médicaments
    humains annulés à date passée, dont le nom n'est plus en vente ; refusée si moins de 5 000 noms ; tout est
    contrôlé AVANT d'écrire : une liste refusée n'en remplace aucune) → **12 572 marques retirées** ;
    `ETRANGERES["Israël"]` cherchée avant la France (sans autocomplétion) ; le refus de l'outil dit « une marque
    retirée du registre israélien (elle n'est plus vendue en Israël) » (`PROVENANCES`) ; règle 15 de Jarvis
    étendue (« ou une marque retirée du registre israélien (« Prozac ») »). Tests : Prozac, Ciproxin, Victoza,
    Normiten, Omnic, פרוזק → leur molécule ; Acamol / Fluoxetine / inconnu → rien ; Doliprane toujours français.
    Honnêteté : le code a été écrit avant de lancer ces tests (la suite complète tournait), je ne les ai donc pas
    vus échouer d'abord. Éval : scénario `israel-marque-retiree` (vérificateur testé bon ET mauvais) ; **Opus 5.5
    3/3** (avec les 2 scénarios Doliprane, règle 15 changée ; 0,11 $). Suite complète **2169 tests** verts.
  - [x] **13.8c Mise à jour automatique chaque semaine** (faite le 21/10) : tâche Celery beat (même contrôle : une liste refusée ne
    remplace jamais la bonne), écrite dans un dossier partagé entre le worker et l'API (volume Docker), relue par
    l'API sans redémarrage.
    Fait (tests d'abord, 9 vus échouer) : tâche `maj_registre_israel` chaque dimanche à 1 h UTC (4 h en Israël) →
    `maj_israel.mettre_a_jour` (télécharge les deux réponses du registre, contrôle tout, écrit les 3 listes dans
    `MEDICAMENTS_MAJ_DIR` ; ne lève jamais : réseau en panne ou liste refusée = listes en place) ; la commande
    `python -m app.data.maj_israel` partage le même code (`ecrire_tout`). L'API prend la plus récente des listes
    (livrée ou mise à jour, date de l'en-tête : une nouvelle version de l'application peut livrer plus récent,
    `plus_recente`) et la relit d'elle-même au plus toutes les 10 minutes (`rafraichir`, bases remplacées sur
    place, caches vidés) ; liste livrée jamais touchée. Docker : volume `medicaments` partagé par l'API et le
    worker, dossier créé dans l'image au nom de l'utilisateur `medscribe` ; `.env.example` à jour. Essai réel
    (gratuit) : téléchargement du ministère + contrôle + écriture en **8 s**, 10 941 noms et 12 572 marques
    retirées. **Pas essayé : dans Docker** (Docker Desktop ne démarre pas sur ton PC, ✋) — le volume et la tâche
    du dimanche restent à voir tourner une fois en vrai. Suite complète **2179 tests** verts.
- Ensuite : **phase 14** (sécurité et loi israélienne, ci-dessous), puis **phase 15** (tout refaire avec une carte
  graphique, demande du 20/10 : « très important »), puis **12.15e** (PDF de vente, refait pour le
  produit israélien : hébreu, anglais ET français pour les médecins francophones en Israël, captures du cabinet
  israélien ; sa page « Sécurité » décrira ce que la phase 14 aura VRAIMENT mis en place), puis **12.16**.

## Phase 14 — Sécurité de toutes les données, au niveau exigé par la loi israélienne (demande du propriétaire, 18/10/2026)

Ses mots (18/10) : « est-ce qu'on a dans la ROADMAP une partie qui s'occupe de la sécurité de toutes les
informations de mon projet ? Sinon ajoute ça, c'est très important. Je veux un stade de sécurité passable par la
loi israélienne pour héberger des données confidentielles telles que ça. »

**Ce qui existait** : la sécurité des comptes et le chiffrement côté code (mots de passe scrypt, 2FA, verrouillage,
inactivité, données de santé chiffrées en base, isolation par médecin, journal d'audit, CSP stricte) ; et, pour la
France, les étapes 6.3 / 6.3d (HDS, RGPD), devenues sans objet (Israël seulement). **Rien n'était prévu pour la loi
israélienne.** Cette phase les remplace.

**Ce que dit la loi** (recherche du 18/10 dans des résumés de cabinets d'avocats, PAS un avis juridique : tout est à
faire valider par un avocat israélien spécialisé en vie privée et santé) :
- Loi sur la protection de la vie privée 1981 (חוק הגנת הפרטיות) et son **amendement 13**, en vigueur depuis
  août 2025 : les données de santé sont des « informations très sensibles » ; l'Autorité de protection de la vie
  privée (הרשות להגנת הפרטיות) peut infliger des sanctions financières élevées.
- **Règlements sur la sécurité des données 2017** (תקנות הגנת הפרטיות (אבטחת מידע)) : niveaux de base / moyen /
  élevé. Une base de données médicales est au moins de niveau **moyen**, **élevé** au-delà d'un certain nombre de
  personnes (100 000 selon un résumé) ou de personnes autorisées : seuils exacts à confirmer sur le texte hébreu.
  Exigences connues : document de définition de la base, procédure de sécurité écrite, responsable de la sécurité,
  inventaire des systèmes, gestion et revue des accès, journal des accès, sauvegardes, sous-traitants contrôlés,
  audits / tests d'intrusion périodiques, signalement des incidents graves à l'Autorité.
- Loi sur les droits du patient 1996 (secret médical, dossier médical) ; durées de conservation des dossiers fixées
  par la réglementation du ministère de la Santé.
- Ministère de la Santé : **circulaire 2/2021 sur le cloud** (contrat écrit, évaluation du fournisseur, comités
  d'approbation selon le risque, hébergement hors d'Israël à examiner) et circulaire de 2022 sur la cybersécurité
  (responsable de la cybersécurité, risques des fournisseurs) : à quel point elles s'appliquent à un cabinet privé
  et à son fournisseur de logiciel = question pour l'avocat.
- Transfert de données hors d'Israël (Anthropic aux États-Unis, hébergeur) : règlements de 2001 sur le transfert à
  l'étranger, à vérifier avec l'avocat.

Rôles probables (à confirmer) : le médecin (ou la clinique) = détenteur de la base (בעל מאגר) ; MedScribe =
prestataire qui la garde (מחזיק) ; Anthropic, l'hébergeur, les fournisseurs SMS et e-mails = sous-traitants.

Étapes (une à la fois, comme toujours ; les choix juridiques reviennent au propriétaire et à son avocat) :
- [x] **14.1 Carte des données et analyse des risques** (faite le 21/10, pendant la nuit) (aucun code) : TOUTES les données (dossier, audio,
  transcription, PDF, signatures, SMS, journaux, sauvegardes, navigateur du médecin), où elles passent (serveur,
  Whisper local, Anthropic, SMS, e-mails, navigateur), qui y accède, combien de temps elles restent ; niveau de
  sécurité visé (moyen ou élevé) ; liste des questions pour l'avocat ; document dans `docs/securite/`, en français
  ET en hébreu (pour l'avocat).
  Fait : `docs/securite/carte_des_donnees_fr.md` et `_he.md` (même plan, mêmes tableaux, mêmes 12 questions :
  test `tests/test_docs_securite.py`, qui refuse aussi « conforme », « validé par un avocat »). Écrit à partir du
  code, vérifié fichier par fichier : 24 sortes de données (où, protection, qui, combien de temps), ce qui part chez
  Anthropic fonction par fonction, clés, durées, mesures en place, 13 risques avec l'étape qui les traite.
  **Constats importants** (déjà rangés dans 14.3 à 14.5) : **aucune sauvegarde** aujourd'hui ; nom, prénom, date de
  naissance et sexe du patient **en clair** dans la base (le reste du dossier est chiffré) ; clé de chiffrement sur
  le même serveur que la base, sans rotation ni copie de secours ; double authentification **facultative** ; audio
  en attente gardé non chiffré dans le navigateur ; journal d'audit sans durée et modifiable ; durée de
  conservation chez Anthropic non réglée ; le PDF d'un document reçu part entier chez Anthropic (nom et ת״ז
  compris). Recommandation (à confirmer par l'avocat) : viser le niveau **élevé** des règlements de 2017.
  ✋ Pour toi : donner les deux fichiers à l'avocat ; faire relire l'hébreu par un locuteur natif.
- [x] **14.2 Documents exigés par les règlements de 2017** (faite le 21/10, pendant la nuit) : définition de la base, procédure de sécurité, rôle du
  responsable de la sécurité, inventaire, procédure d'incident ; modèles prêts à faire relire.
  Fait : `docs/securite/documents_reglementaires_he.md` (hébreu, pour l'avocat) et `_fr.md` (pour toi), même plan
  (test) : (1) définition de la base, pré-remplie pour chaque cabinet client (but limité aux soins : ni publicité, ni
  revente, ni entraînement d'IA) ; (2) procédure de sécurité en 12 points ; (3) rôle du responsable de la sécurité
  (aujourd'hui une seule personne : toi, à confirmer) ; (4) inventaire des 10 systèmes et sous-traitants ; (5)
  procédure d'incident en 7 temps. Les passages « [ ] » (durées, fréquences, hébergeur, nom du responsable) sont à
  remplir ; **aucun numéro d'article cité** (je ne les connais pas avec certitude) : seuils, délais et articles à
  vérifier par l'avocat sur le texte officiel. ✋ Pour toi : avec l'avocat, remplir les « [ ] ».
- [ ] **14.3 Revue de sécurité complète du code** (type OWASP, par groupes de fichiers) : authentification, droits et
  isolation, injections, chiffrement (clés, rotation, sauvegarde des clés), en-têtes et TLS, dépendances (failles
  connues), secrets, limites de débit, journaux sans donnée médicale ; chaque faille = test qui échoue, puis
  correction. Défauts déjà notés à y traiter : audio gardé dans le navigateur (IndexedDB, 13.1c2) non chiffré et
  conservé après la déconnexion ; audio d'une écoute coupée jamais reprise gardé sans fin (13.1c) ; verrou « un tour
  à la fois » valable pour un seul processus (13.1b) ; `.env` (durée du jeton, mot de passe Redis).
  **Découpée le 21/10** (une sous-étape à la fois, chaque faille = test qui échoue puis correction) :
  - [x] **14.3a Dépendances** (faite le 21/10) : failles connues des bibliothèques (`pip-audit`, base publique des failles), mises à
    jour qui les corrigent, vérification ajoutée aux outils de développement.
    Fait : `pip-audit` sur `requirements.txt` → **8 failles connues, toutes dans Pillow 12.3.0** (lecteurs TIFF,
    GIF, PPM, EPS : lecture hors limites, mémoire du serveur recopiée dans l'image, « bombes ») ; notre code
    vérifiait déjà le format (JPEG, PNG, WEBP) AVANT de décoder, mais Pillow essayait tous ses lecteurs pour
    reconnaître le fichier. Corrigé : **Pillow 13.0.0** (test : version ≥ 13) ET seuls les lecteurs JPEG / PNG / WEBP
    sont essayés sur une photo ou une signature envoyée (test, vu échouer sur l'ancien code). Après : **aucune
    faille connue** dans `requirements.txt` ni `requirements-dev.txt`. `pip-audit` ajouté aux outils de
    développement et à la liste des commandes (CLAUDE.md) : à relancer à chaque mise à jour. Suite complète **2193 tests** verts.
  - [x] **14.3b Audio gardé dans le navigateur** (faite le 21/10 ; choix fait pendant la nuit, à confirmer) : effacé à la déconnexion et après envoi, jamais gardé plus que
    nécessaire ; chiffré sur le poste si possible.
    Fait (test d'abord, vu échouer) : chaque seconde gardée porte sa date ; au chargement de la page, l'audio de
    plus de **48 h** est effacé (`AUDIO_GARDE_MAX_MS`, `purgerAnciens`) ; **déconnexion voulue** (menu) : s'il
    reste de l'audio pas encore arrivé au serveur, le médecin confirme (« … il sera effacé de cet ordinateur, ce que
    le serveur a déjà reçu est gardé »), puis tout est effacé du poste ; annuler = gardé pour « Reprendre » ;
    **déconnexion automatique** (inactivité, session expirée) : gardé, pour reprendre après la reconnexion. 6
    langues. Vérifié dans un vrai navigateur (Edge, démo) : 49 h → effacé, 1 min → gardé ; refus → gardé ;
    accord → effacé ; rien en attente → aucune question ; aucune erreur JS ; aperçu sans anomalie. Après envoi,
    l'audio était déjà effacé (13.1c2). Suite complète **2194 tests** verts.
  - [x] **14.3b2 Audio du navigateur chiffré sur le poste** (faite le 24/10) : clé donnée par le serveur au médecin connecté
    (WebCrypto AES-GCM) ; un ordinateur volé ne laisse rien lire sans le mot de passe ; reprise après plantage
    vérifiée dans un vrai navigateur.
    Fait (tests d'abord, vus échouer : 8) : **clé propre à chaque médecin** (`doctors.cle_audio`, 32 octets tirés au
    hasard à la première demande, chiffrée en base, jamais remplacée — deux onglets ne peuvent pas en créer deux —,
    migration `a2b3c4d5e6f7` testée montée / descente / `alembic check`) ; `GET /api/auth/cle-audio` la donne
    seulement au médecin connecté (session révoquée = refusée, jamais en cache) ; la même à chaque connexion, pour
    « Reprendre » après une reconnexion. Navigateur : chaque seconde gardée est chiffrée (AES-GCM, vecteur neuf, liée
    à sa place : un morceau ne peut pas en remplacer un autre) ; clé gardée en mémoire seulement, non exportable,
    oubliée à la déconnexion ; **sans clé, rien n'est écrit sur le poste** (l'audio reste en mémoire et part au serveur
    comme avant) ; écritures et effacements dans l'ordre (un « reçu » n'efface jamais avant l'écriture) ; un morceau en
    clair d'avant 14.3b2 est effacé au chargement (aucun vrai patient alors). Carte des données et documents des
    règlements (fr + he) à jour. **Vrai Chrome** (démo, faux micro) : 8 s enregistrées réseau coupé → 11 morceaux,
    tous chiffrés ; navigateur **tué net** ; sur le disque : aucun début de WebM, aucun « OpusHead » (contrôle : un
    WebM écrit en clair est bien trouvé par la même recherche) ; relancé sans connexion : 0 paquet lisible ; après
    connexion, « Terminer et rédiger » renvoie le paquet (accepté), brouillon rédigé, poste vidé ; aucune erreur JS.
    Limite : un onglet resté ouvert sur un poste non verrouillé donne accès à tout (consigne au médecin, 14.5).
    Défaut vu pendant l'essai → **14.3b3**. Suite complète **2210 tests** verts ; aperçu sans anomalie.
  - [x] **14.3b3 Durée du bandeau « interrompue »** (défaut vu en 14.3b2 ; faite le 24/10) : quand rien n'est encore arrivé au
    serveur, le bandeau dit « interrompue après 0:00 d'enregistrement. Rien n'est perdu » alors que des secondes sont
    gardées sur le poste ; afficher aussi la durée gardée sur ce poste.
    Fait (test d'abord, vu échouer) : durée affichée = reçue par le serveur + gardée sur ce poste
    (`paquetsGardes.secondes`, durée de chaque morceau, lisible sans la clé : aucun son). Vrai Chrome, réseau coupé
    puis navigateur tué : « 0:00 » → **« 0:10 »**. Limite : un paquet reçu juste avant la coupure, pas encore
    effacé du poste, peut être compté deux fois (30 s au plus). Suite complète **2211 tests** verts ; aperçu sans anomalie.
  - [x] **14.3c Audio d'une écoute coupée jamais reprise** (faite le 21/10 ; choix fait pendant la nuit, à confirmer) : effacé au bout d'un délai (la transcription reste).
    Fait (tests d'abord, vus échouer) : tâche Celery `purger_audio_abandonne` chaque nuit (2 h 30 UTC) →
    `flux.purger_abandonnes` : écoute sans paquet ni reprise depuis **7 jours** (`ABANDON_JOURS`) → comme
    « Terminer » pour l'audio : **tout ce qui reste est d'abord transcrit** (l'audio en attente peut ne jamais
    l'avoir été : Whisper en panne, worker arrêté), puis l'audio est effacé (paquets, en-tête, reste décodé) ; la
    fiche propose « Relancer la rédaction » (test : brouillon rédigé depuis le texte) ; ligne d'audit
    `audio_efface`. Whisper en échec : rien d'effacé, nouvel essai la nuit suivante (test). Carte des données
    (14.1) mise à jour en français et en hébreu (48 h dans le navigateur, 7 jours sur le serveur). Suite complète **2200 tests** verts.
  - [x] **14.3d Isolation et droits** (faite le 24/10) : chaque route qui prend un identifiant (patient, consultation, fichier,
    rendez-vous, tâche, message) refuse celui d'un autre médecin (test systématique sur TOUTES les routes).
    Fait (`tests/test_isolation.py`, 76 tests) : le médecin A a de tout (patient, brouillon, consultation validée,
    écoute en direct, consultation archivée, consentement, document reçu, rendez-vous, tâche, patient archivé) ; le
    médecin B essaie **les 44 routes** qui prennent un identifiant avec ceux de A : partout la **même réponse qu'un
    identifiant inexistant** (404, même code : rien ne dit que l'identifiant existe), aucun nom ni ת״ז de A ; puis A
    réussit la même requête (contre-épreuve : le 404 vient bien de l'isolation, et B n'a rien modifié ni effacé). Une
    nouvelle route avec un identifiant fait échouer le test tant qu'elle n'y est pas ajoutée (liste lue dans le
    schéma de l'API). Identifiants dans le corps : rendez-vous, tâche, consentement d'un autre médecin (écoute en
    direct, audio), document reçu (message de résultats), contexte de Jarvis (patient, consultation), PDF d'un
    document de Jarvis, recherche des patients d'un PDF : tous refusés. **Les 22 outils de Jarvis** et les 3 outils
    de Zikaron qui prennent un identifiant : refusés avec les identifiants de A (jamais de carte « Confirmer » sur
    le patient d'un autre médecin), acceptés pour A ; une nouvelle route ou un nouvel outil avec identifiant doit être
    ajouté au test. **Un défaut trouvé et corrigé** (test vu échouer) : l'outil `lister_rdv` de Jarvis, avec le
    patient d'un autre médecin, répondait « aucun rendez-vous » (rien ne fuyait, mais réponse fausse) → « patient
    introuvable », comme tous les outils. Tout le reste était déjà isolé. Suite complète **2288 tests** verts.
  - [x] **14.3e Authentification, sessions, en-têtes, TLS** (faite le 24/10) : revue (jeton, durée, révocation, cookies, CSP, HSTS,
    limites de débit) ; `.env` (durée du jeton, mot de passe Redis).
    Revue faite le 24/10 (déjà en place, rien à changer) : mots de passe scrypt, 10 caractères au moins ; même temps
    de réponse que le compte existe ou non ; verrouillage après 5 échecs (code de double authentification compris) ;
    jeton de 20 min renouvelé seulement s'il est encore valide ; déconnexion, changement / oubli du mot de passe et
    activation de la 2FA ferment toutes les sessions ; lien « mot de passe oublié » à usage unique, 30 min, jamais
    dans les journaux ; aucun cookie (jeton dans l'onglet seulement) ; CSP stricte sans script en ligne ; limites
    de débit sur la connexion, la 2FA, l'IA. **À corriger** (tests d'abord) :
    (1) la documentation interactive de l'API (`/docs`, `/redoc`, `/openapi.json`) est ouverte à tous en
    production → fermée par défaut (`DOCS_API=true` en développement) ;
    (2) derrière le proxy HTTPS de l'hébergeur, le serveur ne fait confiance qu'à lui-même (`--proxy-headers` sans
    adresses autorisées) : HSTS jamais envoyé et limites de débit comptées pour UNE seule adresse (celle du proxy,
    tous les médecins ensemble) → `FORWARDED_ALLOW_IPS` dans `.env.example` et docker-compose ;
    (3) en-têtes : CSP complétée (`object-src 'none'`, `form-action 'self'`), `Cross-Origin-Opener-Policy` et
    `Cross-Origin-Resource-Policy` `same-origin` ;
    (4) **durée maximale d'une session : 12 h** depuis la connexion, même en restant actif (aujourd'hui, une session
    renouvelée ne finit jamais) — choix fait pendant ton absence, à confirmer.
    Question pour toi (✋) : **double authentification obligatoire** pour les vrais comptes (14.3e2 après ta réponse).
    Fait (tests d'abord, 7 vus échouer, `tests/test_sessions_entetes.py`) : (1) `/docs`, `/redoc`, `/openapi.json`
    → 404 par défaut (`DOCS_API`) ; (2) `FORWARDED_ALLOW_IPS` expliqué dans `.env.example` (lu par uvicorn, passé
    au conteneur par `env_file`) ; HSTS vérifié en https ; (3) CSP + `object-src 'none'`, `form-action 'self'`,
    COOP / CORP `same-origin` ; (4) le jeton porte l'heure de la connexion (`auth`), gardée quand il est renouvelé :
    après **12 h** (`SESSION_MAX_HEURES`), 401 et nouvelle connexion ; un jeton sans cette heure (d'avant 14.3e) est
    refusé (le médecin se reconnecte une fois). Carte des données (fr + he) et CLAUDE.md à jour. Suite complète
    **2297 tests** verts ; aperçu sans anomalie (un aléa de minutage vu une fois sur deux passages, écran
    `modifier_consultation` sur téléphone, le second passage est propre : à surveiller). Reste pour toi : ton
    `.env` (`ACCESS_TOKEN_MINUTES=20`, `REDIS_PASSWORD`) — ✋ plus haut.
  - [ ] **14.3e2 Double authentification obligatoire** (si tu le confirmes ; recommandé) : un vrai compte ne peut
    rien ouvrir tant que la 2FA n'est pas activée (démo et tests exceptés).
  - [ ] **14.3f Chiffrement et clés** : rotation de la clé possible sans perte (plusieurs clés), copie de secours
    de la clé documentée ; journaux et Redis sans donnée médicale (vérifié).
  - [ ] **14.3g Verrou de l'écoute en direct valable pour plusieurs processus** (13.1b).
- [ ] **14.4 Journal des accès, conservation et effacement** : qui a lu / modifié quoi et quand (exigé par les
  règlements), gardé la durée légale, inaltérable ; durée de conservation de chaque donnée et effacement automatique
  de ce qui n'a plus à être gardé ; sauvegardes chiffrées ET restauration testée.
- [ ] **14.5 Hébergement et sous-traitants** : hébergeur (de préférence des serveurs en Israël : AWS Tel-Aviv,
  Google Cloud, Azure Israël… à comparer), contrats ; Anthropic : accord de traitement des données et rétention
  zéro (⇒ choix final du modèle de vente, voir 13.1d : Fable 5.1 exige 30 jours de rétention) ; fournisseurs SMS et
  e-mails ; ✋ choix du propriétaire avec l'avocat.
- [ ] **14.6 Incident et fuite de données** : détection (alertes), procédure de signalement à l'Autorité et aux
  patients, un exercice.
- [ ] **14.7 Textes pour les clients** : politique de confidentialité, conditions d'utilisation, accord de traitement
  médecin ↔ MedScribe (hébreu d'abord) ; ✋ relus par l'avocat.
- [ ] **14.8 Test d'intrusion par une société extérieure** avant le premier vrai patient, failles corrigées puis
  retestées ; ✋ société choisie par le propriétaire. Plus tard, si des cliniques ou des caisses le demandent :
  certification ISO 27001 / 27799.

✋ Pour le propriétaire : un **avocat israélien** (vie privée + santé) dès 14.1 ; une **assurance cyber** ; le choix de
l'hébergeur (14.5) et de la société de test d'intrusion (14.8). **Aucun vrai patient avant la fin de la phase 14.**

## Phase 15 — Tout refaire avec une carte graphique, avant de clôturer le projet (demande du propriétaire, 20/10/2026)

**Ses mots (20/10)** : « on a fait notre max pour avoir les meilleurs résultats possibles sans payer de carte
graphique, et bientôt on recommencera tout avec carte graphique ? Je veux faire ça vers la fin du projet avant de
tout clôturer — note tout ce qu'il faut faire pour ne rien oublier. N'oublie pas que ceci est très important dans ce
projet ! » + le 19/10 : « pour la vente je veux le meilleur logiciel qui fait que tout marche parfaitement et à une
vitesse fulgurante ». **Place** : après la phase 14 (l'hébergeur, en Israël, y est choisi), avant 12.15e (les PDF de
vente décrivent le produit FINAL, ses vraies vitesses) et 12.16 (la revue finale). Chaque étape ci-dessous se fait
comme les autres : une à la fois, tests d'abord, coût annoncé avant chaque mesure payante.

**Ce qui dépend de la carte graphique, et ce qui n'en dépend pas** : seule la TRANSCRIPTION (Whisper) est limitée par
le processeur du portable ; les notes en direct et le compte-rendu (Claude, sur les serveurs d'Anthropic) ne le sont
pas : déjà mesurés sur Opus (13.1f3 : 138/138 faits dans les notes, 131/132 dans le compte-rendu). On refait donc
toute la partie son, puis toute la chaîne de bout en bout, puis les évals sur le modèle de vente.

**Ce qui a été réglé pour le portable SANS carte graphique (à revoir un par un)** :
- `WHISPER_MODEL` = large-v3-turbo, `WHISPER_MODEL_HEBREU` = ivrit.ai turbo (13.1f1e2) : les modèles « turbo » sont
  plus rapides mais un peu moins précis que les grands (large-v3, ivrit.ai large-v3) ;
- `WHISPER_MODEL_LANGUE` = `base` pour reconnaître la langue de chaque passage (13.1f1e1) : 0,9 s par passage, juste à
  ~90 % ; turbo y serait juste à ~96 % mais prenait 12 s par passage sur le portable ;
- seuils de la langue : 2 passages sûrs à 90 % d'au moins 3 s (`flux.choisir_langues`) — réglés sur ce que `base`
  donnait ;
- `WHISPER_CPU_THREADS` = 8 ; `WHISPER_TEMPERATURES` = (0, 0.4) : une seule nouvelle tentative, pour le temps ;
- paquets de 30 s, notes toutes les 150 s (`NOTES_INTERVALLE_S`) : choisis pour que le portable suive ;
- `VOCABULAIRE_WHISPER` ≤ 223 jetons, sans chiffre (13.1f1e3) ;
- le son est effacé dès qu'il est transcrit : pas de 2e transcription plus précise à la fin ;
- l'API (dictée à Jarvis) ET le worker chargent chacun leurs modèles (~3 Go chacun : remarque de 13.1f1e4).

**Chiffres à battre (mesurés sur le portable i7-1355U, gratuit)** — 13.1f1d à 13.1f1e4 et 13.1f3 :
| Mesure | Portable (processeur) |
|---|---|
| Mots mal entendus, 7 scénarios en voix de synthèse | 10 % (hébreu simple 4 %, russe / hébreu 10 %, arabe 26 %) |
| Mots mal entendus, l'heure en hébreu | 6 % |
| Médicaments de la liste bien écrits | 11/13 |
| Vitesse de Whisper (temps de calcul / durée du son) | 0,87 en moyenne, 1,05 pendant la parole (pas tout à fait le temps réel) |
| Retard des notes sur le direct (1 h) | jusqu'à 2 min 49 |
| Attente après « Terminer » avant la rédaction (1 h) | 1 min 46 (+ ~50 s de rédaction par Opus) |
| Dictée à Jarvis | 15 à 20 s |
| Langue d'un passage juste | ~90 % (`base`) |
| Défauts restants de Whisper | « 100 על 60 » → « מעל 60 » ; noms déformés (« וסק » pour Norvasc) ; langues mêlées dans un paquet |

- [ ] **15.1 Comparaison chiffrée avant d'acheter** (gratuit, Claude) : serveurs avec carte graphique HÉBERGÉS EN
  ISRAËL (contrainte de la phase 14 : amendement 13, circulaire 2/2021 du ministère de la Santé), types de carte,
  coût par mois, combien de consultations en même temps par carte, coût par médecin et par mois (pour le prix de
  349 ₪) ; et l'autre voie : services de transcription en ligne (qualité de l'hébreu médical, prix par heure, mais le
  son des patients part chez un tiers : avis de l'avocat). ✋ Choix du propriétaire.
- [ ] **15.2 Essai d'un jour sur une carte graphique louée** (quelques dollars, coût annoncé) avant tout engagement :
  installer, jouer le vrai son, mesurer — on ne s'engage que si le gain est réel.
- [ ] **15.3 Faire tourner l'application sur la carte** : réglages `WHISPER_DEVICE` (cuda) et `WHISPER_COMPUTE_TYPE`
  (float16) à la place des seuls cœurs du processeur, image Docker avec la carte (pilotes NVIDIA), service `modeles`,
  le mode processeur gardé en secours (si la carte tombe, l'écoute continue, plus lentement, avec une alerte) ;
  tests.
- [ ] **15.4 Quel Whisper avec la carte ?** (`python -m evals.ecoute_eval --comparer`, gratuit sauf la location) :
  large-v3, ivrit.ai large-v3 (non turbo), les turbo actuels, et les meilleurs modèles sortis d'ici là ; mesurer
  mots mal entendus par langue, langues mêlées, médicaments, chiffres, la tension « 100 על 60 », la vitesse. ✋ Choix.
- [ ] **15.5 Revoir chaque réglage fait pour le portable** (liste ci-dessus) : langue de chaque passage par un grand
  modèle (et seuils remesurés sur de VRAIS passages), plus de nouvelles tentatives, paquets / notes plus fréquents si
  le temps réel est large (notes toutes les 60 s ?), vocabulaire plus riche, langues mêlées dans un même paquet,
  dictée à Jarvis confiée au worker (une seule copie des modèles en mémoire).
- [ ] **15.6 Deuxième transcription, plus précise, après « Terminer »** (idée de 13.1f3c) : le compte-rendu rédigé sur
  une transcription refaite avec le plus grand modèle ; il faut garder le son jusque-là → décision de la phase 14
  (durée de conservation, chiffrement) ; mesurer le gain contre l'attente ajoutée.
- [ ] **15.7 Tout rejouer de bout en bout sur la carte** (coût annoncé) : `--son` sur les 10 scénarios dont l'heure
  en hébreu, l'enregistrement du propriétaire (`--audio`), avec les notes et le compte-rendu sur le modèle de vente ;
  tableau « portable → carte graphique » pour chaque chiffre à battre ci-dessus.
- [ ] **15.8 Évals complètes sur le modèle de vente final** (coût annoncé ; Opus 5.5 ou Fable 5.1 selon l'avocat en
  14.5) : `ecoute_eval`, `run_eval`, `jarvis_eval`, `document_eval`, `zikaron_eval` ; 2 passages pour la variabilité.
- [ ] **15.9 Charge : plusieurs médecins en même temps** : N consultations d'une heure simultanées sur une carte, file
  d'attente du worker, mémoire, retard des notes ; combien de médecins par serveur → coût réel par médecin.
- [ ] **15.10 Mettre à jour tout ce qui en parle** : `CLAUDE.md`, `.env.example`, README, docker-compose, et les PDF de
  vente (12.15e : n'y écrire une vitesse que si elle est mesurée en 15.7).

## Décisions (13/10/2026)
1. **Vrai produit à vendre** → la phase 6.3 (conformité) devient obligatoire avant le premier vrai patient.
2. **Marché : France** → base officielle BDPM, RPPS, sorties en français. Le support hébreu / base israélienne passe au second plan.
   **Remplacée le 18/10/2026 (phase 13) : marché = Israël SEULEMENT**, toutes les langues de l'interface gardées.
3. **Jarvis = argument de vente principal**, il doit être le plus intelligent possible. Mais **la base du produit**
   reste : le médecin enregistre la consultation → l'IA écoute, transcrit, résume → fichier (PDF ou autre).
   Ordre de travail : d'abord rendre ce socle fiable de bout en bout (phases 0 à 2), puis Jarvis sûr (3), puis Jarvis brillant (4+).
