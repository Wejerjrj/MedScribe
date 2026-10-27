"""Compte-rendu et ordonnance rédigés par Claude depuis la transcription, puis contrôlés (citations mot pour mot,
chiffres, médicaments) ; IA simulée de la démo."""

import json
import logging
import re
from typing import BinaryIO

import anthropic
from pydantic import BaseModel

from app import doublons
from app.config import get_settings
from app.i18n import langue_courante
from app.i18n import t as traduire
from app.langues import LANGUE_DEFAUT, NOMS_EN_ANGLAIS
from app.llm import client, transcription
from app.llm.client import LLMError, _text
from app.llm.contexte import (
    CONSIGNE_MEDICAMENTS_ISRAEL,
    LETTRES_DE_LIAISON,
    _non_specifies,
    _norm,
    _not_specified,
    bloc_dossier,
    bloc_marques_entendues,
    bloc_preferences,
)
from app.routers.medicaments import est_medicament_valide
from app.schemas import CompteRendu, Extraction, Extrait, Ordonnance

log = logging.getLogger("medscribe.llm")


PROMPT_VERSION = "v3.17"  # à incrémenter à chaque modification du prompt, puis relancer evals.run_eval


STUB_MODEL = "stub"


def build_system_prompt(preferences: str | None = None, langue: str = LANGUE_DEFAUT) -> str:
    """Consignes du compte-rendu. Étape 11.9 : rédigé dans la langue du MÉDECIN, quelle que soit la langue parlée
    pendant la consultation (les citations restent dans la langue d'origine : elles prouvent ce qui a été dit).
    Étape 12.10 : médicaments nommés comme dans le registre du ministère de la Santé israélien (13.5a : toujours)."""
    ns = _not_specified(langue)
    sortie = NOMS_EN_ANGLAIS.get(langue, NOMS_EN_ANGLAIS[LANGUE_DEFAUT]).upper()
    base = f"""You are a medical documentation assistant. You produce a DRAFT clinical report that a physician will review.

OUTPUT RULES
- The transcription may be in any language (often French, Hebrew, Arabic, Russian, English or Spanish), sometimes
  mixed. Understand it as it was spoken.
- Write every free-text field in {sortie}, the physician's language, whatever language was spoken. Only the
  "citation" values stay in the original language.
- Write drug and exam names the way they are usually written in {sortie} (international name or brand), never
  invented: the citation proves what was really said.
- "langue_transcription": the ISO 639-1 code (two lowercase letters, e.g. "fr", "he", "ar") of the main language
  spoken in the transcription.
- Use ONLY information explicitly present in the transcription. Never invent anything.
  If a text field has no information, write "{ns}". If a list has no information, leave it empty.
- "motif_consultation": one clear paragraph (2 to 6 sentences, under 1500 characters) giving the reason for the visit,
  its context and the nuances of the complaint expressed by the patient.
- "symptomes": only symptoms the patient actually reports having. A symptom the patient denies or that the doctor
  rules out ("pas de fièvre", "no nausea", "Des nausées ? Non") is NEVER listed in "symptomes", not even worded as
  "absence de fièvre". If such a negative finding matters, mention it in "motif_consultation" instead.
- "examen_clinique": what the doctor finds or measures TODAY during the visit, one finding per entry, with the
  values exactly as said (blood pressure, pulse, temperature, oxygen saturation, weight, auscultation, palpation,
  throat, ears, skin, an ECG or a strip test done in the office...). Never a number that was not said, never a finding
  the doctor did not state. A normal finding stated by the doctor ("le ventre est souple", "lungs are clear") is a
  finding. What the patient reports belongs to "symptomes"; exams to be done later belong to "examens_a_realiser".
  Empty list if the doctor examines nothing aloud.
- "mesures": the weight in kg ("poids_kg") and the height in cm ("taille_cm") measured TODAY in the office, as
  numbers; null when not measured today. A weight or height the patient only remembers or reports from before ("I
  weighed 84 kg a month ago", "my scale at home says 88") is NOT a measure of today: null. These values update the
  patient's permanent file when the doctor validates the report.
- "diagnostic_presume": only if the doctor states or suggests one in the transcription, otherwise "{ns}".
- The report covers TODAY'S visit only. Permanent information (allergies, past medical history, long-term
  treatments) belongs to the patient's file, which the doctor keeps separately. If such information is said and
  matters for today's visit (e.g. an allergy that changed the prescription), mention it briefly in "motif_consultation".
- "medicaments": ONLY drugs that the doctor explicitly prescribes or recommends in the transcription, with the dose
  and schedule that were said. Never suggest a drug, a dose or an exam yourself.
  Each entry must name a specific drug (brand or molecule). Advice without a named product ("des pastilles pour la
  gorge", "un sirop", "une crème hydratante") goes in "recommandations_generales", not in "medicaments".
- "extraits": proof of grounding. Give one entry for the motif (champ "motif"), one for the diagnostic if any
  (champ "diagnostic"), one for the clinical exam if any (champ "examen_clinique", a phrase where the doctor
  states a finding), one per drug (champ "medicament:<name>") and one per exam (champ "examen:<name>").
  Each "citation" is a short phrase COPIED WORD FOR WORD from the transcription, in its ORIGINAL language, never translated.

SPEECH-TO-TEXT NOISE (CRITICAL)
- The transcription comes from an automatic speech-to-text tool. It can contain phonetic misspellings and slang,
  especially in Hebrew (for example "מכי" sounds like "מקיא" = vomiting, "משתהל" sounds like "משתעל" = coughing,
  "קאקי" = stool). Sound the words out to work out the symptom that was really said before writing it up.
- NEVER add a symptom (sweating, skin discoloration, ...) that is not really present in the speech.
- Blood pressure in Hebrew is said "X על Y" (X over Y). Speech-to-text often loses the first number: "100 על 60"
  becomes "מעל 60" ("above 60"). When a blood pressure is incomplete or odd, never guess the missing number: write
  what was heard and add that the value must be checked (in the physician's language).
- After the transcription you may receive a PATIENT FILE: what was known before this visit (allergies, history,
  long-term treatments). Use it only to recognize a name the speech-to-text distorted (for example "וסק" when the
  file says "נורווסק" / Norvasc: write Norvasc). Never copy anything from it into the report unless it is said in the
  transcription: the report covers what was said today.
"""
    return base + CONSIGNE_MEDICAMENTS_ISRAEL + bloc_preferences(preferences)


