"""IA : transcription locale Faster-Whisper, puis extraction, copilote Jarvis et audit pharmacologique avec Claude."""

import copy
import json
import logging
import re
import threading
import unicodedata
from functools import lru_cache

import anthropic
from pydantic import BaseModel

from app import audit
from app.config import get_settings
from app.routers.medicaments import est_medicament_valide
from app.schemas import CompteRendu, Extraction, Extrait, Ordonnance

# Définition des outils (Copilot Tools) formatés pour Claude (Anthropic)
CLAUDE_TOOLS = [
    {
        "name": "ajouter_medicament",
        "description": "Ajoute un nouveau médicament à l'ordonnance du patient.",
        "input_schema": {
            "type": "object",
            "properties": {
                "patient_id": {
                    "type": "integer",
                    "description": "L'ID exact du patient. Si tu ne le connais pas, utilise d'abord rechercher_patient_par_nom."
                },
                "nom": {
                    "type": "string",
                    "description": "Le nom du médicament (ex: Acamol, Doliprane)"
                },
                "posologie": {
                    "type": "string",
                    "description": "La posologie exacte"
                }
            },
            "required": ["patient_id", "nom", "posologie"]
        }
    },
    {
        "name": "supprimer_patient",
        "description": "Supprime définitivement un patient de la base de données.",
        "input_schema": {
            "type": "object",
            "properties": {
                "patient_id": {
                    "type": "integer",
                    "description": "L'ID exact du patient à supprimer."
                }
            },
            "required": ["patient_id"]
        }
    },
    {
        "name": "ajouter_symptome",
        "description": "Ajoute un nouveau symptôme au compte-rendu médical.",
        "input_schema": {
            "type": "object",
            "properties": {
                "patient_id": {
                    "type": "integer",
                    "description": "L'ID exact du patient."
                },
                "description": {
                    "type": "string",
                    "description": "La description du symptôme"
                }
            },
            "required": ["patient_id", "description"]
        }
    },
    {
        "name": "modifier_diagnostic",
        "description": "Modifie ou remplace le diagnostic du patient.",
        "input_schema": {
            "type": "object",
            "properties": {
                "patient_id": {
                    "type": "integer",
                    "description": "L'ID exact du patient."
                },
                "nouveau_diagnostic": {
                    "type": "string",
                    "description": "Le texte du nouveau diagnostic complet"
                }
            },
            "required": ["patient_id", "nouveau_diagnostic"]
        }
    },
    {
        "name": "rechercher_historique_patient",
        "description": "Fouille dans les anciennes consultations validées du patient pour répondre à une question sur son passé médical.",
        "input_schema": {
            "type": "object",
            "properties": {
                "question": {
                    "type": "string",
                    "description": "La question médicale à chercher dans le dossier (ex: 'toux persistante', 'dernière prise de sang', 'évolution du diabète')."
                }
            },
            "required": ["question"]
        }
    },
    {
        "name": "consulter_historique",
        "description": "Recherche dans les archives et l'historique des anciennes consultations du patient pour répondre à une question médicale.",
        "input_schema": {
            "type": "object",
            "properties": {
                "question": {
                    "type": "string",
                    "description": "La question exacte posée par le médecin (ex: 'Combien de bronchites ?', 'Quels étaient ses symptômes l'an dernier ?')"
                }
            },
            "required": ["question"]
        }
    },
    {
        "name": "rechercher_patient_par_nom",
        "description": "Recherche un patient dans la base de données globale du médecin à partir de son nom ou prénom.",
        "input_schema": {
            "type": "object",
            "properties": {
                "recherche": {
                    "type": "string",
                    "description": "Le nom ou prénom du patient à rechercher (ex: 'Adon', 'Shoko')."
                }
            },
            "required": ["recherche"]
        }
    },
    {
        "name": "rediger_document",
        "description": "Rédige un document médical complet (lettre d'adressage, certificat, arrêt de travail).",
        "input_schema": {
            "type": "object",
            "properties": {
                "titre_document": {
                    "type": "string",
                    "description": "Le titre du document (ex: 'Lettre pour Cardiologue', 'Certificat Médical')"
                },
                "contenu_redige": {
                    "type": "string",
                    "description": "Le texte complet, formel et professionnel du document, prêt à être imprimé."
                }
            },
            "required": ["titre_document", "contenu_redige"]
        }
    }
]

