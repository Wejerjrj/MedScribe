# Étude : MedScribe sur iPhone et iPad (étape 18.7)

Rédigée la nuit du 27 au 28/10/2026, sans rien acheter ni installer. Les prix et règles d'Apple sont à revérifier le
jour où tu lances l'étape (ils changent).

## 1. Ce que le médecin doit pouvoir faire sur iPhone

1. **Enregistrer toute la consultation** (jusqu'à 1 h), même si l'écran se verrouille ou s'il ouvre une autre
   application (calculatrice, WhatsApp) : c'est LE point qui décide de tout le reste.
2. Voir les notes en direct, relire et valider le brouillon, parler à Jarvis (texte et dictée).
3. Recevoir une **notification** : rendez-vous pris en ligne, e-mail d'un patient, brouillon prêt.
4. Se connecter vite et sûrement (Face ID au lieu de retaper le mot de passe + le code à 6 chiffres).

## 2. Ce que le site fait déjà sur iPhone

Le site s'affiche déjà bien en largeur téléphone (l'aperçu le vérifie à 390 px à chaque étape). Mais sur Safari :

- **L'écoute en direct ne marche pas** : Safari n'enregistre pas en `audio/webm` par paquets comme Chrome ; le site
  passe alors à l'ancien mode « un seul fichier à la fin » (pas de notes en direct, et tout est perdu si la page se ferme).
- **Le son s'arrête quand l'écran se verrouille** ou quand le médecin change d'application : Safari coupe le micro
  d'une page qui n'est plus au premier plan. Une consultation d'une heure avec l'écran allumé tout du long n'est pas
  réaliste.

## 3. Les trois façons de faire

| | A. Site installable (PWA) | B. Application « coque » (Capacitor) | C. Application native (SwiftUI) |
|---|---|---|---|
| Principe | « Ajouter à l'écran d'accueil » depuis Safari | Le site actuel, dans une vraie application, plus quelques morceaux natifs | Tout réécrit pour iPhone |
| Enregistrement écran verrouillé | ❌ impossible (Safari coupe le micro) | ✅ par un module natif (mode « audio en arrière-plan » d'iOS) | ✅ |
| Notifications | ✅ depuis iOS 16.4, si installée | ✅ | ✅ |
| Face ID | ❌ (mot de passe + code) | ✅ (module natif) | ✅ |
| App Store | non (pas besoin) | oui | oui |
| Écrans à refaire | aucun | aucun (les mêmes fichiers que le site) | **tous** (≈ 4 500 lignes d'interface + 6 langues) |
| Mises à jour | immédiates | les écrans : immédiates ; la partie native : par l'App Store | toutes par l'App Store |
| Travail | quelques jours | ≈ 2 à 4 semaines | plusieurs mois |
| Risque de refus d'Apple | — | moyen (règle 4.2 : une simple page web emballée est refusée ; ici, enregistrement en arrière-plan, Face ID et notifications sont de vraies fonctions natives) | faible |

## 4. Ma recommandation : B, en deux temps

1. **Tout de suite, gratuit** : rendre le site installable (manifeste, icône, notifications) — utile aussi sur Android
   et sur ordinateur, et aucune dépense. Il reste la limite de l'écran allumé, qu'on dit honnêtement au médecin.
2. **Avant la vente sur iPhone** : l'application Capacitor. Elle reprend le site tel quel ; seuls trois petits modules
   sont natifs :
   - **enregistrement** qui continue écran verrouillé et envoie les mêmes paquets de 30 s au serveur (le serveur
     accepte déjà les paquets ; il faudra lui apprendre le format d'iPhone, AAC, à côté du WebM, et le tester avec le
     vrai Whisper) ;
   - **Face ID** pour rouvrir la session (le jeton reste dans le trousseau sécurisé d'iOS, jamais en clair) ;
   - **notifications** par le service d'Apple (APNs) : aucune donnée médicale dans le texte de la notification
     (« Nouveau message », jamais le nom du patient).

Pourquoi pas C : réécrire toute l'interface coûterait des mois et doublerait chaque future fonctionnalité (deux
interfaces à maintenir), pour un gain que le médecin ne verrait presque pas par rapport à B.

## 5. Ce qu'il faut acheter ou avoir (✋ toi)

| Quoi | Prix | Remarque |
|---|---|---|
| Compte **Apple Developer Program** | 99 $ par an | En **organisation** (au nom de la société, pas le tien) : il faut un numéro **D-U-N-S** (gratuit, quelques jours à obtenir). |
| Un **Mac** pour compiler | 0 $ si on loue | Mac d'occasion, ou Mac dans le cloud (GitHub Actions macOS, Codemagic, MacinCloud : quelques dizaines de $ par mois). |
| Un **iPhone** de test | celui que tu as | Les essais du micro écran verrouillé se font sur un vrai téléphone (TestFlight). |
| **Avocat** (déjà dans `docs/lancement_fr.md`) | — | Fiche « confidentialité » de l'App Store : quelles données, pourquoi ; consentement à l'enregistrement. |

## 6. Ce qu'Apple vérifiera (points à préparer)

- **Règle 4.2** (fonctions minimales) : montrer les fonctions natives (enregistrement en arrière-plan, Face ID,
  notifications).
- **Règle 5.1.1** (données personnelles) : politique de confidentialité, suppression du compte possible depuis
  l'application, justification du micro (« pour enregistrer la consultation, avec l'accord du patient »).
- **Données de santé** : rien n'est stocké sur le téléphone en clair ; l'application ne lit pas l'app Santé d'Apple.
- **Compte de démonstration** pour le testeur d'Apple : la démo existe déjà (données fictives, IA simulée).

## 7. Plan proposé (quand tu lanceras 18.7)

1. 🤖 Sonnet : site installable (manifeste, icônes, page hors ligne, notifications web) + tests.
2. 🤖 Opus : le serveur accepte les paquets AAC d'iPhone (tests avec le vrai Whisper, gratuits).
3. ✋ Toi : compte Apple (organisation) + D-U-N-S, accès à un Mac.
4. 🤖 Opus : coque Capacitor, module d'enregistrement en arrière-plan, Face ID, notifications (APNs).
5. ✋ Toi : essai sur ton iPhone par TestFlight (écran verrouillé pendant 1 h, appel téléphonique pendant
   l'enregistrement, batterie).
6. 🤖 Opus : fiche App Store en hébreu et en anglais (avec l'avocat), envoi à Apple.
