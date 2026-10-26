# Étape 17.7 — Les petites lignes d'aide, écran par écran (à choisir par le propriétaire)

> **Fait le 27/10 (17.7b)** : le propriétaire a répondu « fais tes recommandations ». Toutes appliquées dans les 6 langues, avec une seule différence : n° 2 enlevée au lieu de raccourcie (« Aucun rendez-vous » est déjà écrit juste au-dessus ; l'écran est celui proposé). N° 16 gardée dans les archives seulement (pas de bouton d'ajout là-bas).

Ta demande (27/10) : « plein de lignes qui ne servent à rien ». Voici chaque petite ligne grise d'aide ou
d'explication de l'application, numérotée. Pour chacune, ma recommandation :
**G** = garder telle quelle · **E** = enlever · **R** = raccourcir (texte proposé en dessous).

**Pour répondre** : écris seulement ce qui change par rapport à mes recommandations, par exemple
« 3 G, 12 E, tout le reste comme tu proposes », ou « d'accord pour tout ». Je ferai ensuite tes choix dans les
6 langues, en une étape.

Non listées : les lignes qui donnent une **information** et non une aide (dates « Validé le… », compteurs
« 3 à faire », « Dr {nom} », « Chargement… », « Fermé », « Aucun résultat »…), et les lignes déjà retirées en 17.3
et 17.4 (« non renseigné », consultation sans enregistrement).

Les lignes marquées 🔒 touchent la sécurité, le droit ou un risque d'erreur médicale : je recommande de les garder
(au besoin raccourcies), même si elles paraissent longues.

## Connexion et inscription
| N° | Texte actuel | Reco |
|---|---|---|
| 1 | Ces informations apparaissent en en-tête de vos PDF et dans les documents rédigés par Jarvis. | **R** : « Imprimé en tête de vos PDF. » |

## Accueil
| N° | Texte actuel | Reco |
|---|---|---|
| 2 | Ajoutez vos rendez-vous : ils s'afficheront ici, de l'heure actuelle jusqu'au soir, puis ceux du lendemain. (agenda vide) | **R** : « Aucun rendez-vous. » |
| 3 | Ajoutez vos rappels ici, ou demandez à Jarvis : « Rappelle-moi de rappeler M. Dupont vendredi ». (tâches) | **R** : « Ex. : “Rappelle-moi d'appeler M. Dupont vendredi” à Jarvis. » |

