"""Report and prescription written by Claude from the transcript, then checked (word-for-word quotes, numbers, drugs); the
demo's simulated AI."""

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


PROMPT_VERSION = "v3.17"  # increment at every change of the prompt, then run evals.run_eval again


STUB_MODEL = "stub"


def build_system_prompt(preferences: str | None = None, langue: str = LANGUE_DEFAUT) -> str:
    """Instructions of the report. Step 11.9: written in the DOCTOR's language, whatever the language spoken during the
    consultation (quotes stay in the original language: they prove what was said).
    Step 12.10: drugs named as in the Israeli Ministry of Health registry (13.5a: always)."""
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
    # Language spoken during the consultation (ISO 639-1 code), step 11.9. Required in the schema sent to the AI (see
    # EXTRACTION_SCHEMA), but tolerated if missing: an unknown language must never lose the report.
    langue_transcription: str = ""


# Schema sent to the API. Length limits (not supported by structured outputs) become mere hints for the model; they are then
# applied by _clamp() instead of making the consultation fail.
EXTRACTION_SCHEMA = anthropic.transform_schema(LLMExtraction)


EXTRACTION_SCHEMA["required"] = [*EXTRACTION_SCHEMA["required"], "langue_transcription"]


EXTRACTION_SCHEMA["properties"]["langue_transcription"].pop("description", None)  # « {default: } » : sans objet ici


# Clinical examination and measurements (13.1f2b): optional for old reports, but always filled in by the AI (empty list,
# null): otherwise it forgets them without saying anything.
for _nom, _champs in (("CompteRendu", ("examen_clinique", "mesures")), ("Mesures", ("poids_kg", "taille_cm"))):
    _defn = EXTRACTION_SCHEMA["$defs"][_nom]
    _defn["required"] = [*_defn.get("required", []), *(c for c in _champs if c not in _defn.get("required", []))]
    for _c in _champs:
        _defn["properties"][_c].pop("default", None)
        if _nom == "Mesures":
            _defn["properties"][_c].pop("description", None)  # « {default: None} »


def _citation_trouvee(citation: str, padded: str) -> bool:
    """Does `citation` (normalised) appear word for word in `padded` (normalised transcript surrounded by spaces)?"""
    if not citation:
        return False
    if f" {citation} " in padded:
        return True
    if len(citation.split(" ", 1)[0]) < 2:  # a one-letter piece of a word proves nothing
        return False
    return re.search(f" [{LETTRES_DE_LIAISON}]{{1,4}}{re.escape(citation)} ", padded) is not None


def check_grounding(ex: Extraction) -> list[str]:
    """Warnings shown in the margin of the draft, in the request's language (the doctor's: brouillon.py).
    Drugs checked against the Israeli registry (steps 12.10 and 13.5a)."""
    padded = f" {_norm(ex.transcription)} "
    warnings: list[str] = []
    if not ex.extraits:
        warnings.append(traduire("serveur.alerte_aucune_citation"))
    for e in ex.extraits:
        if not _citation_trouvee(_norm(e.citation), padded):
            warnings.append(traduire("serveur.alerte_citation_introuvable", champ=e.champ))
    # A diagnosis must be backed by a sentence that was really said, otherwise the AI may have inferred it on its own.
    diagnostic = _norm(ex.compte_rendu.diagnostic_presume)
    if diagnostic not in _non_specifies() and not any(e.champ.strip().casefold() == "diagnostic" for e in ex.extraits):
        warnings.append(traduire("serveur.alerte_diagnostic_sans_citation"))
    # Clinical examination (13.1f2b): a sentence from the doctor proves it, and no number is invented (blood pressure,
    # weight...).
    if ex.compte_rendu.examen_clinique and not any(e.champ.strip().casefold() == "examen_clinique"
                                                   for e in ex.extraits):
        warnings.append(traduire("serveur.alerte_examen_sans_citation"))
    warnings += [traduire("serveur.alerte_chiffre_examen_non_dit", chiffre=x) for x in chiffres_non_dits(ex)]
    for m in ex.ordonnance.medicaments:
        entendu = medicament_entendu(ex, m.nom)
        if not est_medicament_valide(m.nom):
            # Two very different situations for the doctor: an invention of the AI (serious) or a name really said but
            # missing from the database (spelling, unlicensed product, advice without a product name).
            warnings.append(traduire("serveur.alerte_medicament_hors_base" if entendu
                                     else "serveur.alerte_medicament_invente", nom=m.nom))
            continue
        if not entendu:
            warnings.append(traduire("serveur.alerte_medicament_non_entendu", nom=m.nom))
    # The same molecule twice (step 12.10c: Acamol + Paracetamol), with the total dose when it can be read without doubt.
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
    """Numbers of the clinical examination and the measurements missing from the transcript ("37,8" = "37.8"; a height of
    176 cm may have been said as "1,76"). Small integers are ignored: often said in words ("two heart sounds")."""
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
    """Was the drug said aloud? Its name in the transcript, or its quote ("medicament:<name>") found word for word. Step
    11.9: a consultation in Hebrew gives "Amoxicilline" in a report in French and "אמוקסיצילין" in the transcript; only
    the quote, in the original language, proves it."""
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
        if isinstance(cr.get("mesures"), dict):  # outside the record's bounds: dropped, never the whole report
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
        langue_source=code if re.fullmatch(r"[a-z]{2,3}", code) else None,  # invalid code: not shown
    )


