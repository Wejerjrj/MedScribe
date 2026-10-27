"""IA de MedScribe (étape 18.5c : l'ancien app/llm.py, un module par sujet).

- `client` : Appels à Claude : client Anthropic, modèle de repli, erreurs (LLMError), texte d'une réponse, cache.
- `contexte` : Ce que l'IA reçoit du dossier et du médecin : dossier médical, identité, préférences, médicaments
  entendus, normalisation du texte.
- `transcription` : Transcription locale par Whisper : modèles (général, hébreu, langue), vocabulaire, phrases
  inventées retirées, langue de chaque passage.
- `compte_rendu` : Compte-rendu et ordonnance rédigés par Claude depuis la transcription, puis contrôlés (citations
  mot pour mot, chiffres, médicaments) ; IA simulée de la démo.
- `lecture_documents` : Lecture par Claude des documents reçus (bilans, radios, courriers) : consignes, schéma,
  réponse contrôlée.
- `jarvis_outils` : Outils de Jarvis : leur description pour Claude (ordre fixe, cache), arguments revérifiés,
  résultat d'un outil.
- `jarvis_dossiers` : Ce que font les outils de Jarvis sur les dossiers : patients, dossier, consultations,
  ordonnance, compléments, résumé, patientèle, message de résultats.
- `jarvis_agenda` : Ce que font les outils de Jarvis sur l'agenda : tâches, rendez-vous, messagerie (lecture seule).
- `jarvis` : Jarvis : règles (fixes, en cache), aiguillage des outils et boucle de conversation avec Claude.
- `jarvis_patient` : Jarvis du patient (17.9c) : explique son dossier, sans outil ni avis médical.
- `pharmaco` : Audit pharmacologique : la prescription comparée au dossier du patient.

`from app import llm` puis `llm.dossier_medical(...)` marche comme avant. Les fonctions qu'un test remplace
(Whisper, rédaction du compte-rendu, client Claude...) se lisent dans LEUR module, partout
(`llm.transcription.transcrire_audio`) : remplacées à cet endroit, elles le sont pour tout le code.
"""

from app.llm import (  # noqa: F401 (llm.transcription, llm.compte_rendu...)
    client,
    compte_rendu,
    contexte,
    jarvis,
    jarvis_agenda,
    jarvis_dossiers,
    jarvis_outils,
    jarvis_patient,
    lecture_documents,
    pharmaco,
    transcription,
)
from app.llm.client import (  # noqa: F401
    CACHE,
    FALLBACK_BETA,
    LLMError,
    _text,
)
from app.llm.compte_rendu import (  # noqa: F401
    EXTRACTION_MAX_TOKENS,
    EXTRACTION_SCHEMA,
    PROMPT_VERSION,
    STUB_MODEL,
    TEXTE_DEMO_CONSULTATION,
    LLMExtraction,
    _champs,
    _citation_trouvee,
    _clamp,
    _cut,
    _generate_json_claude,
    _nom,
    _nombres,
    _parse,
    _snippet,
    _stub,
    build_system_prompt,
    check_grounding,
    chiffres_non_dits,
    medicament_entendu,
    model_name,
)
from app.llm.contexte import (  # noqa: F401
    CONSIGNE_MEDICAMENTS_ISRAEL,
    LETTRES_DE_LIAISON,
    PREFERENCES_MAX,
    _non_specifies,
    _norm,
    _not_specified,
    bloc_dossier,
    bloc_marques_entendues,
    bloc_medecin,
    bloc_preferences,
    de,
    dossier_medical,
    identite_patient,
)
from app.llm.jarvis import (  # noqa: F401
    ACTION_APRES_COURRIEL,
    JARVIS_MAX_TOURS,
    JARVIS_REGLES,
    OUTILS_LECTURE,
    _executer_commande_copilot,
    _executer_outil,
    _reponse_jarvis,
    _type_image,
    bloc_langue,
    executer_commande_copilot,
    rappel_langue,
)
from app.llm.jarvis_agenda import (  # noqa: F401
    _annuler_rdv,
    _appliquer_rdv,
    _cocher_tache,
    _creer_rdv,
    _creer_tache,
    _date_longue,
    _instant,
    _jour_long,
    _lire_messagerie,
    _lister_rdv,
    _lister_taches,
    _modifier_rdv,
    _rdv_affiche,
    _rdv_texte,
    _trouver_rdv,
)
from app.llm.jarvis_dossiers import (  # noqa: F401
    _SOURCES,
    EXAMENS_MAX,
    LIBELLES_AFFICHES,
    LIBELLES_DOSSIER,
    OUTILS_ORDONNANCE,
    RECOMMANDATIONS_MAX,
    TEXTES_MEDICAUX,
    _ajouter_complement,
    _alerte_doublon,
    _creer_patient,
    _lire_consultation,
    _modifier_dossier,
    _modifier_ordonnance,
    _ouvrir_page,
    _preparer_message_resultats,
    _rechercher_patientele,
    _refus_medicament,
    _resume_consultation,
    _resume_patient,
    _trouver,
)
from app.llm.jarvis_outils import (  # noqa: F401
    _PATIENT_ID,
    _SCHEMAS,
    _TEXTE_DIT,
    _TYPES,
    JARVIS_TOOLS,
    OUTILS_STRICTS,
    _arguments_invalides,
    _extrait,
    _outil,
    _ResultatOutil,
)
from app.llm.lecture_documents import (  # noqa: F401
    DOCUMENT_PROMPT_VERSION,
    DOCUMENT_SCHEMA,
    LIMITES_DOCUMENT,
    LIMITES_RESULTAT,
    TEXTE_DOCUMENT,
    LectureDocument,
    LLMDocument,
    LLMResultat,
    _analyse_document,
    analyser_document,
    consignes_document,
)
from app.llm.transcription import (  # noqa: F401
    _MOTS_DE_CONSULTATION,
    JETONS_CONSIGNE_MAX,
    MARGE_FIN_S,
    MEDICAMENTS_WHISPER,
    PHRASES_INVENTEES,
    SEUIL_LANGUE_FICHIER,
    VOCABULAIRE_WHISPER,
    WHISPER_TEMPERATURES,
    Transcription,
    _inference_lock,
    _invente,
    _whisper,
    _whisper_lock,
    modele_whisper,
    precharger_whisper,
)
