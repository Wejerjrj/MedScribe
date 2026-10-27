# MedScribe sur l'App Store : ce qui est prêt à l'avance (étape 18.7f, préparé la nuit du 28 au 29/10/2026)

Pour le propriétaire et pour l'avocat. **Rien n'est envoyé à Apple** : l'application iPhone elle-même (18.7d) a besoin d'un compte Apple en
organisation et d'un Mac (18.7c ✋). Ici : tout ce qui peut être écrit avant, pour ne pas perdre de temps le jour venu. Les textes
(hébreu et anglais surtout) sont à **faire relire par des locuteurs natifs** ; la partie « confidentialité » est à **faire valider par
l'avocat** (aucune conformité n'est affirmée).

## 1. Un point à régler AVANT d'envoyer l'application (trouvé en préparant cette fiche)
**Règle 5.1.1(v) d'Apple** : une application qui permet de créer un compte doit permettre de **demander la suppression du compte depuis
l'application**. MedScribe n'a pas encore cette fonction (le médecin ne peut que modifier son profil ou se déconnecter). C'est aussi un droit
de la personne. **Nouvelle étape proposée : 18.7h « Fermeture du compte »** (🤖 Opus, à décider avec l'avocat) :
- Réglages → « Mon compte » → « Fermer mon compte » : mot de passe + code 2FA ; **export du cabinet proposé d'abord** (déjà codé, 19.7) ;
- effet immédiat : plus de connexion, sessions et espaces patients fermés ; **délai de grâce de 30 jours** (annulation possible), puis effacement
  de tout ce qui appartient au médecin ;
- ✋ **question à l'avocat** : le dossier médical doit-il être conservé après la fermeture (obligation de conservation, qui le garde : le médecin
  ou MedScribe) ? L'effacement automatique ne doit JAMAIS être codé avant cette réponse (risque de perte de données).

## 2. Fiche de l'application

| Champ | Contenu proposé |
|---|---|
| Nom | **MedScribe** (30 caractères au plus) |
| Sous-titre (30) | EN : *Consultation notes, done for you* · HE : *סיכומי ביקור, בלי להקליד* · FR : *Vos comptes-rendus rédigés* |
| Catégorie | Principale : **Médecine** (Medical) ; secondaire : Productivité |
| Âge | 17+ conseillé (informations médicales sensibles) ; l'application ne s'adresse qu'aux professionnels de santé |
| Prix | Gratuite à télécharger : **compte de médecin MedScribe obligatoire** (abonnement géré hors de l'application, sur le site : pas d'achat intégré) |
| Langues de la fiche | hébreu, anglais, français (puis arabe, russe, espagnol) |
| URL de support / de confidentialité | `https://<domaine>/aide`, `https://<domaine>/confidentialite` ✋ (pages à écrire avec l'avocat ; textes de départ : `docs/clients/`) |
| Mots-clés (100 caractères) | `consultation,compte-rendu,médecin,ordonnance,transcription,dossier patient,agenda,hébreu,docteur` |

### Description (anglais, de départ)
> MedScribe writes your consultation notes for you. Talk to your patient: MedScribe listens (with the patient's written consent), drafts the report
> and the prescription in your language, and shows the quote behind every item. You review, correct and validate — nothing is final without you.
>
> • Live recording up to an hour, even if the network drops — nothing is lost
> • Drugs checked against the Israeli Ministry of Health registry; allergy and duplicate warnings
> • Jarvis, an assistant that manages records, appointments, tasks and letters at your word
> • Calendar, online booking, secure PDF links for patients, notifications
> • Hebrew, Arabic, Russian, English, French, Spanish
> • Two-factor authentication, encrypted data, an audit log of every access
>
> For licensed healthcare professionals. A MedScribe account is required.

### Description (hébreu, de départ — à relire)
> MedScribe כותב את סיכומי הביקור במקומכם. אתם מדברים עם המטופל; MedScribe מקשיב (בהסכמה בכתב של המטופל), מנסח את הסיכום והמרשם בשפה שלכם ומראה את הציטוט שמאחורי כל פריט. אתם בודקים, מתקנים ומאשרים — שום דבר אינו סופי בלי אישורכם.
>
> • הקלטה חיה עד שעה, גם אם הרשת נופלת — שום דבר לא הולך לאיבוד
> • בדיקת תרופות מול מאגר משרד הבריאות; התראות על אלרגיה ועל כפילות
> • Jarvis, עוזר שמנהל תיקים, תורים, משימות ומכתבים לפי בקשתכם
> • יומן, קביעת תורים באינטרנט, קישורי PDF מאובטחים למטופלים, התראות
> • עברית, ערבית, רוסית, אנגלית, צרפתית, ספרדית
> • אימות דו-שלבי, מידע מוצפן, יומן גישות
>
> לאנשי מקצוע מורשים בתחום הבריאות. נדרש חשבון MedScribe.

### Ce qu'il ne faut PAS écrire (tests de la ROADMAP : « jamais conforme »)
« Conforme », « certifié », « validé par un avocat », « sécurisé à 100 % », « remplace l'ordonnance officielle » ; ne pas laisser entendre que
l'IA pose un diagnostic (c'est un **brouillon que le médecin valide**). Statut de dispositif médical : à confirmer avec le conseil en
réglementation (`docs/lancement_fr.md` §2.3) **avant** de choisir la catégorie « Médecine » et les mots de la fiche.

## 3. Confidentialité de l'App Store (« étiquettes ») : réponses de départ, à valider par l'avocat
| Donnée | Collectée ? | Liée à l'identité ? | Usage |
|---|---|---|---|
| Informations de santé et de forme (consultations, dossiers de patients) | oui | oui | fonction de l'application ; **jamais de publicité, jamais de suivi** |
| Coordonnées (e-mail, téléphone du médecin et des patients) | oui | oui | fonction de l'application |
| Contenu fourni par l'utilisateur (enregistrements audio, texte) | oui (l'audio est effacé après transcription) | oui | fonction de l'application |
| Identifiants (compte du médecin) | oui | oui | authentification |
| Données d'usage, localisation, achats, contacts du téléphone | **non** | — | — |
Suivi (« tracking ») : **non**. Partage avec des tiers : le texte est envoyé à un fournisseur d'IA (Anthropic, États-Unis) pour rédiger le brouillon ;
fournisseurs d'e-mails et de SMS pour les messages aux patients : ✋ à décrire exactement avec l'avocat (questions 5 à 7 de `docs/lancement_fr.md`).

