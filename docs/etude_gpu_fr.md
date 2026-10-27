# Étude 15.1 — carte graphique ou service de transcription en ligne ? (nuit du 28 au 29/10/2026)

Pour le propriétaire. **Rien n'est acheté ni loué.** Les prix de AWS Tel-Aviv viennent de `couts_fr.md` (relevés le 24/10) ; ceux des
services en ligne viennent de blogs comparatifs lus le 28/10 : **à revérifier sur le site de chaque fournisseur avant de décider**
(les blogs ne sont pas d'accord entre eux). Les vitesses sont **à mesurer** en 15.2 (essai d'un jour) et 15.9 (charge).

## 1. Les deux voies

| | **A. Whisper chez nous sur une carte graphique à Tel-Aviv** | **B. Service de transcription en ligne** |
|---|---|---|
| Où va le son du patient | reste en Israël, sur NOTRE serveur | part chez un tiers (souvent hors d'Israël) : **avis de l'avocat obligatoire** |
| Qualité de l'hébreu médical | modèle **ivrit.ai** (entraîné sur de l'hébreu) : le meilleur mesuré à ce jour ; nous le mesurons avec nos propres scénarios (`--comparer`) | à mesurer : Amazon Transcribe annonce l'hébreu (he-IL, lot et direct) ; Deepgram, AssemblyAI : **hébreu non confirmé** |
| Prix | `g5.xlarge` (carte A10G) à Tel-Aviv : **1,18 $/h**, soit ≈ 310 $/mois allumée aux heures d'ouverture (12 h × 22 j) ou ≈ 860 $/mois en continu | blogs : ≈ 0,26 à 0,37 $ par heure d'audio en anglais (Deepgram, Whisper d'OpenAI, AssemblyAI) ; Whisper chez Groq 0,04 à 0,11 $/h ; **Amazon Transcribe : prix de l'hébreu non relevé** |
| Pour un médecin qui enregistre 6 h par jour, 22 jours (132 h d'audio par mois) | la carte est partagée : ≈ **30 $ par médecin** à 10 médecins en même temps, moins au-delà | 132 h × 0,26 à 0,37 $ ≈ **35 à 50 $ par médecin** (anglais ; l'hébreu peut coûter plus) |
| Écoute en direct (un passage toutes les 30 s) | oui, la carte est allumée : latence faible | selon le service (mode « streaming » plus cher : ≈ 0,0058 $/min = 0,35 $/h chez Deepgram) |
| Risques | machine à gérer, panne de carte, file d'attente si trop de médecins | dépendance à un tiers, qualité de l'hébreu inconnue, contrat et transfert à valider |

## 2. Ce que montrent les mesures publiques (à prendre avec prudence)
- Les modèles **ivrit.ai** baissent l'erreur de jusqu'à 29 % par rapport à Whisper d'origine (article Interspeech 2025) ; sur un test de
  quelques appels téléphoniques d'entreprises israéliennes, un blog mesure **25 % d'erreurs pour ivrit.ai contre 53 à 61 % pour GPT-4o
  transcribe et 65 à 70 % pour Gemini** (petit échantillon, un seul auteur). Les mêmes modèles font ≈ 5 % sur un podcast propre : **le
  canal compte plus que le modèle** (le téléphone est bien pire qu'un micro de cabinet).
- Je n'ai pas trouvé de comparaison directe de Google Cloud Speech-to-Text ou d'Amazon Transcribe avec ivrit.ai sur les mêmes
  données : il faudrait la faire (nos 10 scénarios de consultation, 15.2).

## 3. Conseil
1. **Voie A** (carte à Tel-Aviv, modèle ivrit.ai) : c'est le choix qui garde les données en Israël ET donne la meilleure qualité connue ;
   coût raisonnable dès 5 à 10 médecins. Avant cela, **un médecin à la fois : processeur seul** suffit (`lancement_fr.md`).
2. N'essayer la voie B (Amazon Transcribe, he-IL) que **pour comparer** pendant l'essai d'un jour (15.2), si l'avocat accepte AWS comme
   sous-traitant : même compte que le reste, donc pas de nouveau contrat ; vérifier alors qu'il est disponible à Tel-Aviv.
3. Décision finale (✋ toi) après 15.2 et 15.9 : qualité mesurée sur nos scénarios, vitesse, nombre de médecins par carte.

## 4. À mesurer avant de choisir (déjà prévu en phase 15)
Vitesse de Whisper turbo et ivrit.ai sur A10G (fois le temps réel), consultations d'une heure en même temps par carte, mémoire de la
carte, délai du premier passage en direct, coût réel par médecin, qualité (`python -m evals.ecoute_eval --comparer`).

Sources lues le 28/10/2026 : AWS, *Amazon Transcribe — supported languages* (hébreu he-IL) ; comparatifs de prix 2026 (dev.to, apicostcalc.com,
activepieces.com : Deepgram, Whisper, AssemblyAI) ; article *Marmor et al., Interspeech 2025* (ivrit.ai) ; blog Times of Israel *What AI
really hears when Israelis call* ; tableau de classement hébreu d'ivrit.ai (Hugging Face).