## Fenêtre « rendez-vous »
| N° | Texte actuel | Reco |
|---|---|---|
| 4 | Aucun patient : cochez « Nouveau patient ». | **G** (n'apparaît que si la recherche ne trouve rien) |
| 5 | ou décochez « Nouveau patient » pour choisir un dossier existant. | **E** |

## Fiche du patient
| N° | Texte actuel | Reco |
|---|---|---|
| 6 | Aucune consultation. Enregistrez la première ci-dessus. (page Historique) | **R** : « Aucune consultation. » |
| 7 | Des allergies semblent notées dans les antécédents : rangez-les dans le champ « Allergies ». | **G** 🔒 (une allergie mal rangée ne s'affiche pas en rouge) |
| 8 | Aucun document. Ajoutez un bilan, une radio ou un courrier reçu (PDF) : l'IA le lit, vous le relisez. | **R** : « Aucun document. » |
| 9 | Mode simulation : aucun SMS n'est réellement envoyé (fournisseur pas encore branché). (page Messages) | **G** (disparaît tout seul quand le fournisseur SMS sera branché) |
| 10 | Aucun message envoyé. | **G** |

## Formulaire du dossier
| N° | Texte actuel | Reco |
|---|---|---|
| 11 | (SMS) Cochez seulement après lui avoir demandé son accord. Il peut le retirer à tout moment. | **G** 🔒 (loi sur la vie privée) |

## Enregistrement et notes en direct
| N° | Texte actuel | Reco |
|---|---|---|
| 12 | Prêt. (à côté de « Démarrer l'enregistrement ») | **E** |
| 13 | À vérifier. Touchez un point pour voir la phrase entendue. (notes en direct) | **R** : « À vérifier : touchez un point pour la phrase entendue. » |

## Consultation (brouillon et validée)
| N° | Texte actuel | Reco |
|---|---|---|
| 14 | Mesurés pendant la consultation : à la validation, ils remplacent ceux du dossier du patient. (poids / taille) | **R** : « Remplaceront ceux du dossier à la validation. » |
| 15 | Aucun traitement. (ordonnance validée vide) | **G** |
| 16 | Aucun complément. | **E** (le bouton « Ajouter un complément » suffit) |
| 17 | Informations apprises après la consultation. Le compte-rendu validé ci-dessus reste inchangé ; les compléments apparaissent datés dans le PDF. | **R** : « Ajoutés datés au PDF ; le compte-rendu validé ne change pas. » 🔒 |
| 18 | Enregistrement en cours ou interrompu : rien n'est perdu. Reprenez-le ou terminez-le depuis la fiche du patient. | **G** |
| 19 | Supprimez cette tentative puis relancez l'enregistrement ou collez la transcription. (analyse en erreur) | **R** : « Supprimez cette tentative puis recommencez. » (« collez la transcription » n'existe plus depuis 12.4) |
| 20 | Cette consultation est archivée avec le dossier du patient : restaurez le dossier pour la remettre dans l'activité. | **G** (archives seulement) |
| 21 | Chaque citation de l'IA a été retrouvée dans la transcription. (colonne contrôles) | **G** 🔒 |
| 22 | Langue parlée pendant la consultation : {langue} | **G** |
| 23 | Correction d'une consultation validée : la version actuelle sera gardée dans l'historique. | **G** 🔒 |
| 24 | Brouillon généré par IA ({modèle}, prompt {version}). Vous restez responsable du contenu. | **R** : « Brouillon rédigé par l'IA : vous restez responsable du contenu. » 🔒 (le nom du modèle et la version ne servent qu'à nous) |
| 25 | Le patient reçoit un lien sécurisé, jamais le PDF lui-même : il tape son ת״ז pour l'ouvrir. Lien valable 14 jours, 5 essais, révocable à tout moment. | **R** : « Lien sécurisé (ת״ז demandé), 14 jours, révocable. » 🔒 |

## Documents reçus (fenêtre de relecture)
| N° | Texte actuel | Reco |
|---|---|---|
| 26 | Comparez avec le PDF avant de valider : l'IA peut se tromper. Rien n'entre dans le dossier sans votre validation. | **R** : « Comparez avec le PDF : l'IA peut se tromper. » 🔒 |
| 27 | Valeurs et normes telles qu'écrites dans le document. | **E** |

## Message au patient (résultats)
| N° | Texte actuel | Reco |
|---|---|---|
| 28 | Le message ne contient ni valeur ni diagnostic : seulement l'examen et votre conseil. Rien ne part sans votre clic. | **R** : « Ni valeur ni diagnostic : l'examen et votre conseil seulement. » 🔒 |

## Messagerie (e-mails)
| N° | Texte actuel | Reco |
|---|---|---|
| 29 | Mode simulation : aucun e-mail n'arrive encore de l'extérieur (fournisseur pas encore branché). | **G** (disparaît tout seul avec le fournisseur) |
| 30 | Vos patients et vos collègues vous écrivent à cette adresse… Si vous la changez, l'ancienne ne reçoit plus rien ; elle reste à vous… | **R** : « Si vous la changez, l'ancienne ne reçoit plus rien. » |
| 31 | Choisissez un message à lire. | **E** |
| 32 | Cet e-mail n'est rattaché à aucun patient. | **G** |
| 33 | Plusieurs patients ont cette adresse : choisissez le bon. | **G** |
| 34 | La réponse part en texte simple, à l'adresse de l'expéditeur seulement. Un e-mail n'est pas confidentiel : n'y écrivez que l'utile. | **R** : « Un e-mail n'est pas confidentiel : n'écrivez que l'utile. » 🔒 |
| 35 | Pas de réponse possible : expéditeur non vérifié ou message indésirable. | **G** 🔒 |

## Mon compte
| N° | Texte actuel | Reco |
|---|---|---|
| 36 | Repris en en-tête de vos PDF et dans les certificats et courriers rédigés par Jarvis. (profil) | **R** : « Imprimé en tête de vos PDF. » |
| 37 | JPEG, PNG ou WEBP, 5 Mo maximum. Recadrée en carré ; les informations de l'appareil photo (lieu, date) sont supprimées. | **E** (un fichier refusé affiche déjà pourquoi) |
| 38 | Mot de passe, double authentification, apparence, langue et archives : « Réglages », dans le menu de votre compte… | **E** |

## Signature
| N° | Texte actuel | Reco |
|---|---|---|
| 39 | Aucune signature pour l'instant : vos PDF gardent un espace pour signer à la main. | **G** |
| 40 | Signez dans le cadre avec la souris, le doigt ou un stylet, ou importez une photo de votre signature. | **R** : « Signez dans le cadre, ou importez une photo. » |
| 41 | Photo : signature au stylo foncé sur une feuille blanche, sans rien autour. Le fond est retiré automatiquement… | **R** : « Stylo foncé sur feuille blanche. » |
| 42 | Elle est chiffrée et n'apparaît que sur vos documents. | **G** |
| 43 | Vous pourrez l'ajouter ou la changer à tout moment dans « Mon compte ». | **G** (écran après l'inscription seulement) |

