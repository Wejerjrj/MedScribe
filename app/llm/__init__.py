"""MedScribe's AI (step 18.5c: the former app/llm.py, one module per topic).

- `client`: Calls to Claude: Anthropic client, fallback model, errors (LLMError), text of an answer, cache.
- `contexte`: What the AI receives from the record and the doctor: medical record, identity, preferences, drugs heard, text
  normalisation.
- `transcription`: Local transcription with Whisper: models (general, Hebrew, language), vocabulary, invented sentences
  removed, language of each passage.
- `compte_rendu`: Report and prescription written by Claude from the transcript, then checked (word-for-word quotes, numbers,
  drugs); the demo's simulated AI.
- `lecture_documents`: Reading of received documents by Claude (lab results, X-rays, letters): instructions, schema, checked
  answer.
- `jarvis_outils`: Jarvis's tools: their description for Claude (fixed order, cache), arguments checked again, result of a
  tool.
- `jarvis_dossiers`: What Jarvis's tools do on records: patients, record, consultations, prescription, addenda, summary, all
  patients, results message.
- `jarvis_agenda`: What Jarvis's tools do on the calendar: tasks, appointments, mailbox (read-only).
- `jarvis`: Jarvis: rules (fixed, cached), tool dispatch and the conversation loop with Claude.
- `jarvis_patient`: The patient's Jarvis (17.9c): explains their record, without tools or medical advice.
- `pharmaco`: Pharmacological check: the prescription compared with the patient's record.

`from app import llm` then `llm.dossier_medical(...)` works as before. The functions a test replaces (Whisper, writing the
report, the Claude client...) are read in THEIR module, everywhere (`llm.transcription.transcrire_audio`): replaced there,
they are replaced for all the code.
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