## 4. Notes pour le testeur d'Apple (champ « Notes de révision »)
> MedScribe is a documentation tool for licensed physicians in Israel. To review it without real patient data, log in with the demo account below
> (fictitious data only, AI simulated): e-mail `demo@medscribe.dev` — password: shown on the login screen of the demo site `https://<démo>`.
> Microphone use: recording a consultation, only after the patient typed their name as written consent. Background audio is used so a recording
> continues while the screen is locked. Face ID unlocks the app. Push notifications: new online booking, new e-mail, report ready.
> Account deletion: Settings → My account → Close my account (18.7h).
✋ Il faut donc une **démo en ligne** (6.2, hébergeur) avant l'envoi ; et un compte de démonstration à jour avec la 2FA désactivée pour le testeur (`DEMO_MODE`).

## 5. Captures d'écran à prendre (iPhone 6,7″ et iPad 13″)
1. Accueil du jour · 2. Enregistrement en cours (barre active) · 3. Brouillon avec citations · 4. Ordonnance et alertes · 5. Jarvis · 6. Agenda · 7. Messagerie · 8. Même écran en hébreu.
Faites-les avec `python -m tools.apercu_ui` (captures 390 px) puis sur l'iPhone pour les tailles exactes ; **données fictives seulement**.

## 6. Ce qui est prêt côté site pour la coque (18.7d) et ce qui reste
Prêt : site installable (manifeste, icônes), écoute en direct en MP4/AAC et WebM, notifications Web Push (RFC 8291), page hors ligne. À faire sur le Mac :
projet Capacitor qui charge le site, module d'enregistrement qui continue écran verrouillé (`AVAudioSession` catégorie `playAndRecord`, mode `UIBackgroundModes: audio`),
Face ID (`LocalAuthentication`) à la réouverture, notifications APNs, textes d'autorisation (`NSMicrophoneUsageDescription` : « pour enregistrer la consultation, avec
l'accord du patient »), suppression du compte (18.7h). Le plan et les risques sont dans `docs/etude_ios_fr.md` (§4 et §6).