log = logging.getLogger("medscribe.llm")

PROMPT_VERSION = "v3.3"  # à incrémenter à chaque modification du prompt, puis relancer evals.run_eval
STUB_MODEL = "stub"
HEBREW_MEDICAL_HINT = "מטופל מדווח: אני משתעל, מקיא, כואב לי, יש לי חום, קקי, שלשול, תרופות, אקמול, איבופרופן."


def _not_specified() -> str:
    lang = get_settings().output_language.strip().casefold()
    return "Non spécifié" if lang in {"français", "francais", "french", "fr"} else "Not specified"


def build_system_prompt() -> str:
    s = get_settings()
    ns = _not_specified()
    base = f"""You are a medical documentation assistant. You produce a DRAFT clinical report that a physician will review.

OUTPUT RULES
- The transcription may be in French, English, Russian or Hebrew.
- Write every free-text field in {s.output_language.upper()}. Only the "citation" values stay in the original language.
- Use ONLY information explicitly present in the transcription. Never invent anything.
  If a text field has no information, write "{ns}". If a list has no information, leave it empty.
- "motif_consultation": one clear paragraph (2 to 6 sentences, under 1500 characters) giving the reason for the visit,
  its context and the nuances of the complaint expressed by the patient.
- "symptomes": only symptoms the patient actually reports having. A symptom the patient denies or that the doctor
  rules out ("pas de fièvre", "no nausea", "Des nausées ? Non") is NEVER listed in "symptomes", not even worded as
  "absence de fièvre". If such a negative finding matters, mention it in "motif_consultation" instead.
- "diagnostic_presume": only if the doctor states or suggests one in the transcription, otherwise "{ns}".
- "medicaments": ONLY drugs that the doctor explicitly prescribes or recommends in the transcription, with the dose
  and schedule that were said. Never suggest a drug, a dose or an exam yourself.
- "extraits": proof of grounding. Give one entry for the motif (champ "motif"), one for the diagnostic if any
  (champ "diagnostic"), one per drug (champ "medicament:<name>") and one per exam (champ "examen:<name>").
  Each "citation" is a short phrase COPIED WORD FOR WORD from the transcription, in its ORIGINAL language, never translated.

SPEECH-TO-TEXT NOISE (CRITICAL)
- The transcription comes from an automatic speech-to-text tool. It can contain phonetic misspellings and slang,
  especially in Hebrew (for example "מכי" sounds like "מקיא" = vomiting, "משתהל" sounds like "משתעל" = coughing,
  "קאקי" = stool). Sound the words out to work out the symptom that was really said before writing it up.
- NEVER add a symptom (sweating, skin discoloration, ...) that is not really present in the speech.
"""
    return base


class LLMExtraction(BaseModel):
    compte_rendu: CompteRendu
    ordonnance: Ordonnance
    extraits: list[Extrait]


# Schéma envoyé à l'API. Les limites de longueur (non supportées par les sorties structurées) deviennent de simples
# indications pour le modèle ; elles sont appliquées ensuite par _clamp() plutôt que de faire échouer la consultation.
EXTRACTION_SCHEMA = anthropic.transform_schema(LLMExtraction)


class LLMError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


# Si un filtre de sécurité de Claude refuse par erreur une demande médicale (faux positif), l'API la rejoue
# automatiquement sur le modèle de repli recommandé par Anthropic au lieu de bloquer le praticien.
FALLBACK_BETA = "server-side-fallback-2026-07-01"


@lru_cache
def _client() -> anthropic.Anthropic:
    key = get_settings().anthropic_api_key
    if not key:
        raise LLMError("Clé ANTHROPIC_API_KEY manquante dans l'environnement.", status=500)
    return anthropic.Anthropic(api_key=key)