class LLMExtraction(BaseModel):
    compte_rendu: CompteRendu
    ordonnance: Ordonnance
    extraits: list[Extrait]
    # Langue parlée pendant la consultation (code ISO 639-1), étape 11.9. Exigée dans le schéma envoyé à l'IA (voir
    # EXTRACTION_SCHEMA), mais tolérée si elle manque : une langue inconnue ne doit jamais faire perdre le compte-rendu.
    langue_transcription: str = ""


# Schéma envoyé à l'API. Les limites de longueur (non supportées par les sorties structurées) deviennent de simples
# indications pour le modèle ; elles sont appliquées ensuite par _clamp() plutôt que de faire échouer la consultation.
EXTRACTION_SCHEMA = anthropic.transform_schema(LLMExtraction)


EXTRACTION_SCHEMA["required"] = [*EXTRACTION_SCHEMA["required"], "langue_transcription"]


EXTRACTION_SCHEMA["properties"]["langue_transcription"].pop("description", None)  # « {default: } » : sans objet ici


# Examen clinique et mesures (13.1f2b) : facultatifs pour les anciens comptes-rendus, mais toujours remplis par l'IA
# (liste vide, null) : sinon elle les oublie sans rien dire.
for _nom, _champs in (("CompteRendu", ("examen_clinique", "mesures")), ("Mesures", ("poids_kg", "taille_cm"))):
    _defn = EXTRACTION_SCHEMA["$defs"][_nom]
    _defn["required"] = [*_defn.get("required", []), *(c for c in _champs if c not in _defn.get("required", []))]
    for _c in _champs:
        _defn["properties"][_c].pop("default", None)
        if _nom == "Mesures":
            _defn["properties"][_c].pop("description", None)  # « {default: None} »


def _citation_trouvee(citation: str, padded: str) -> bool:
    """`citation` (normalisée) figure-t-elle mot pour mot dans `padded` (transcription normalisée entourée d'espaces) ?"""
    if not citation:
        return False
    if f" {citation} " in padded:
        return True
    if len(citation.split(" ", 1)[0]) < 2:  # un bout de mot d'une lettre ne prouve rien
        return False
    return re.search(f" [{LETTRES_DE_LIAISON}]{{1,4}}{re.escape(citation)} ", padded) is not None