## Réglages
| N° | Texte actuel | Reco |
|---|---|---|
| 44 | Profil professionnel, photo et signature : « Mon compte »… Préférences de rédaction de l'IA : bouton ⚙️ du chat de Jarvis. | **E** |
| 45 | Retenue sur votre compte : la même sur tous vos appareils. (apparence) | **E** |
| 46 | Faites glisser le curseur : tout le site prend la couleur en direct. Retenue sur votre compte après « Enregistrer »… | **R** : « Faites glisser : le site change en direct. » |
| 47 | Retenue sur votre compte : la même sur tous vos appareils. (langue) | **E** |
| 48 | Traduction en cours : certains écrans sont encore en français. (langue) | **E** (tout est traduit depuis 11.8) |
| 49 | Impossible de scanner ? Saisissez cette clé dans l'application : (double authentification) | **G** |
| 50 | Vos patients choisissent eux-mêmes un créneau libre… sur une page à votre nom, puis confirment avec un code… (page de rendez-vous) | **R** : « Vos patients réservent un créneau libre et confirment par un code. Rien de médical ne leur est demandé. » |
| 51 | Patients partis et consultations archivées : tout s'y lit sans rien désarchiver… L'export complet s'y trouve aussi. | **R** : « Patients partis et consultations archivées, en lecture seule. » |
| 52 | Une copie de tout votre cabinet… Ces fichiers contiennent des données de santé : gardez-les en lieu sûr. (export) | **R** : « Copie de tout le cabinet (ZIP). Données de santé : à garder en lieu sûr. » 🔒 |
| 53 | Depuis votre ancien logiciel : enregistrez la liste de vos patients en fichier CSV… Vous verrez ce qui sera repris AVANT de confirmer… | **G** (seul mode d'emploi de l'import) |
| 54 | Le fichier ZIP d'un export du cabinet… Les patients déjà présents sont ignorés. Vous verrez le contenu AVANT de confirmer. | **R** : « Un export MedScribe (ZIP). Vous verrez le contenu avant de confirmer. » |

## Archives
| N° | Texte actuel | Reco |
|---|---|---|
| 55 | Tapez le nom d'un patient, un motif ou une date… Zikaron, le robot qui flotte sur la page, peut aussi chercher pour vous. | **R** : « Nom, motif ou date — ou demandez à Zikaron. » |
| 56 | Zikaron, l'assistant des archives, retrouve une consultation ou un patient parti : « les consultations du jeudi 11 »… | **R** : « Ex. : “les consultations du jeudi 11”, “le dossier de M. Martin”. » |
| 57 | Une consultation « archivée à part » reste aux archives si vous restaurez le dossier : ouvrez-la ensuite pour la restaurer elle aussi. | **G** |
| 58 | Tout le dossier d'un patient, actif ou archivé, dans un seul fichier… Pour une demande d'accès du patient ou une demande légale. | **R** : « Tout le dossier en un fichier (demande du patient ou légale). » |

## Jarvis
| N° | Texte actuel | Reco |
|---|---|---|
| 59 | Relisez et corrigez si besoin avant de télécharger. (document rédigé) | **G** 🔒 |
| 60 | Relisez le message, modifiez-le si besoin, puis envoyez-le. (message de résultats) | **G** 🔒 |
| 61 | Réglages propres à cet appareil. La dictée est transcrite sur le serveur du cabinet ; l'enregistrement est supprimé aussitôt. | **R** : « Réglages de cet appareil. La dictée est effacée aussitôt transcrite. » |

**En résumé, ma recommandation** : garder 23 lignes, en enlever 11, en raccourcir 27 (les 🔒 sont toutes gardées, parfois raccourcies).