# Ceiling of the report's answer, thinking included (step 13.1e): a 1 h consultation (~30,000 tokens of Hebrew transcript)
# has room to finish. Beyond ~21,000, the SDK requires streaming.
EXTRACTION_MAX_TOKENS = 64000


def _generate_json_claude(transcription: str, preferences: str | None = None, langue: str = LANGUE_DEFAUT,
                          dossier: str | None = None) -> tuple[str, str, dict]:
    """Returns (raw JSON, the model that actually answered: may be the fallback model, tokens used).
    Answer cut off (`max_tokens`): redone ONCE at medium effort (less thinking, same writing), then an error."""
    usage = {"input_tokens": 0, "output_tokens": 0}  # both calls counted: that is the real cost
    for effort in ("high", "medium"):  # medical report: accuracy comes before cost
        log.info("Appel à Claude (extraction, effort %s)...", effort)
        resp = client._ask_claude(
            en_continu=True,
            max_tokens=EXTRACTION_MAX_TOKENS,
            output_config={
                "effort": effort,
                # Structured output: the API guarantees JSON that matches the schema (nothing to ask for, nothing to clean).
                "format": {"type": "json_schema", "schema": EXTRACTION_SCHEMA},
            },
            system=build_system_prompt(preferences, langue),
            messages=[{"role": "user", "content": f"Transcription:\n{transcription}"
                                                  + bloc_marques_entendues(transcription) + bloc_dossier(dossier)}],
        )
        usage["input_tokens"] += resp.usage.input_tokens
        usage["output_tokens"] += resp.usage.output_tokens  # thinking included
        if resp.stop_reason != "max_tokens":
            return _text(resp), resp.model, usage
        log.warning("Compte-rendu coupé par max_tokens en effort %s.", effort)
    raise LLMError(traduire("serveur.consultation_trop_longue"), status=422)


def extract_from_text(transcription: str, preferences: str | None = None, langue: str = LANGUE_DEFAUT,
                      dossier: str | None = None) -> Extraction:
    """Report written in `langue` (the doctor's), whatever the language of the transcript; drugs named as in the Israeli
    registry (step 12.10)."""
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
    """`source`: a path, or audio already in memory (file decrypted by the worker, step 14.3f2)."""
    if get_settings().llm_backend == "stub":
        return _stub(TEXTE_DEMO_CONSULTATION, langue)
    text = transcription.transcrire(source)
    if len(text) < 10:
        raise LLMError(traduire("serveur.aucune_parole"), status=422)
    return extract_from_text(text, preferences, langue, dossier)