def check_grounding(ex: Extraction) -> list[str]:
    """Alertes affichées en marge du brouillon, dans la langue de la requête (celle du médecin : brouillon.py).
    Médicaments vérifiés dans le registre israélien (étapes 12.10 et 13.5a)."""
    padded = f" {_norm(ex.transcription)} "
    warnings: list[str] = []
    if not ex.extraits:
        warnings.append(traduire("serveur.alerte_aucune_citation"))
    for e in ex.extraits:
        if not _citation_trouvee(_norm(e.citation), padded):
            warnings.append(traduire("serveur.alerte_citation_introuvable", champ=e.champ))
    # Un diagnostic doit être justifié par une phrase réellement prononcée, sinon l'IA l'a peut-être déduit seule.
    diagnostic = _norm(ex.compte_rendu.diagnostic_presume)
    if diagnostic not in _non_specifies() and not any(e.champ.strip().casefold() == "diagnostic" for e in ex.extraits):
        warnings.append(traduire("serveur.alerte_diagnostic_sans_citation"))
    # Examen clinique (13.1f2b) : une phrase du médecin le prouve, et aucun chiffre n'est inventé (tension, poids...).
    if ex.compte_rendu.examen_clinique and not any(e.champ.strip().casefold() == "examen_clinique"
                                                   for e in ex.extraits):
        warnings.append(traduire("serveur.alerte_examen_sans_citation"))
    warnings += [traduire("serveur.alerte_chiffre_examen_non_dit", chiffre=x) for x in chiffres_non_dits(ex)]
    for m in ex.ordonnance.medicaments:
        entendu = medicament_entendu(ex, m.nom)
        if not est_medicament_valide(m.nom):
            # Deux situations très différentes pour le médecin : une invention de l'IA (grave) ou un nom réellement
            # prononcé mais absent de la base (orthographe, produit sans AMM, conseil sans nom de produit).
            warnings.append(traduire("serveur.alerte_medicament_hors_base" if entendu
                                     else "serveur.alerte_medicament_invente", nom=m.nom))
            continue
        if not entendu:
            warnings.append(traduire("serveur.alerte_medicament_non_entendu", nom=m.nom))
    # Même molécule deux fois (étape 12.10c : Acamol + Paracetamol), avec la dose totale quand elle se lit sans doute.
    for d in doublons.doublons([m.model_dump() for m in ex.ordonnance.medicaments]):
        if d.total_mg is None:
            warnings.append(traduire("serveur.alerte_doublon_molecule_sans_total", molecule=d.molecule,
                                     noms=doublons.noms_lies(d)))
        else:
            warnings.append(traduire("serveur.alerte_doublon_molecule", molecule=d.molecule, noms=doublons.noms_lies(d),
                                     total=doublons.ecrire_dose(d.total_mg, langue_courante.get())))
    return warnings