def _ask_claude(**kwargs):
    """Un appel à Claude avec le modèle configuré. Le SDK réessaie déjà seul (2 fois) sur 429 et erreurs 5xx."""
    try:
        resp = _client().beta.messages.create(
            model=get_settings().anthropic_model, betas=[FALLBACK_BETA], fallbacks="default", **kwargs
        )
    except anthropic.RateLimitError as e:
        raise LLMError("Le service d'IA est surchargé, réessayez dans un instant.", status=503) from e
    except anthropic.APIStatusError as e:
        log.error("Erreur API Anthropic %s (request-id %s)", e.status_code, e.request_id)
        if e.status_code >= 500:
            raise LLMError("Le service d'IA est surchargé, réessayez dans un instant.", status=503) from e
        raise LLMError("Le modèle IA (Claude) a rejeté la requête.", status=502) from e
    except anthropic.APIConnectionError as e:
        raise LLMError("Le modèle IA (Claude) est injoignable.", status=502) from e
    if resp.stop_reason == "refusal":
        raise LLMError("L'IA a refusé de traiter cette demande.", status=422)
    return resp


def _text(resp) -> str:
    """Texte de la réponse. Les modèles récents renvoient d'abord des blocs de réflexion : lecture par type de bloc."""
    return "".join(b.text for b in resp.content if b.type == "text").strip()


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.casefold())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[\W_]+", " ", s).strip()


def check_grounding(ex: Extraction) -> list[str]:
    padded = f" {_norm(ex.transcription)} "
    warnings: list[str] = []
    if not ex.extraits:
        warnings.append("L'IA n'a fourni aucune citation : relisez attentivement tout le contenu.")
    for e in ex.extraits:
        c = _norm(e.citation)
        if not c or f" {c} " not in padded:
            warnings.append(f"Citation introuvable dans la transcription ({e.champ}).")
    # Un diagnostic doit être justifié par une phrase réellement prononcée, sinon l'IA l'a peut-être déduit seule.
    diagnostic = _norm(ex.compte_rendu.diagnostic_presume)
    if diagnostic not in {"", _norm("Non spécifié"), _norm("Not specified")} and not any(
        e.champ.strip().casefold() == "diagnostic" for e in ex.extraits
    ):
        warnings.append("Diagnostic présumé sans citation : vérifiez qu'il a bien été évoqué pendant la consultation.")
    for m in ex.ordonnance.medicaments:
        if not est_medicament_valide(m.nom):
            warnings.append(f"ALERTE IA : Le médicament « {m.nom} » n'existe pas dans la base de données officielle "
                            "(hallucination probable ou faute d'orthographe).")
            continue

        tokens = _norm(m.nom).split()
        if tokens and f" {tokens[0]} " not in padded:
            warnings.append(f"Avertissement : Le médicament « {m.nom} » n'a pas été entendu dans l'enregistrement vocal.")
    return warnings


def model_name(ex: Extraction) -> str:
    return getattr(ex, "_model_used", None) or "unknown"


def _snippet(text: str, limit: int = 140) -> str:
    t = text.strip()
    if len(t) <= limit:
        return t
    cut = t[:limit]
    return cut.rsplit(" ", 1)[0] if " " in cut else cut


def _stub(text: str) -> Extraction:
    snippet = _snippet(text)
    ns = _not_specified()
    ex = Extraction(
        transcription=text,
        compte_rendu=CompteRendu(
            motif_consultation=snippet, historique_medical=ns, symptomes=[], diagnostic_presume=ns
        ),
        ordonnance=Ordonnance(medicaments=[], examens_a_realiser=[], recommandations_generales=""),
        extraits=[Extrait(champ="motif", citation=snippet)],
    )
    ex._model_used = STUB_MODEL
    return ex


_whisper_model = None
_whisper_lock = threading.Lock()
_inference_lock = threading.Lock()


def _get_whisper():
    global _whisper_model
    with _whisper_lock:
        if _whisper_model is None:
            from faster_whisper import WhisperModel
            s = get_settings()
            log.info("Chargement du modèle Faster-Whisper '%s' (%s, %s)...", s.whisper_model, s.whisper_device,
                     s.whisper_compute_type)
            _whisper_model = WhisperModel(s.whisper_model, device=s.whisper_device, compute_type=s.whisper_compute_type)
    return _whisper_model


