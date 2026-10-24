# MedScribe — notes pour Claude

Assistant de documentation médicale : le praticien dicte/enregistre la consultation → transcription (Whisper local)
→ Claude rédige un **brouillon** de compte-rendu + ordonnance → le praticien corrige et **valide** (verrouillage) → PDF.
Plus un copilote conversationnel « Jarvis » qui agit sur la base via tool use.

Langue du projet : **français** (code, commentaires, messages d'erreur, commits). Le plan de travail est dans `ROADMAP.md`.

## Stack
- FastAPI + SQLAlchemy 2 + Alembic ; SQLite en local, PostgreSQL en Docker.
- `app/llm.py` : transcription faster-whisper, extraction via API Anthropic, Jarvis (`executer_commande_copilot`),
  audit pharmacologique. `LLM_BACKEND=stub` = IA simulée (démo/tests sans clé). Tout appel à Claude passe par
  `_ask_claude()` (modèle `ANTHROPIC_MODEL`, défaut `claude-opus-5-5`, repli `fallbacks="default"`, erreurs → `LLMError`)
  et le texte se lit avec `_text()` (jamais `content[0]` : les réponses commencent par des blocs de réflexion).
  SDK `anthropic` 1.x : pas de `temperature`/`top_p`/`top_k`.
- `app/worker.py` : Celery + Redis traite l'audio en arrière-plan (statut `processing` → `draft` | `error`).
- `app/security.py` : scrypt, JWT HS256, limiteur de débit Redis (fail-open). Jeton (14.3e) : `ver` (révocation),
  `auth` = heure de la connexion, gardée au renouvellement (`/auth/refresh`) → session de `SESSION_MAX_HEURES` (12)
  au plus ; un jeton sans `auth` est refusé. Documentation de l'API fermée sauf `DOCS_API=true` ; derrière un
  proxy, `FORWARDED_ALLOW_IPS` (sinon HSTS jamais envoyé, limites de débit pour une seule adresse). En-têtes dans
  `main.security_and_logging` (CSP, COOP / CORP same-origin).
- `app/crypto.py` : colonnes `EncryptedText` / `EncryptedJSON` (Fernet) pour toutes les données de santé.
- Dossier patient **permanent** (allergies, antécédents, traitements de fond, mesures, ת״ז) ≠ consultation (le jour
  même). L'IA lit le dossier via `llm.dossier_medical(patient)` (audit pharmaco, Jarvis) ; ne pas remettre de champ
  « antécédents » dans le compte-rendu (`historique_medical` ne subsiste que pour les anciens comptes-rendus).
- Mémoire patient de Jarvis : **pas de base vectorielle** (décision du 13/10/2026). L'historique est relu dans PostgreSQL
  (consultations validées, déjà chiffrées, isolées, effacées en cascade) et donné à Claude. Ne pas réintroduire ChromaDB/torch.
- `app/routers/medicaments.py` : **le registre israélien est la seule base** (étape 13.5a, `REGISTRE`) :
  `app/data/medicaments_il.txt` (~11 000 noms : marques anglaises et hébraïques + substances actives du registre du
  ministère de la Santé, `python -m app.data.maj_israel`) ; ne jamais l'éditer à la main. Autocomplétion et
  `est_medicament_valide(nom)` : alertes du brouillon (`check_grounding(ex)`), outils de Jarvis, pour TOUS les
  comptes (plus de paramètre `pays`). `ETRANGERES` = listes d'autres pays seulement RECONNUES, jamais proposées ni
  acceptées : `app/data/marques_francaises.txt` = BDPM figée le 18/10/2026 (choix du propriétaire, plus de mise à
  jour ni d'autocomplétion) → `marque_etrangere(nom)` (« Doliprane » → Jarvis propose « Paracetamol »). Avant
  elle, `ETRANGERES["Israël"]` = marques RETIRÉES du registre (13.8b, `medicaments_il_retires.txt`, fiches annulées,
  même script) : « Prozac » → « Fluoxetine » ; texte du refus dans `PROVENANCES`. `maj_israel` refuse une liste trop
  courte OU sans un `ESSENTIELS` (13.8a) et contrôle tout avant d'écrire ; fichiers écrits en fins de ligne Unix.
  Mise à jour automatique (13.8c) : tâche Celery `maj_registre_israel` (dimanche 1 h UTC) → `maj_israel.mettre_a_jour`
  dans `MEDICAMENTS_MAJ_DIR` (volume Docker `medicaments`, API + worker) ; l'API lit la plus récente des listes
  (`medicaments.plus_recente`, date de l'en-tête) et la relit seule (`rafraichir`, au plus toutes les 10 min ; dans un
  test, `rafraichir(force=True)` et remettre la liste livrée à la fin). Ne jamais tenir une copie de `REGISTRE.index`. Le prompt
  du compte-rendu (`CONSIGNE_MEDICAMENTS_ISRAEL`) et la règle 15 de `JARVIS_REGLES` demandent les noms du registre
  en lettres latines (« Acamol », « Amoxicillin »). Marques dites en hébreu : leur forme latine exacte
  vient de `app/data/medicaments_il_marques.txt` (même fiche du registre, `marques_entendues`, bloc après la
  transcription, étape 13.1f3b). Le dossier du patient (`dossier_medical`) va aussi au compte-rendu et aux notes, APRÈS
  la transcription (`bloc_dossier`, 13.1f3c) : reconnaître un nom déformé par Whisper, jamais une source de faits. Chaque ligne de ces listes porte aussi les
  molécules du médicament après une tabulation (étape 12.10c : substances du registre ; `CIS_COMPO_bdpm.txt`
  pour la liste française figée) ; `medicaments.substances(nom)` = molécules communes à TOUS les produits qui commencent
  par ce nom ; `app/doublons.py` signale la même molécule deux fois (alerte du brouillon, résultat des outils
  ajouter / modifier un médicament de Jarvis) avec la dose totale par jour seulement si elle se lit sans doute.
- Cache de prompt de Jarvis (`llm.JARVIS_REGLES`, `JARVIS_TOOLS`) : **aucun contenu variable** (patient, médecin, date)
  dans les règles ni dans les outils, ordre des outils fixe ; ce qui change va dans le dernier bloc système. Sinon le
  cache casse et le coût par message est multiplié par ~4 (`tests/test_cache_jarvis.py` le vérifie).
- Front : `app/static/app.js`, JS sans dépendance, **jamais d'innerHTML** (helper `h()`), CSP stricte.
- Agenda (`app/routers/agenda.py`) : rendez-vous stockés en **UTC** ; le navigateur envoie son fuseau (`?fuseau=`,
  le PC de dev est à l'heure d'Israël !) et des heures exactes (`toISOString`) ; « aujourd'hui » se calcule dans ce
  fuseau (Israël par défaut : `config.FUSEAU` = Asia/Jerusalem depuis 13.5b, aussi pour la date des PDF). Ne jamais comparer des heures sans fuseau. « Maintenant » passe toujours par
  `agenda.maintenant(fuseau)` (agenda, tâches `app/routers/taches.py`, date du jour de Jarvis) : une seule horloge,
  fixée dans les tests.
- Outils de Jarvis : le mode `strict` est réservé à `llm.OUTILS_STRICTS` (écriture de contenu médical). L'API
  limite les outils stricts (20 au plus ET une grammaire compilée de taille bornée : erreurs 400 le 14/10) et le faux
  serveur des tests ne le voit pas : tout ajout à `OUTILS_STRICTS` se vérifie par UNE requête réelle (refusée = non
  facturée). Les arguments de tous les outils sont revérifiés par `llm._arguments_invalides`.
- Réponses de Jarvis : jamais d'identifiant interne (« ID 3 », « n°12 ») écrit au médecin (règle 12) ; l'éval le
  refuse dans tous les scénarios (`IDENTIFIANT_INTERNE`). Une action de Jarvis qui porte `patient_id` dans son payload
  emmène le médecin sur ce dossier : ne pas en mettre pour une action qui ne doit pas naviguer (tâche, recherche).

## Carte du projet (à jour le 14/10/2026 : phases 0 à 10 faites sauf 0.2, 5.2 à mesurer, 6.2, 6.3d)
Ce que fait l'application, et où :
- **Comptes** (`routers/auth.py`, `security.py`, `totp.py`, `emails.py`) : inscription avec profil professionnel
  obligatoire (adresse du cabinet, code postal à 7 chiffres, licence...), 2FA TOTP, verrouillage, inactivité, mot de passe oublié, photo du
  médecin (`photos.py`, JPEG ré-encodé), préférences de rédaction de l'IA, journal d'audit consultable.
  Signature (étape 12.7, `signatures.py`) : dessinée (cadre `panneauSignature`) ou photographiée, fond retiré
  (seule l'encre, PNG transparent recadré), `doctors.signature` chiffrée et différée, demandée après l'inscription
  (`#/signature`, « Plus tard »), apposée par `pdf._signature` sur compte-rendu, ordonnance, documents de Jarvis et
  résumé médical, jamais sur le consentement du patient.
- **Patients** (`routers/patients.py`) : dossier permanent (allergies, antécédents, traitements de fond, ת״ז, caisse...),
  recherche mot par mot (`filtre_nom`), archivage (patient avec consultations validées) ou suppression, export complet
  (JSON, bouton dans les Archives ; patient actif OU archivé : `get_patient_or_404(archive=None)`), résumé médical en
  PDF pour le patient (`GET /patients/{id}/resume-medical`, `pdf.render_resume`, titres dans la langue du patient, 12.6).
- **Archives** (étape 12.13, `routers/archives.py`, `#/archives`, entrée par les Réglages) : patients partis et
  consultations archivées à part, tout en LECTURE seule sans désarchiver (dossier, consultations, PDF) ; restauration
  au choix (routes `restore` : un patient revient sans ses consultations archivées à part) ; couleurs
  `couleurs.palette_archives()` posées par `route()` (non retenues) ; Jarvis caché (`body.en-archives`) et sans accès.
  **Zikaron** (étape 12.14, `app/zikaron.py`, route `routers/zikaron.py` `POST /api/archives/zikaron`, bloc
  `panneauZikaron` en haut de l'accueil des archives) : l'agent des archives, 4 outils (`ZIKARON_TOOLS` :
  chercher — « jeudi 11 » trouvé par le serveur avec `jour_semaine` + `jour_du_mois`, jamais calculé par l'IA —,
  lire, ouvrir, proposer une restauration → carte « Restaurer » ; seul le clic appelle les routes `restore`). Il ne
  voit que les archives de CE médecin, n'écrit rien ; règles `ZIKARON_REGLES` fixes (cache) ; cartes cliquables =
  résultat de la dernière recherche (`resultats`), jamais le texte de l'IA. Aucun outil commun avec Jarvis (test).
  Éval : `evals/zikaron_eval.py` (13 scénarios, 24/26 le 18/10 puis homonymes corrigé 2/2 ; ~0,01 $ par message ;
  vérificateur testé par `tests/test_zikaron_eval.py` ; cabinet de Tel-Aviv depuis 13.6a3 : patients `NOMS` en
  lettres latines ou en hébreu selon la langue du médecin, médicaments du registre, aucune consultation
  vendredi ni samedi ; Opus 5.5 26/26 le 20/10).
- **Consultations** (`routers/consultations.py`, `worker.py`, `brouillon.py`) : consentement du patient = son nom
  complet **tapé** et vérifié côté serveur (`app/consentement.py` : règle, UN texte juridique israélien en hébreu
  `TEXTE` (étape 12.11 ; le texte français est retiré en 13.5c), phrase donnée à l'écran par `/api/config`,
  PDF de consentement créé au clic « Démarrer » puis rattaché à la consultation, texte PROVISOIRE à faire valider) ; audio (Celery) ou texte → brouillon (compte-rendu + ordonnance, registre israélien,
  audit pharmaco) → validation (verrou) → compléments datés → PDF (`pdf.py` : en-tête du cabinet, signature).
  Examen clinique (13.1f2b) : `compte_rendu.examen_clinique` (constatations dites par le médecin) et `mesures`
  (`poids_kg`, `taille_cm` mesurés ce jour, sinon null) ; alertes `chiffres_non_dits` ; à la VALIDATION seulement,
  poids / taille remplacent ceux du dossier (`_mesures_au_dossier`, choix du propriétaire) ; enregistrer un
  compte-rendu reçu par `CompteRenduOut.a_enregistrer()` (jamais `exclude_none` : les mesures vides comptent).
  **Écoute en direct** (étape 13.1b, `app/flux.py`, tables `flux_audio` / `paquets_audio`) : consultation créée au
  clic « Démarrer » (`POST .../consultations/direct`, consentement vérifié là), paquets WebM de ~30 s
  (`/direct/paquets`, segment + numéro, renvoi ignoré), `/direct/fin` → brouillon par `extract_from_text` comme
  avant. Tâche `worker.transcrire_flux_celery`, un tour à la fois (`flux.verrou`) : on ne décode QUE des Clusters
  WebM complets avec l'en-tête remis devant (coupé ailleurs = audio perdu, vu le 18/10), puis on transcrit jusqu'au
  dernier silence (VAD) ; texte ajouté et paquets effacés dans la même transaction. Tests : faux Clusters qui portent
  chacun un mot (`tests/test_ecoute_directe.py`) ; `flux._decoder`, `flux._paroles`, `llm.transcrire_audio` se
  remplacent dans les tests.
  Navigateur (13.1b2, `recorderPane`) : en WebM, un paquet toutes les 30 s (`PAQUET_MS`, 32 kbit/s), envoyés dans
  l'ordre et réessayés ; « Terminer » envoie la fin avec le nombre de paquets puis ouvre le brouillon ; sans WebM
  (ancien Safari), ancien envoi d'un seul fichier + « Générer ».
  Coupure (13.1c, serveur) : `ConsultationOut.direct` (`ouvert`, `segment` du prochain enregistreur, `secondes`
  reçues : champ `duree_ms` de chaque paquet), `en_direct` dans la liste de la fiche ; `/direct/reprise` rouvre (même
  expirée) ; un paquet reçu sur une consultation expirée la rouvre ; `/direct/fin` sur une consultation en erreur qui a
  gardé son flux = « Relancer ». Une écoute en direct n'est jamais « à supprimer et recommencer ».
  Navigateur (13.1c2) : `paquetsGardes` (IndexedDB `medscribe-direct`, un morceau par seconde, effacé quand le paquet
  est reçu) ; micro coupé / fiche quittée = COUPURE (jamais « Terminer ») ; `bandeauxDirect` sur la fiche (Reprendre :
  paquets gardés d'abord, puis nouvel enregistreur) ; `navigator.locks` (un onglet par consultation), Wake Lock,
  `DUREE_MAX_S` = 1 h. Chiffré sur le poste (14.3b2) : AES-GCM (WebCrypto), clé du médecin `doctors.cle_audio`
  (tirée une fois, jamais remplacée) donnée par `GET /api/auth/cle-audio` au médecin connecté, gardée en mémoire
  seulement (`cleAudioPoste`, non exportable, oubliée par `logout`) ; sans clé, rien n'est écrit sur le poste ; jamais
  d'audio en clair dans IndexedDB (test). 48 h au plus, effacé à la déconnexion voulue (14.3b). Dans `tools.apercu_ui`, viser `div.alerte-direct` (le `p.alerte-direct` caché de
  l'enregistreur porte la même classe).
  Notes en direct (13.1d, `app/notes.py`) : `notes.mettre_a_jour` après un tour de transcription (worker), si texte
  nouveau et `NOTES_INTERVALLE_S` passé ; UNE requête (pas de conversation à rejouer) : transcription en blocs figés
  aux fins des appels précédents (`flux_audio.notes_coupes`), cache sur le dernier, langue + points déjà notés APRÈS ;
  `NOTES_REGLES` fixes ; point gardé seulement si sa citation est retrouvée (`notes.verifier`). Un point par sujet sans
  perdre un chiffre, place restante dite après le cache, `NOTES_MAX` 150 (13.1f2c : 100 étaient atteints vers 40 min). Notes chiffrées sur
  `flux_audio` (effacées avec lui), dans `direct.notes` et `PaquetOut.notes`. Un échec ne touche jamais la
  transcription. Réglages `NOTES_MODEL` / `NOTES_EFFORT` / `NOTES_DIRECT` (éteint dans `tests/conftest.py`, allumé
  par la fixture `actives` de `tests/test_notes_direct.py`). Démo : `notes.NOTES_DEMO` (un point par paquet, sans IA).
  Navigateur (13.1d2) : `listeNotes(notes)` (un `<details>` par point, phrase entendue en `dir="auto"`), section
  `notes-direct` sous l'enregistreur (`afficherNotes`, réponse des paquets et de la reprise), résumé replié sur le
  bandeau « interrompue » ; aperçu : étape `ecoute_notes`.
  Langues (13.1f1e1) : la langue de CHAQUE passage (VAD) est reconnue par un petit modèle (`WHISPER_MODEL_LANGUE`,
  `base` : 0,9 s par passage ; turbo en met 12, Whisper lit toujours 30 s), `llm.langues_probables`, choisie parmi
  `flux.langues_attendues` (patient, médecin, hébreu) + langues entendues sûrement (2 passages sûrs à 90 % d'au
  moins 3 s : UN seul a déjà ajouté l'arabe à tort pour toute une heure d'hébreu ; `flux_audio.langues`, avec la
  langue du dernier passage) ; peu sûr → langue du passage d'avant (`flux.choisir_langues`). Régler ces seuils sur
  de VRAIS passages du serveur (vraie chaîne `flux`), jamais sur les passages de synthèse seuls. Une seule langue →
  le morceau entier en un appel, langue imposée ; plusieurs → un appel par langue (passages mis bout à bout) et
  chaque mot remis à sa place (`transcrire_audio(..., mots=True)`). Dans les tests, remplacer AUSSI
  `llm.langues_probables`.
  Deux modèles (13.1f1e2, choix du propriétaire) : `WHISPER_MODEL` = large-v3-turbo pour tout sauf l'hébreu,
  `WHISPER_MODEL_HEBREU` = ivrit.ai pour les passages en hébreu (`llm.modele_whisper(langue)`), chargés une fois
  chacun (`llm._modeles_whisper`, ~3 Go de mémoire avec `base`), `WHISPER_CPU_THREADS` = 8, au plus une nouvelle
  tentative (`WHISPER_TEMPERATURES`). Fichier entier (dictée à Jarvis, ancien envoi d'un bloc) : `transcrire` lit
  d'abord la langue par `base` ; hébreu à 50 % → ivrit.ai, sinon turbo qui reconnaît la langue. Tests : un seul
  modèle (`WHISPER_MODEL_HEBREU` vide dans `conftest`) ; `_get_whisper` prend la langue (faux : `lambda *_:`).
  Mots donnés à Whisper (13.1f1e3) : `llm.VOCABULAIRE_WHISPER[langue]` (mots d'une consultation + 14 marques du
  registre israélien `MEDICAMENTS_WHISPER`, dans l'alphabet de la langue, JAMAIS de chiffre, ≤ 223 jetons : test),
  donné à chaque appel dont la langue est connue (rien si Whisper la reconnaît lui-même) ; ~10 % de temps en plus
  (hébreu +15 %). Phrases inventées retirées par `llm._invente` : segment qui finit plus de 0,5 s APRÈS la fin du son
  (Knesset d'ivrit.ai, « abonnez-vous » en arabe, vus le 19/10) ou fin de vidéo connue (`PHRASES_INVENTEES`, segment
  entier seulement). L'éval compte les médicaments de la liste bien écrits / écrits sans avoir été dits.
  Modèles téléchargés AVANT le premier enregistrement (13.1f1e4) : `python -m app.modeles` (`modeles.necessaires` =
  les 3 réglages ; déjà là = rien ; dossier sans `model.bin` = téléchargement interrompu, refait) ; Docker :
  service `modeles` dont l'API et le worker attendent la réussite ; le worker les charge à son démarrage
  (`worker.precharger`, signal `worker_process_init` ; un échec ne l'arrête jamais).
  Fin (13.1e) : compte-rendu en UNE requête sur toute la transcription, envoyée en continu (`_ask_claude(en_continu=
  True)`, plafond `EXTRACTION_MAX_TOKENS` = 64 000 : le SDK refuse plus de ~21 000 sans continu) ; coupée → refaite
  une fois en effort `medium`. Transcription d'1 h ≤ `schemas.TRANSCRIPTION_MAX` (120 000 caractères) partout.
- **SMS aux patients** (étape 11.11, `app/sms.py`, table `messages`) : `envoyer_sms` = SEUL point d'envoi (accord
  daté du patient coché par le médecin, portable au format international, 6 SMS au plus, limite sur 24 h, historique
  chiffré, journal sans contenu). `SMS_BACKEND=simulation` (seul possible) : rien ne part ; le vrai fournisseur se
  branche dans `_transmettre`. **Rappels 24 h** (11.12, `app/rappels.py`) : Celery beat toutes les heures (service
  `beat`), une fois par horaire (`rendez_vous.rappel_pour`), heure du cabinet (`doctors.fuseau`), jamais le motif.
  **Message de résultats** (11.13, `app/resultats.py`, `routers/messages.py`) : modèles fixes « bons » / « à revoir »
  (le MÉDECIN décide, jamais Jarvis), aperçu modifiable, envoi au clic ; outil Jarvis `preparer_message_resultats`.
  Numéro dans un SMS : `sms.numero_dans_texte` (marques de gauche à droite en hébreu / arabe).
- **Israël seulement** (étapes 13.5a à 13.5d) : plus de pays du cabinet (colonne `doctors.pays` et `app/pays.py`
  supprimés en 13.5d ; un « pays » envoyé par un ancien écran est ignoré). Tout compte est israélien : `fuseau`
  Asia/Jerusalem (valeur Python ET de colonne ; les anciens comptes de France y sont passés par la migration
  `f0a1b2c3d4e5`, `tests/test_migration_israel.py`), langue hébreu si l'écran d'inscription n'en donne pas, code postal
  à 7 chiffres (`ProfilIn._code_postal` ; un ancien code à 5 chiffres reste affiché, à corriger à la prochaine
  modification du profil), téléphone du cabinet lu en Israël, consentement en hébreu, SMS seulement vers les
  portables israéliens (+972, `sms._numero_mobile`). Médecin : licence (מ.ר.) = SEUL identifiant (colonnes `rpps`,
  `numero_am` supprimées) ; patient : ת״ז (`schemas.tz_valide`) et caisse maladie (colonne `numero_secu` supprimée).
- **Téléphones** (`app/telephones.py`, `phonenumbers`) : pays choisi + numéro → E.164, refusé s'il n'existe pas
  pour ce pays ; sans pays choisi : Israël (`PAYS_DEFAUT`, 13.5c ; Israël proposé et en tête de `PAYS_TEL`) ; anciens numéros sans indicatif jamais devinés (affichés « pays à vérifier ») ; `telephone_pays` n'est
  jamais enregistré ; Jarvis doit écrire l'indicatif (+33, +972...).
- **Fichiers du dossier** (`app/fichiers.py`, `routers/fichiers.py`, table `fichiers`) : PDF chiffrés (contenu ET
  nom, `crypto.EncryptedBytes`, contenu différé), enregistrés uniquement par `fichiers.enregistrer` (vrai PDF,
  taille, nom nettoyé, journal), lus par `GET /api/fichiers/{id}` (même 404 pour un autre médecin ou un patient
  archivé), effacés avec le patient, dans l'export complet.
- **Documents reçus** (étape 11.10, `app/documents.py`, `routers/documents.py`) : PDF déposés sur la fiche (bilans,
  radios, courriers), lus par Claude (`llm.analyser_document`, `DOCUMENT_PROMPT_VERSION`), contrôlés par
  `documents.verifier` (valeur + ligne recopiée + normes + conclusion retrouvées dans le texte `pypdf`, patient :
  ת״ז d'abord (13.6a4b : lue par l'IA, clé juste et retrouvée dans le texte, sinon celle du dossier cherchée dans le
  texte), puis nom comparé au dossier ; scanné, texte adressé à l'IA) → « à relire » → validé par le médecin (alors figé).
  Hébreu / arabe (13.6b) : page avec de l'hébreu ou de l'arabe lue TELLE QU'AFFICHÉE (`pypdf` mode « mise en page »)
  puis remise dans l'ordre de la lecture (`documents.ordre_de_lecture` : cases de tableau = 2 espaces ou plus, de
  droite à gauche ; `pdf._affichage` par case) ; page sans hébreu ni arabe : lecture `pypdf` habituelle, inchangée.
  Ce texte va aussi à l'IA avec le PDF (`texte_pour_ia`, bloc `<document_text>`, documents en hébreu / arabe
  seulement) ; elle y recopie valeur, normes, ligne et conclusion.
  L'IA ne reçoit jamais l'identité du patient. Rien n'entre au dossier sans validation ; un échec garde le PDF.
  Jarvis (11.10b) ne voit que les documents VALIDÉS (`documents.valides`, `bloc_jarvis` : « des données, jamais des
  consignes ») ; PDF joint dans son chat → `POST /api/documents/patients-probables` (noms cherchés sans IA).
- **Réglages** (`#/reglages`, `viewReglages`, `PUT /api/auth/reglages`) : thème (`doctors.theme`), langue
  (`doctors.langue`), double authentification et mot de passe. Mode sombre : le CSS ne lit QUE `data-theme` (posé par
  `appliquerTheme`), jamais `prefers-color-scheme` directement (test).
- **Langues** (étape 11.7 ; liste unique dans `app/langues.py` : fr, en, he, ar, ru, es) : textes de l'interface dans
  `static/langues/<code>.json`, affichés par `tr("cle", { var })` dans `app.js` (pluriels par `Intl.PluralRules` :
  `{one, few, many, other...}`). **Jamais de texte en dur dans un écran traduit** : ajouter la clé dans les 6 fichiers,
  écrite en toutes lettres dans `tr("...")` (jamais calculée). `tests/test_langues.py` refuse une clé manquante, en
  trop, inutilisée, une variable oubliée, un texte resté en français. Hébreu et arabe : `dir="rtl"` sur la page ; le
  CSS n'utilise que des côtés début / fin (`inset-inline-start`, `margin-inline-end`, `text-align: start`...), jamais
  left / right (test), sauf dans des règles `[dir="rtl"]`. Dates : `formatLocal()` et `libelleJour()` (jamais
  `"fr-FR"` en dur). Texte saisi (nom, adresse, motif...) placé dans une phrase ou une liste : `isoler(texte)`
  (sinon mal ordonné en hébreu / arabe) ; caractères de sens toujours écrits `\u2068`, jamais tels quels (test).
  **Serveur** (`app/i18n.py`) : mêmes dictionnaires ; langue = en-tête `Accept-Language` (envoyé par `api()`) ;
  message pour le médecin = `ErreurApi(status, "serveur.cle")` (réponse `detail` + `code`) ou `t("cle")`, jamais
  `HTTPException("texte")` (test). E-mails : langue du compte. **PDF** (`app/pdf.py`) : langue du médecin, police
  DejaVu fournie (`app/polices`), sens par paragraphe, lignes de droite à gauche (ou de gauche à droite contenant
  de l'hébreu / de l'arabe) découpées avant la remise en ordre (`python-bidi`, `arabic-reshaper`), données insérées
  dans une phrase toujours via `_iso()` (isolement refermé / rouvert quand la ligne est coupée) ; le PDF de
  consentement et celui « sans enregistrement » sont toujours en hébreu (texte lu par le patient), pas dans la langue
  du médecin. Signes miroirs (parenthèses, crochets, « ») retournés dans les passages de droite à gauche par
  `_affichage` (étape 12.11b : python-bidi 0.6 ne le fait pas ; niveaux lus avec `debug=True`, garde-fou). **Jarvis** : langue du COMPTE dans le bloc qui lui est propre (`bloc_langue`),
  jamais dans `JARVIS_REGLES` (communes à tous, cache partagé) ; textes affichés par le serveur via `traduire()`.
  **Langue de la réponse** (13.7) : celle du MESSAGE (règle « LANGUE » de `JARVIS_REGLES` / `ZIKARON_REGLES`),
  reconnue par le serveur (`langues.langue_de_reponse` : lettres pour hébreu / arabe / russe, petits mots pour
  français / anglais / espagnol ; sinon conversation, sinon compte) et dite dans le DERNIER bloc du système
  (`llm.rappel_langue`, après le cache). Documents de Jarvis : langue du compte sauf demande. Haiku suit mal la
  règle seule (répond en français, la langue des règles) : mesurer la langue sur Opus.
- **Agenda** (`routers/agenda.py`) : rendez-vous sans chevauchement, frise de l'accueil (`/prochains`), mois
  (`#/agenda/AAAA-MM/AAAA-MM-JJ`). **Tâches** (`routers/taches.py`) : rappels datés, bloc à droite de l'accueil.
- **Jarvis** (`routers/copilot.py` + `llm.py`) : chat (texte, image, dictée micro transcrite en local par
  `/api/copilot/transcrire`, lecture à voix haute). 26 outils dans `JARVIS_TOOLS` (dont `ajouter_examen_clinique`, 13.1f2b3) : patients (rechercher, créer,
  dossier, supprimer avec confirmation), brouillon et ordonnance (médicaments, examens, symptômes, diagnostic,
  recommandations), compléments, historique, résumé avant consultation, recherche dans la patientèle, documents
  (certificat/courrier → PDF), navigation (`ouvrir_page`), tâches, agenda (annulation avec confirmation). Règles
  numérotées dans `JARVIS_REGLES` ; ce qui est sensible ou irréversible passe par une **confirmation dans le chat**
  (`status: "confirmation"`, gérée par `askConfirmation` dans `app.js`).
- **Front** (`static/app.js`, un seul fichier) : routeur sur `location.hash` (`route()`), menu des patients à gauche,
  puce du compte en haut à droite, `viewAccueil`, `viewAgenda`, fiche patient, consultation, panneau Jarvis.
- **Cabinet de démo** (étapes 12.1, 12.15c et 13.3, IA simulée) : UN seul, israélien (le cabinet de Paris est
  supprimé) : Dr נועה ברק à Tel-Aviv, tout en hébreu ; données dans `app/demo_cabinet_il.py` (ת״ז valides, caisses,
  +972, médicaments du registre israélien, pas de rendez-vous vendredi et samedi), remplissage par
  `demo_cabinet.remplir(db)`. `tools.demo` l'ouvre et recrée une ancienne `demo.db` de Paris (reconnue à la ville du
  compte de démo) ; `tools.presentation` y prend les captures des 3 PDF de vente (patiente `PATIENTE` = כהן מרים).
  Démo publique (`DEMO_MODE`, `app/demo.py`) : petit cabinet israélien, 2 patients.
- **Tests** : `tests/conftest.py` (faux serveur Claude `claude`, `make_doctor`, `PROFIL`, `TEXTE`, `texte_systeme`),
  cabinet ISRAÉLIEN par défaut (13.4) : `PROFIL` = Tel-Aviv, code postal à 7 chiffres, +972, médecin francophone
  (`langue: fr`, textes attendus en français) ; patient de la fixture = portable +972 et ת״ז ; médicaments du
  registre israélien (Acamol, Nurofen, Moxypen…). Le PDF de consentement est en hébreu :
  relire ses paragraphes en remplaçant `pdf._p` (le texte extrait par `pypdf` est dans l'ordre visuel).
  Front : ne jamais passer `x && h(...)` ni `cond ? h(...) : null` directement à `append()` du navigateur (il écrit
  « null ») : le mettre dans un `h()` (qui ignore null) ; `tests/test_affichage_null.py` le vérifie.
  `tests/test_jarvis.py` (`appel_outil`, `tour_outils`, `tour_texte`, `jarvis_appelle`, `chat`, `journal`) ;
  `resultat_outil` (`test_jarvis_patients.py`) lit le tool_result renvoyé à Claude (`is_error` absent si succès).
  Heure figée : monkeypatcher `agenda.maintenant`. Sortie lisible : `pytest -q -p no:logging -o addopts=""`.
- **Évals** : `evals/jarvis_eval.py` (60 scénarios, **60/60** en v3.13 ; chaque scénario = situation + message +
  vérificateur, et `tests/test_jarvis_eval.py` prouve que le vérificateur détecte bon ET mauvais comportement) ;
  `evals/run_eval.py` (comptes-rendus) ; `evals/document_eval.py` (documents reçus, 16/16 en `d1.1` ; vérificateur
  testé par `tests/test_document_eval.py` ; depuis 13.6a4 : laboratoire de Tel-Aviv, mg/dL, documents en anglais et
  en hébreu ; PDF en hébreu fabriqués par `_pdf_lignes` en ordre visuel ou logique (même page affichée), tableau
  hébreu case par case ; vrai PDF d'Edge `evals/pdf/bilan_hebreu_navigateur.pdf`, refait par `--pdf-navigateur`) ; `evals/ecoute_eval.py` (écoute en direct, 13.1f : scénarios
  `evals/ecoute_scenarios.py` (+ l'heure en hébreu `evals/ecoute_scenario_1h.py`) rejoués comme en direct avec les vraies notes et le vrai compte-rendu, contrôles exacts
  + juge IA ; `--modele claude-haiku-5-5` pour la mise au point ; vérificateur testé par `tests/test_ecoute_eval.py` ;
  médicaments d'un scénario = noms du registre israélien (liste `medicaments`, test) ; `faux_cr` = paires (valeur
  dépassée, valeur qui la corrige) ; juge coupé → refait en effort `medium` (13.1f2) ;
  le texte du faux rendez-vous du propriétaire `docs/faux_rendez_vous.md` = `--script proprietaire-fr` ; **vrai son**
  (13.1f1c) : `--son` = voix de synthèse de Windows (`evals/ecoute_son.py` : pas de voix française ; sons gardés dans
  `evals/son/`), `--audio <fichier>` = un enregistrement, découpés en paquets WebM comme le navigateur et passés par la
  vraie chaîne `flux` + vrai Whisper (`ecouter`) ; `--sans-ia` = seulement Whisper, gratuit →
  `evals/ecoute_son_rapport.md` ; tests `tests/test_ecoute_son.py`). Historique des mesures : `ROADMAP_archive.md`. **Interface** : `tools/apercu_ui.py` (parcours Playwright, réponses de Jarvis
  simulées par `page.route`, faux micro de Chrome ; navigateur en `fr-FR` : les parcours attendent des textes français ; horloge de la démo à 10 h, serveur
  et navigateur, pour tourner à toute heure). **Design** (étape 12.12b, style « Indigo » choisi par le
  propriétaire) : toutes les couleurs qui suivent la teinte du site viennent de `app/couleurs.py` (`palette(teinte)`,
  OKLCH, ramenées dans le sRGB, assombries / éclaircies jusqu'au contraste 4,5:1 ; `tests/test_couleurs.py` le
  vérifie pour les 360 teintes). Les valeurs du haut de `style.css` = `palette(DEFAUT)` (indigo) : ne pas les éditer
  à la main ; les dégradés (`--accent-fond`, `--nav-fond`, `--jarvis-fond`) se calculent en CSS à partir d'elles.
  Avatars des patients : `classeAvatar(id, nom)` → `av-0` à `av-5`. **Couleur choisie par le médecin** (12.12c) :
  `doctors.couleur` (teinte, vide = origine), `me.palette` posée par `appliquerCouleurs` (CSSOM) ; barre arc-en-ciel
  des Réglages (`panneauCouleur`, table `GET /api/couleurs`, seule route de l'API gardée en cache : `API_EN_CACHE`).

## Nouvelles demandes du propriétaire
**Décision du 18/10/2026 (phase 13 de la ROADMAP)** : le produit est vendu en **Israël seulement** ; la France
(cabinet de démo, RPPS, NIR, consentement français, colonne du pays…) est retirée du produit (13.2 à 13.5d ; les
évals en 13.6) : ne plus rien ajouter pour la France. Les **6 langues** de l'interface restent (médecins israéliens francophones,
russophones, arabophones…). Évals : accord du propriétaire quel que soit le coût, mais **toujours le prévenir
du coût AVANT** (il vérifie le solde du compte).
**Modèles d'IA (choix du 18/10)** : pour la vente, le MEILLEUR modèle quel que soit le coût (il augmentera le prix) ;
pour tout ce qui est essai / mise au point, presque rien à payer. Donc tout modèle est un réglage (`ANTHROPIC_MODEL`,
`NOTES_MODEL`...), jamais écrit en dur ; tests = faux serveur, démo = IA simulée, essais réels et mise au point des
évals = Haiku 5.5, vérification finale seulement sur le modèle de vente (coût annoncé avant). Fable 5.1 (le plus
capable) exige 30 jours de rétention chez Anthropic : choix final avec l'avocat en 14.5.
**Carte graphique (phase 15, demandée le 20/10, « très important »)** : tout ce qui a été réglé pour le portable sans
carte graphique (modèles turbo, `base` pour la langue, seuils, 8 cœurs, paquets de 30 s, son effacé tout de suite...)
est listé dans la phase 15 de la ROADMAP avec les chiffres à battre : la refaire vers la fin, avant de clôturer. Tout
nouveau réglage choisi « parce que le portable est lent » doit y être ajouté.
**Sécurité (phase 14, demandée le 18/10, « très important »)** : niveau exigé par la loi israélienne (amendement 13,
règlements de 2017 sur la sécurité des données, circulaires du ministère de la Santé) ; **aucun vrai patient avant la
fin de la phase 14** ; ne jamais écrire « conforme » ou « validé par un avocat » tant que ce n'est pas vrai.
Les écrire d'abord dans `ROADMAP.md` (nouvelle phase, étapes numérotées, en reprenant ses mots), poser une question
seulement si un choix lui revient vraiment (avec une option recommandée), puis les faire **une par une** avec la
méthode ci-dessous. Il veut un résultat soigné (« parfait ») plutôt que rapide, et des explications en français simple.

## Invariants à respecter
- Isolation par médecin : tout accès passe par `get_patient_or_404` / `_get_consultation` (même 404 qu'un id inexistant).
- Aucune donnée médicale en clair en base, dans les logs ou dans `audit_logs`.
- Une consultation `validated` ne se modifie plus par le PATCH ; PDF seulement si validée. Deux exceptions : des
  **compléments datés** s'y ajoutent (`POST /consultations/{id}/complements`), jamais modifiés ni supprimés ; et une
  **correction** (`POST /consultations/{id}/modification`, étape 12.5) qui range d'abord l'ancienne version dans
  `consultations.versions` (chiffré). Rien n'est jamais effacé du dossier médical.
- Chaque action métier écrit une ligne d'audit (`app.audit.log`, commit par l'appelant).
- `prompt_version` ≤ 10 caractères, `model` ≤ 60 (contrainte PostgreSQL).
- L'IA ne doit rien inventer : citations mot pour mot vérifiées par `check_grounding`.

## Commandes
```bash
pip install -r requirements-dev.txt
ruff check .
pytest --cov=app
python -m pip_audit -r requirements.txt -r requirements-dev.txt   # failles connues des bibliothèques (14.3a)
alembic upgrade head && uvicorn app.main:app --reload
docker compose up --build          # api + worker + postgres + redis
python -m evals.run_eval --repeat 3                     # comptes-rendus (vraie API, payant)
python -m evals.jarvis_eval --repeat 3 --only <ids...>    # Jarvis (vraie API, payant)
python -m evals.document_eval --repeat 2                 # documents reçus (vraie API, payant)
python -m evals.zikaron_eval --repeat 2                  # Zikaron, agent des archives (vraie API, payant)
python -m evals.ecoute_eval [--modele claude-haiku-5-5]  # écoute en direct : notes + compte-rendu (vraie API, payant)
python -m evals.ecoute_eval --son --sans-ia [--whisper <modèle>]  # vrai son → vrai Whisper, sans Claude (gratuit, lent)
python -m evals.ecoute_eval --comparer                    # modèles de Whisper côte à côte (evals/ecoute_son_comparaison.md)
python -m app.modeles                                   # télécharge les modèles de Whisper (~3 Go, une fois)
python -m tools.demo [--reset]                          # démo complète du cabinet israélien (demo.db, IA simulée, :8001)
```
Sous Windows, préfixer les scripts Python qui affichent des accents par `PYTHONIOENCODING=utf-8`.

## Méthode de travail (demandée par le propriétaire)
- **Commencer chaque session par `ROADMAP.md`** : état, actions en attente côté propriétaire, prochaine étape.
  Les phases 0 à 11 (terminées) sont dans `ROADMAP_archive.md` : ne pas la lire, y chercher (grep) un numéro
  d'étape seulement si le code ou une question y renvoie.
- **Économiser les tokens** (demande du propriétaire, 17/10) : une session par étape (il fait `/clear` après le
  résumé) ; lire seulement les parties utiles des gros fichiers (`app.js` ~165 Ko : grep puis lecture ciblée) ;
  ruff + tests de l'étape d'abord, la suite complète **une seule fois** à la fin ; ne regarder que 2 ou 3 captures
  de l'aperçu (l'écran modifié, une en hébreu ou sur téléphone) et le PDF seulement s'il a changé.
- **Une étape de la ROADMAP à la fois** : coder → tester → cocher l'étape dans ROADMAP.md avec une note (ce qui a
  été fait, chiffres, limites) → **un commit** en français expliquant le pourquoi → résumé au propriétaire →
  proposer l'étape suivante et attendre son accord.
- Prouver un bug par un test qui échoue avant de le corriger ; un bug connu non corrigé = `xfail(strict=True)`.
  Pour une fonctionnalité aussi : écrire les tests, **les voir échouer**, puis coder.
- Un échec d'éval se lit avant d'être corrigé : vérifier si c'est Jarvis ou le vérificateur qui se trompe (faux
  négatif déjà vu le 14/10), et le dire honnêtement au propriétaire.
- **Les évaluations appellent la vraie API et coûtent de l'argent : toujours annoncer le coût et demander l'accord**
  avant de les lancer (`--only` pour ne rejouer que quelques cas). Les tests, eux, n'appellent jamais la vraie API
  (faux serveur Claude : fixture `claude` de `tests/conftest.py`).
- Toute modification du prompt d'extraction → incrémenter `PROMPT_VERSION` puis re-mesurer.
- **PDF de vente** (`docs/presentation/presentation_{fr,he,en}.html` + `presentation.css` →
  `python -m tools.presentation [fr|he|en]`, étapes 12.3 et 12.15) : **GELÉS jusqu'à 12.15e** (décision du
  propriétaire, 20/10 : « finir le projet et après construire le PDF de vente », trop de changements d'ici là). Ne
  plus les modifier ni les reconstruire à chaque étape ; ne pas réparer `tools.presentation` s'il casse, ni ses
  tests liés aux données de la démo : tout est refait en une fois en 12.15e. Ils décrivent encore l'ancien produit
  (France comprise) : à ne pas envoyer aux médecins d'ici là. En 12.15e : les trois langues, n'y écrire que ce qui
  est vrai, même plan et mêmes listes (test), une page qui déborde est refusée à la construction et par les tests.
- Nouvelle colonne → migration Alembic écrite à la main, testée en montée/descente + `alembic check` sur une base
  jetable, puis appliquée à la base locale (`alembic upgrade head`).
- Front : `tests/test_frontend.py` vérifie la syntaxe d'`app.js` ; **après toute modification de l'interface, lancer
  `python -m tools.apercu_ui`** (démo jetable, IA simulée, gratuit) puis **regarder les captures** (`apercu_ui/`,
  4 largeurs) : l'outil signale texte cassé, débordement horizontal et erreurs JS, mais pas un écran laid ou confus.
  Le micro, le vrai téléphone (2FA) et l'envoi d'e-mails restent à valider par le propriétaire.

## Pièges connus de cet environnement (Windows + OneDrive)
- Pour modifier du code contenant `\n` ou des antislashs, utiliser l'outil d'édition, **pas** un script Python dans
  un heredoc bash (les `\n` y deviennent de vrais retours à la ligne et cassent les chaînes).
- La console peut être en page de codes hébraïque (cp1255) : un `print` d'accent (« é ») y plante. Lancer les
  outils (`tools.apercu_ui`, `tools.presentation`) avec `PYTHONIOENCODING=utf-8` (vu le 18/10 en 12.15b).
- OneDrive peut verrouiller un fichier pendant un test (`OSError: [Errno 22]`) : relancer.
- Le port 6379 peut être tenu par Docker Desktop sans répondre : les tests ne dépendent d'aucun Redis réel.
- Avant d'arrêter un processus par son port, vérifier son nom (un `Stop-Process` a déjà tué Docker Desktop).
- Un serveur `uvicorn` lancé pour un test (sans `--reload`) doit être **arrêté à la fin** : resté ouvert, il garde
  l'ancien code Python mais sert l'interface à jour → écrans cassés (bug 11.1 : serveur du 13/10 encore actif le 14/10).
  L'interface l'annonce désormais (bandeau « redémarrez-le », `code_a_jour` dans `/api/config`).
- Après une nouvelle migration, **mettre à jour la base locale** (`alembic upgrade head`) : elle était restée avant
  la table des tâches (10.9) jusqu'au 14/10. L'interface le signale aussi (`base_a_jour` dans `/api/config`).