def _nombres(texte: str) -> list[float]:
    return [float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", texte or "")]


def chiffres_non_dits(ex: Extraction) -> list[str]:
    """Nombres de l'examen clinique et des mesures absents de la transcription (« 37,8 » = « 37.8 » ; une taille de
    176 cm peut avoir été dite « 1,76 »). Les petits entiers sont ignorés : souvent dits en lettres (« deux bruits »)."""
    dits = set(_nombres(ex.transcription))
    m = ex.compte_rendu.mesures
    ecrits = [*(x for e in ex.compte_rendu.examen_clinique for x in _nombres(e)),
              *(x for x in (m.poids_kg, m.taille_cm) if x is not None)]
    absents = []
    for x in ecrits:
        dit = x in dits or (x == m.taille_cm and round(x / 100, 2) in dits)
        if not dit and (x != int(x) or x >= 10) and f"{x:g}" not in absents:
            absents.append(f"{x:g}")
    return absents


def medicament_entendu(ex: Extraction, nom: str) -> bool:
    """Le médicament a-t-il été prononcé ? Son nom dans la transcription, ou sa citation (« medicament:<nom> »)
    retrouvée mot pour mot. Étape 11.9 : une consultation en hébreu donne « Amoxicilline » dans un compte-rendu en
    français et « אמוקסיצילין » dans la transcription ; seule la citation, dans la langue d'origine, le prouve."""
    padded = f" {_norm(ex.transcription)} "
    tokens = _norm(nom).split()
    if not tokens:
        return False
    if f" {tokens[0]} " in padded:
        return True
    for e in ex.extraits:
        champ, _, cite = e.champ.partition(":")
        if (champ.strip().casefold() == "medicament" and (_norm(cite).split() or [""])[0] == tokens[0]
                and _citation_trouvee(_norm(e.citation), padded)):
            return True
    return False


def model_name(ex: Extraction) -> str:
    return getattr(ex, "_model_used", None) or "unknown"


def _snippet(text: str, limit: int = 140) -> str:
    t = text.strip()
    if len(t) <= limit:
        return t
    cut = t[:limit]
    return cut.rsplit(" ", 1)[0] if " " in cut else cut


def _stub(text: str, langue: str = LANGUE_DEFAUT) -> Extraction:
    snippet = _snippet(text)
    ns = _not_specified(langue)
    ex = Extraction(
        transcription=text,
        compte_rendu=CompteRendu(
            motif_consultation=snippet, symptomes=[], diagnostic_presume=ns
        ),
        ordonnance=Ordonnance(medicaments=[], examens_a_realiser=[], recommandations_generales=""),
        extraits=[Extrait(champ="motif", citation=snippet)],
    )
    ex._model_used = STUB_MODEL
    return ex


def _cut(value, limit: int):
    return value[:limit] if isinstance(value, str) else value


def _clamp(data: dict) -> None:
    cr = data.get("compte_rendu")
    if isinstance(cr, dict):
        for key, limit in (("motif_consultation", 2000), ("diagnostic_presume", 2000)):
            cr[key] = _cut(cr.get(key), limit)
        for key in ("symptomes", "examen_clinique"):
            if isinstance(cr.get(key), list):
                cr[key] = cr[key][:50]
        if isinstance(cr.get("mesures"), dict):  # hors des bornes du dossier : oubliée, jamais tout le compte-rendu
            for key, dans_les_bornes in (("poids_kg", lambda v: 0 < v <= 500), ("taille_cm", lambda v: 20 <= v <= 260)):
                v = cr["mesures"].get(key)
                if not isinstance(v, int | float) or isinstance(v, bool) or not dans_les_bornes(v):
                    cr["mesures"][key] = None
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
        raise LLMError(traduire("serveur.ia_structure")) from e
    code = llm_ex.langue_transcription.strip().lower()
    return Extraction(
        transcription=transcription,
        compte_rendu=llm_ex.compte_rendu,
        ordonnance=llm_ex.ordonnance,
        extraits=llm_ex.extraits,
        langue_source=code if re.fullmatch(r"[a-z]{2,3}", code) else None,  # code invalide : non affiché
    )


# Plafond de la réponse du compte-rendu, réflexion comprise (étape 13.1e) : une consultation d'1 h (~30 000 tokens de
# transcription en hébreu) a la place de finir. Au-delà de ~21 000, le SDK exige l'envoi en continu.
EXTRACTION_MAX_TOKENS = 64000


def _generate_json_claude(transcription: str, preferences: str | None = None, langue: str = LANGUE_DEFAUT,
                          dossier: str | None = None) -> tuple[str, str, dict]:
    """Renvoie (JSON brut, modèle qui a réellement répondu : peut être le modèle de repli, tokens consommés).
    Réponse coupée (`max_tokens`) : refaite UNE fois en effort moyen (moins de réflexion, même rédaction), puis erreur."""
    usage = {"input_tokens": 0, "output_tokens": 0}  # les deux appels comptés : c'est le coût réel
    for effort in ("high", "medium"):  # compte-rendu médical : la précision prime sur le coût
        log.info("Appel à Claude (extraction, effort %s)...", effort)
        resp = client._ask_claude(
            en_continu=True,
            max_tokens=EXTRACTION_MAX_TOKENS,
            output_config={
                "effort": effort,
                # Sortie structurée : l'API garantit un JSON conforme au schéma (ni à demander, ni à nettoyer).
                "format": {"type": "json_schema", "schema": EXTRACTION_SCHEMA},
            },
            system=build_system_prompt(preferences, langue),
            messages=[{"role": "user", "content": f"Transcription:\n{transcription}"
                                                  + bloc_marques_entendues(transcription) + bloc_dossier(dossier)}],
        )
        usage["input_tokens"] += resp.usage.input_tokens
        usage["output_tokens"] += resp.usage.output_tokens  # réflexion incluse
        if resp.stop_reason != "max_tokens":
            return _text(resp), resp.model, usage
        log.warning("Compte-rendu coupé par max_tokens en effort %s.", effort)
    raise LLMError(traduire("serveur.consultation_trop_longue"), status=422)


def extract_from_text(transcription: str, preferences: str | None = None, langue: str = LANGUE_DEFAUT,
                      dossier: str | None = None) -> Extraction:
    """Compte-rendu rédigé dans `langue` (celle du médecin), quelle que soit la langue de la transcription ;
    médicaments nommés comme dans le registre israélien (étape 12.10)."""
    settings = get_settings()
    if settings.llm_backend == "stub":
        return _stub(transcription, langue)

    raw, model, usage = _generate_json_claude(transcription, preferences, langue, dossier)
    ex = _parse(raw, transcription)
    ex._model_used = model
    ex._usage = usage
    return ex


TEXTE_DEMO_CONSULTATION = "[Mode démo] Le patient se plaint de maux de tête depuis deux jours."


def extract_from_audio(source: str | BinaryIO, preferences: str | None = None, langue: str = LANGUE_DEFAUT,
                       dossier: str | None = None) -> Extraction:
    """`source` : chemin ou audio déjà en mémoire (fichier déchiffré par le worker, étape 14.3f2)."""
    if get_settings().llm_backend == "stub":
        return _stub(TEXTE_DEMO_CONSULTATION, langue)
    text = transcription.transcrire(source)
    if len(text) < 10:
        raise LLMError(traduire("serveur.aucune_parole"), status=422)
    return extract_from_text(text, preferences, langue, dossier)