def _cut(value, limit: int):
    return value[:limit] if isinstance(value, str) else value


def _clamp(data: dict) -> None:
    cr = data.get("compte_rendu")
    if isinstance(cr, dict):
        for key, limit in (("motif_consultation", 2000), ("historique_medical", 4000), ("diagnostic_presume", 2000)):
            cr[key] = _cut(cr.get(key), limit)
        if isinstance(cr.get("symptomes"), list):
            cr["symptomes"] = cr["symptomes"][:50]
    od = data.get("ordonnance")
    if isinstance(od, dict):
        od["recommandations_generales"] = _cut(od.get("recommandations_generales"), 4000)
        if isinstance(od.get("examens_a_realiser"), list):
            od["examens_a_realiser"] = od["examens_a_realiser"][:30]
        if isinstance(od.get("medicaments"), list):
            od["medicaments"] = od["medicaments"][:30]
            for m in od["medicaments"]:
                if isinstance(m, dict):
                    m["nom"] = _cut(m.get("nom"), 200)
                    m["posologie"] = _cut(m.get("posologie"), 500)


def _parse(raw: str, transcription: str) -> Extraction:
    try:
        data = json.loads(raw)
        _clamp(data)
        llm_ex = LLMExtraction.model_validate(data)
    except (ValueError, TypeError, AttributeError) as e:
        log.warning("Sortie IA invalide : %s", type(e).__name__)
        raise LLMError("L'IA n'a pas pu structurer cette consultation correctement.") from e
    return Extraction(
        transcription=transcription,
        compte_rendu=llm_ex.compte_rendu,
        ordonnance=llm_ex.ordonnance,
        extraits=llm_ex.extraits,
    )


def _generate_json_claude(transcription: str) -> tuple[str, str, dict]:
    """Renvoie (JSON brut, modèle qui a réellement répondu : peut être le modèle de repli, tokens consommés)."""
    log.info("Appel à Claude (extraction)...")
    resp = _ask_claude(
        max_tokens=16000,  # la réflexion du modèle compte dans ce plafond
        output_config={
            "effort": "high",  # compte-rendu médical : la précision prime sur le coût
            # Sortie structurée : l'API garantit un JSON conforme au schéma (plus besoin de le demander ni de le nettoyer).
            "format": {"type": "json_schema", "schema": EXTRACTION_SCHEMA},
        },
        system=build_system_prompt(),
        messages=[{"role": "user", "content": f"Transcription:\n{transcription}"}],
    )
    if resp.stop_reason == "max_tokens":
        raise LLMError("Consultation trop longue pour être résumée en une fois : découpez-la ou raccourcissez-la.",
                       status=422)
    usage = {"input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens}  # réflexion incluse
    return _text(resp), resp.model, usage


def extract_from_text(transcription: str) -> Extraction:
    settings = get_settings()
    if settings.llm_backend == "stub":
        return _stub(transcription)

    raw, model, usage = _generate_json_claude(transcription)
    ex = _parse(raw, transcription)
    ex._model_used = model
    ex._usage = usage
    return ex


def extract_from_audio(path: str) -> Extraction:
    settings = get_settings()
    if settings.llm_backend == "stub":
        return _stub("[Mode démo] Le patient se plaint de maux de tête depuis deux jours.")

    log.info("Début de la transcription locale avec Faster-Whisper...")
    try:
        model = _get_whisper()
    except Exception as e:
        log.exception("Chargement de Whisper impossible.")
        raise LLMError(
            "Le modèle de transcription (Whisper) n'a pas pu être chargé.",
            status=503,
        ) from e

    language = settings.whisper_language.strip() or None
    prompt = settings.whisper_initial_prompt.strip() or (HEBREW_MEDICAL_HINT if language == "he" else None)
    try:
        with _inference_lock:
            segments, info = model.transcribe(
                path,
                beam_size=5,
                language=language,
                initial_prompt=prompt,
                condition_on_previous_text=False,
                vad_filter=True,
            )
            text = " ".join(seg.text.strip() for seg in segments).strip()
        log.info("Langue de l'audio : %s", info.language)
    except Exception as e:
        log.exception("La transcription locale a échoué.")
        raise LLMError("Impossible d'extraire la voix de ce fichier audio (format illisible ?).", status=422) from e

    log.info("Transcription terminée : %d caractères extraits.", len(text))
    if len(text) < 10:
        raise LLMError("Aucune parole exploitable détectée dans l'audio.", status=422)
    return extract_from_text(text)


def executer_commande_copilot(message_medecin: str, db=None, doctor_id: int | None = None, patient_id: int | None = None,
                              historique: list | None = None, antecedents: str = "", image_b64: str | None = None):
    """Agent Jarvis connecté à Claude et à la base de données.

    `antecedents` est relu en base par l'appelant (jamais fourni par le navigateur).
    """
    if patient_id:
        context_patient = (f"Tu es sur le dossier du patient ID {patient_id}. "
                           f"Antécédents et allergies de ce patient : {antecedents or 'non renseignés'}.")
    else:
        context_patient = "Tu es sur la page d'accueil globale. Aucun patient n'est sélectionné à l'écran."

    prompt_systeme = (
        "Tu es Jarvis, l'assistant médical IA personnel du médecin. "
        f"{context_patient} "
        "RÈGLES ABSOLUES : "
        "1. Si le médecin te parle d'un patient (ex: 'Mets du doliprane à Adon', 'Supprime Adon'), "
        "UTILISE IMMEDIATEMENT l'outil 'rechercher_patient_par_nom'. "
        "2. Si ta recherche trouve PLUSIEURS patients avec le même nom, pose la question au médecin pour qu'il précise. "
        "3. Si tu as trouvé le bon patient unique, valide l'action demandée. "
        "4. Si tu dois prescrire, vérifie TOUJOURS les antécédents médicaux avant. Bloque l'action en cas d'allergie."
    )
    
    messages = []
    if historique:
        for msg in historique:
            messages.append({"role": msg.role, "content": msg.content})
            
    # Gestion de l'image (Biologiste IA)
    contenu_utilisateur = []
    if image_b64:
        contenu_utilisateur.append({
            "type": "image",
            "source": {"type": "base64", "media_type": "image/jpeg", "data": image_b64}
        })
        contenu_utilisateur.append({"type": "text", "text": "Analyse attentivement ce bilan sanguin ou document médical. "})
        
    contenu_utilisateur.append({"type": "text", "text": message_medecin})
    messages.append({"role": "user", "content": contenu_utilisateur})

    # Le code ci-dessous ne traite qu'UN outil par tour : on interdit les appels parallèles (sinon l'API exige
    # un résultat pour chacun). La vraie boucle multi-outils est prévue à l'étape 3.5 de ROADMAP.md.
    appel_jarvis = {
        "max_tokens": 16000,
        "output_config": {"effort": "medium"},
        "system": prompt_systeme,
        "tools": CLAUDE_TOOLS,
        "tool_choice": {"type": "auto", "disable_parallel_tool_use": True},
    }
    try:
        reponse_ia = _ask_claude(messages=messages, **appel_jarvis)
    except LLMError as e:
        return {"status": "error", "reply": f"⚠️ {e}", "action": None}
    
    # --- INTERCEPTION DES ACTIONS DE JARVIS (Tool Use) ---
    if reponse_ia.stop_reason == "tool_use":
        # Anthropic renvoie une liste de blocs, on cherche celui qui correspond à l'outil
        tool_block = next(block for block in reponse_ia.content if block.type == "tool_use")
        action_name = tool_block.name
        arguments = tool_block.input # Déjà formaté en dictionnaire par le SDK !
        
        # 🌟 LE RADAR DE PATIENTS (Nécessite une double réflexion)
        if action_name == "rechercher_patient_par_nom":
            recherche = arguments.get("recherche", "")
            
            if db and doctor_id:
                from sqlalchemy import or_

                from app.models import Patient
                from app.routers.patients import _like

                motif = _like(recherche)  # « % » et « _ » tapés par le médecin restent littéraux
                patients = db.query(Patient).filter(
                    Patient.doctor_id == doctor_id,
                    or_(Patient.nom.ilike(motif, escape="\\"), Patient.prenom.ilike(motif, escape="\\"))
                ).all()
                audit.log(db, doctor_id, "jarvis_recherche", "patient")  # consultation de la liste des patients
                db.commit()
                
                if not patients:
                    resultat = f"Aucun patient trouvé avec le nom '{recherche}'."
                elif len(patients) == 1:
                    p = patients[0]
                    # Les antécédents du patient trouvé (relus en base) : indispensables pour la règle des allergies.
                    resultat = (f"Patient trouvé et confirmé : {p.prenom} {p.nom} (ID: {p.id}). "
                                f"Antécédents et allergies : {p.antecedents or 'non renseignés'}.")
                else:
                    noms = [f"{p.prenom} {p.nom}" for p in patients]
                    resultat = f"J'ai trouvé {len(patients)} patients correspondants : {', '.join(noms)}. Demande au médecin lequel il veut."
            else:
                resultat = "Erreur de base de données."
                
            # Boucle de réflexion ReAct spécifique à Anthropic
            messages.append({"role": "assistant", "content": reponse_ia.content})
            messages.append({
                "role": "user",
                "content": [{
                    "type": "tool_result",
                    "tool_use_id": tool_block.id,
                    "content": resultat
                }]
            })
            
            # Les outils doivent rester déclarés : l'historique contient maintenant un tool_use.
            try:
                resp2 = _ask_claude(messages=messages, **appel_jarvis)
            except LLMError as e:
                return {"status": "error", "reply": f"⚠️ {e}", "action": None}
            reply = _text(resp2) or "Patient identifié. Pouvez-vous reformuler l'action à effectuer ?"
            return {"status": "chat", "reply": reply, "action": None}

        # 1. ÉCRITURE DIRECTE EN BASE DE DONNÉES
        elif action_name in ["ajouter_medicament", "ajouter_symptome", "modifier_diagnostic", "supprimer_patient"]:
            from app.models import Consultation, Patient

            # Le numéro de patient vient de Claude, donc de la phrase du médecin : on vérifie TOUJOURS qu'il appartient
            # au médecin connecté. Même réponse qu'un numéro inexistant, pour ne rien révéler des autres cabinets.
            pid = arguments.get("patient_id")
            patient = None
            if db is not None and doctor_id is not None and pid is not None:
                patient = db.query(Patient).filter(Patient.id == pid, Patient.doctor_id == doctor_id).first()
            if patient is None:
                return {"status": "error", "reply": "⚠️ Patient introuvable dans vos dossiers.", "action": None}

            # --- SUPPRESSION DE PATIENT : Jarvis propose, le médecin confirme, l'API exécute ---
            # Effacement définitif d'un dossier médical : jamais sur une simple phrase (malentendu, hallucination).
            # Le front affiche une confirmation explicite ; seul le clic du médecin appelle DELETE /api/patients/{id}
            # (route qui vérifie l'appartenance et journalise l'effacement).
            if action_name == "supprimer_patient":
                nom_complet = f"{patient.prenom} {patient.nom}"
                audit.log(db, doctor_id, "jarvis_propose_suppression", "patient", patient.id)
                db.commit()
                return {"status": "confirmation", "action": action_name,
                        "reply": f"Voulez-vous vraiment supprimer définitivement le dossier de {nom_complet}, "
                                 "avec toutes ses consultations ? Cette action est irréversible.",
                        "payload": {"patient_id": patient.id, "patient": nom_complet}}

            if action_name == "ajouter_medicament":
                nom_med = arguments.get("nom", "")
                if not est_medicament_valide(nom_med):
                    return {"status": "error", "reply": f"⚠️ Le médicament « {nom_med} » n'existe pas.", "action": None}

            c = (db.query(Consultation)
                 .filter(Consultation.patient_id == patient.id, Consultation.status == "draft")
                 .order_by(Consultation.id.desc()).first())
            if c is None:
                return {"status": "error", "reply": "⚠️ Ce patient n'a aucune consultation 'brouillon' en cours.",
                        "action": None}

            # Copies profondes : modifier la liste d'origine rendrait l'ancienne et la nouvelle valeur identiques aux yeux
            # de SQLAlchemy, qui n'écrirait alors rien en base (Jarvis annonçait l'ajout sans l'enregistrer).
            if action_name == "ajouter_medicament":
                od = copy.deepcopy(c.ordonnance or {})
                od.setdefault("medicaments", []).append(
                    {"nom": arguments.get("nom", ""), "posologie": arguments.get("posologie", "")})
                c.ordonnance = od
                reponse_texte = f"💊 J'ai ajouté {arguments.get('nom')} à son ordonnance."
            elif action_name == "ajouter_symptome":
                cr = copy.deepcopy(c.compte_rendu or {})
                cr.setdefault("symptomes", []).append(arguments.get("description", ""))
                c.compte_rendu = cr
                reponse_texte = "🩺 Symptôme ajouté au dossier."
            else:  # modifier_diagnostic
                cr = copy.deepcopy(c.compte_rendu or {})
                cr["diagnostic_presume"] = arguments.get("nouveau_diagnostic", "")
                c.compte_rendu = cr
                reponse_texte = "📋 Le diagnostic a été mis à jour."
            # Traçabilité : ce qui a été écrit par Jarvis (et non saisi par le médecin) se retrouve dans le journal.
            audit.log(db, doctor_id, f"jarvis_{action_name}", "consultation", c.id)
            db.commit()

            return {"status": "action", "reply": reponse_texte, "action": action_name, "payload": arguments}
            
        elif action_name == "rediger_document":
            return {"status": "document", "reply": f"J'ai rédigé le document : {arguments.get('titre_document')}", "action": action_name, "payload": arguments}

        elif action_name in ["rechercher_historique_patient", "consulter_historique"]:
            return {"status": "chat", "reply": "L'historique n'a pas pu être chargé depuis la base. (Erreur de contexte)", "action": None}
            
        return {"status": "action", "reply": "Action en cours.", "action": action_name, "payload": arguments}
        
    return {"status": "chat", "reply": _text(reponse_ia) or "Je n'ai pas compris la commande.", "action": None}


def audit_pharmacologique(ordonnance_json: dict, antecedents: str) -> str | None:
    """Analyse en arrière-plan les interactions entre la prescription et le profil du patient avec Claude."""
    medicaments = ordonnance_json.get("medicaments", [])
    if not medicaments or not antecedents or antecedents.strip().lower() in ["aucun", "ras", "non spécifié"]:
        return None
    if get_settings().llm_backend == "stub":
        return None

    prompt = (
        "Tu es un pharmacologue expert. Compare ces médicaments prescrits : "
        f"{json.dumps(medicaments)} "
        f"avec les antécédents et allergies de ce patient : [{antecedents}]. "
        "Détecte UNIQUEMENT les interactions mortelles, allergies, ou contre-indications majeures. "
        "S'il y a un danger grave, explique-le en une phrase courte. "
        "S'il n'y a aucun danger majeur, réponds STRICTEMENT 'RAS'."
    )
    
    try:
        resp = _ask_claude(
            max_tokens=16000,  # la réflexion compte dans ce plafond : 256 couperait la réponse
            output_config={"effort": "high"},  # sécurité du patient
            messages=[{"role": "user", "content": prompt}],
        )
        resultat = _text(resp)
        # Comparaison exacte : un « RAS » contenu dans un mot (« bras », « trastuzumab »...) ne doit pas masquer une alerte.
        if resultat and resultat.strip(" .!").upper() != "RAS":
            return f"🚨 ALERTE PHARMACOLOGIQUE : {resultat}"
    except LLMError as e:
        log.error("Audit pharmacologique impossible : %s", e)

    return None