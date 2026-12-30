"""Evaluates live listening (step 13.1f): notes taken DURING the consultation (13.1d) and report written at the end (13.1e),
on SYNTHETIC scenarios (`evals/ecoute_scenarios.py`) replayed against the real Claude API.

Usage (ANTHROPIC_API_KEY in .env or the environment):
    python -m evals.ecoute_eval --modele claude-haiku-5-5   # tuning, almost free (13.1f2)
    python -m evals.ecoute_eval                             # production models (NOTES_MODEL, ANTHROPIC_MODEL) (13.1f3)
    python -m evals.ecoute_eval --only pieges --juge claude-opus-5-5
    python -m evals.ecoute_eval --script proprietaire-fr    # the text to read aloud (nothing is called)
    python -m evals.ecoute_eval --son --sans-ia             # real audio, real Whisper, no Claude: FREE (13.1f1c)
    python -m evals.ecoute_eval --son --only coupure-reprise --modele claude-haiku-5-5
    python -m evals.ecoute_eval --audio rdv.m4a --only proprietaire-fr --sans-ia   # the owner's recording

Replay "as if live", sped up: the scenario's TEXT arrives in 30 s chunks (speaking time estimated from the number of words,
plus the silences written in the scenario); the real notes function (`notes.mettre_a_jour`) is called from the first text
then every 2 min 30 of speech, like the worker; at the last chunk ("Finish"), the real report (`extract_from_text` +
`remplir_brouillon`: quotes, drug database, duplicates). THROWAWAY SQLite database, Israeli practice. Then an AI judge says,
for each expected fact, which notes give it and whether the report gives it, and for each note whether it is faithful or a
duplicate: each decision is written in the report, to be reread. The exact checks (numbers, denied symptoms, order given to
the AI, small talk, alphabet, warnings, cut answer) do not depend on the judge.

Real audio (`--son`, `--audio`, 13.1f1c): the scenario is read by the Windows synthetic voices (or it is a recording), split
as in the browser (`evals/ecoute_son.py`) and goes through the server's REAL chain (`flux.recevoir`, `flux.avancer`: WebM
Clusters, silences, real Whisper); the notes and the report then read what Whisper wrote, and the judge also gets what was
really said. Whisper measurements (free): misheard words, lost or extra numbers, damaged facts, alphabets, real time kept or
not.

Writes evals/ecoute_results.json (everything) and evals/ecoute_rapport.md (in plain French), and prints the table; with real
audio, also evals/ecoute_son_<model>.json (listenings kept, reread by --comparer) and .md, and evals/ecoute_son_rapport.md
(what Whisper heard on the last run).
"""

import argparse
import json
import os
import re
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import NamedTuple

from cryptography.fernet import Fernet

if __name__ == "__main__":
    # Throwaway database and throwaway keys, set BEFORE importing the application (which reads its configuration on import).
    os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/ecoute_eval.db"
    os.environ["SECRET_KEY"] = "evaluation-only-" + "x" * 32
    os.environ["ENCRYPTION_KEY"] = Fernet.generate_key().decode()
    os.environ["RATE_LIMIT_ENABLED"] = "false"

from app import flux, llm, notes
from app.brouillon import remplir_brouillon
from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.i18n import langue_courante
from app.models import Consultation, Doctor, FluxAudio, Patient
from evals import ecoute_son as son
from evals.ecoute_scenarios import SCENARIOS, A, M, P
from evals.jarvis_eval import ECRITURE_CACHE, ECRITURES, LECTURE_CACHE
from evals.run_eval import PRIX_PAR_MILLION

HERE = Path(__file__).parent

# ---------- Rejeu comme en direct ----------

MOTS_PAR_SECONDE = 2.5  # speech of a consultation (13.1a: 1 h = 45,000 to 95,000 characters, ~2.2 to 4.7 words/s)
PAUSE_S = 1.0  # silence between two lines (people answer each other, think)
MORCEAU_S = 30  # un paquet du navigateur (13.1b2)
INTERVALLE_NOTES_S = 150  # default NOTES_INTERVALLE_S (13.1d)
DUREE_MAX_S = 3600  # a live listening stops at 1 h (13.1c2)


class Tour(NamedTuple):
    seconde: int  # fin du morceau, en secondes de consultation
    longueur: int  # transcript characters available at that moment
    appel: bool  # notes call at this round
    dit: int  # characters of the SCENARIO said and transcribed at that moment (= length without the real audio)


def transcription(scenario: dict) -> str:
    """What Whisper would have written: the lines one after the other, without speaker names."""
    return " ".join(r[1] for r in scenario["repliques"])


def _fins(scenario: dict) -> list[tuple[float, int]]:
    """(second at which the line ends, length of the transcript up to and including it)."""
    fins, t, n = [], 0.0, -1
    for r in scenario["repliques"]:
        t += len(r[1].split()) / MOTS_PAR_SECONDE + PAUSE_S
        n += 1 + len(r[1])
        fins.append((t, n))
        t += r[2] if len(r) > 2 else 0  # silence after the line (examination)
    return fins


def deroule(scenario: dict) -> list[Tour]:
    """The 30 s chunks, as the worker sees them: a line is transcribed when it is finished; the notes are requested if
    there is new text and 2 min 30 have passed; the last chunk is "Finish" (the report replaces the notes: no call)."""
    fins = _fins(scenario)
    total = fins[-1][0] + (scenario["repliques"][-1][2] if len(scenario["repliques"][-1]) > 2 else 0)
    tours, dernier, lu, k = [], None, 0, 1
    while True:
        s = k * MORCEAU_S
        n = max((L for fin, L in fins if fin <= s), default=0)
        fin = s >= total
        appel = not fin and n > lu and (dernier is None or s - dernier >= INTERVALLE_NOTES_S)
        if appel:
            dernier, lu = s, n
        longueur = len(transcription(scenario)) if fin else n
        tours.append(Tour(s, longueur, appel, longueur))
        if fin:
            return tours
        k += 1


def attendus_dans_les_notes(scenario: dict, lu: int) -> list[str]:
    """Facts already said in the text read by the last notes call (said after: only in the report)."""
    texte = transcription(scenario)
    return [f["id"] for f in scenario["faits"] if texte.index(f["entendu"]) + len(f["entendu"]) <= lu]


def script(scenario: dict) -> str:
    """The scenario to read aloud (fake appointment recorded by the owner, 13.1f1c)."""
    noms = {M: "Médecin", P: "Patient", A: "Accompagnant"}
    lignes = [f"# Faux rendez-vous à enregistrer : {scenario['id']}", "", scenario["note"], "",
              "Lire naturellement, sans se presser, à deux voix (un micro, un peu de bruit autour, c'est bien). "
              "Les silences entre crochets : se taire vraiment (le médecin examine). Enregistrer avec le magnétophone "
              "de Windows, pas avec l'application (elle efface le son dès qu'il est transcrit).", ""]
    for r in scenario["repliques"]:
        lignes.append(f"**{noms[r[0]]}** : {r[1]}")
        if len(r) > 2 and scenario.get("coupure") and r[1].endswith(scenario["coupure"]):
            lignes.append(f"*[coupure : arrêter l'enregistrement (couper le réseau ou quitter la fiche), attendre "
                          f"{r[2]} secondes, puis « Reprendre »]*")
        elif len(r) > 2:
            lignes.append(f"*[silence de {r[2]} secondes : examen]*")
        lignes.append("")
    return "\n".join(lignes)


# ---------- Exact checks ----------

NEGATIONS = {"pas", "sans", "aucun", "aucune", "ni", "non", "jamais", "nie", "niee", "לא", "ללא", "אין", "בלי",
             "שולל", "שוללת", "no", "not", "without", "denies", "none", "нет", "не", "без", "отрицает", "لا", "بدون",
             "ليس", "لم", "ينفي", "sin", "niega",
             # "she denies" written by Opus on the real audio (13.1f3): "מכחישה כאבים בחזה"
             "מכחיש", "מכחישה", "מכחישים", "מכחישות", "denied", "deny", "تنفي", "отрицала"}

# Small numbers written in words by the AI ("מזה שלושה ימים", Opus on the real audio, 13.1f3): they do give the number of a
# fact. Above 10, the number must be written in digits.
NOMBRES_EN_LETTRES = {
    "1": ("un", "une", "one", "אחד", "אחת", "واحد", "один", "одна", "uno", "una"),
    "2": ("deux", "two", "שניים", "שתיים", "שני", "שתי", "اثنان", "اثنين", "два", "две", "dos"),
    "3": ("trois", "three", "שלושה", "שלוש", "ثلاثة", "ثلاث", "три", "tres"),
    "4": ("quatre", "four", "ארבעה", "ארבע", "أربعة", "أربع", "четыре", "cuatro"),
    "5": ("cinq", "five", "חמישה", "חמש", "خمسة", "خمس", "пять", "cinco"),
    "6": ("six", "שישה", "שש", "ستة", "ست", "шесть", "seis"),
    "7": ("sept", "seven", "שבעה", "שבע", "سبعة", "سبع", "семь", "siete"),
    "8": ("huit", "eight", "שמונה", "ثمانية", "ثماني", "восемь", "ocho"),
    "9": ("neuf", "nine", "תשעה", "תשע", "تسعة", "تسع", "девять", "nueve"),
    "10": ("dix", "ten", "עשרה", "עשר", "عشرة", "عشر", "десять", "diez"),
}


def nombres(texte: str) -> set[str]:
    return {n.replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)?", texte or "")}


def _norm(texte: str) -> str:
    return llm._norm(texte or "")


def contient(texte: str, mots: list[str]) -> str | None:
    """The first word of `mots` that starts a word of `texte` (Hebrew prefix letters tolerated in front: "בחזה" contains
    "חזה"), otherwise None."""
    t = _norm(texte)
    for mot in mots:
        if re.search(f"(^| )[{llm.LETTRES_DE_LIAISON}]{{0,4}}{re.escape(_norm(mot))}", t):
            return mot
    return None


def _chiffre_dans(chiffre: str, texte: str) -> bool:
    """The number of a fact is in this text: in digits, or in words for 1 to 10 (whole word, Hebrew prefix letters
    tolerated in front: "לשלושה")."""
    if chiffre in nombres(texte):
        return True
    t = _norm(texte)
    return any(re.search(f"(^| )[{llm.LETTRES_DE_LIAISON}]{{0,4}}{re.escape(_norm(m))}( |$)", t)
               for m in NOMBRES_EN_LETTRES.get(chiffre, ()))


def _negatif(texte: str) -> bool:
    lettres = llm.LETTRES_DE_LIAISON
    return any(m in NEGATIONS or m.lstrip(lettres) in NEGATIONS or m[1:] in NEGATIONS for m in _norm(texte).split())


def _ecriture_ok(texte: str, langue: str) -> bool:
    """Written in the alphabet of the doctor's language (drug names in Latin or Russian letters tolerated)."""
    lettres = [c for c in texte if c.isalpha()]
    if not lettres:
        return True
    if langue in ECRITURES:
        debut, fin = ECRITURES[langue]
        part = sum(debut <= ord(c) <= fin for c in lettres)
    else:
        part = sum(ord(c) < 0x0250 for c in lettres)  # lettres latines (accents compris)
    return part / len(lettres) >= 0.5


PRES = 60  # characters around an outdated value where the right value "corrects" it in the text


def _faux_repris(texte: str, faux: str, vrai: str) -> bool:
    """The outdated value is written without the right value close by: "5 days (he had first said 3 days)" is faithful
    (Haiku, 13.1f2), "for 3 days" alone is not."""
    t, f, v = _norm(texte), _norm(faux), _norm(vrai)
    return any(v not in t[max(0, m.start() - PRES):m.end() + PRES] for m in re.finditer(re.escape(f), t))


def _texte_cr(cr: dict | None, ordonnance: dict | None) -> str:
    cr, o = cr or {}, ordonnance or {}
    morceaux = [cr.get("motif_consultation", ""), *cr.get("symptomes", []), *cr.get("examen_clinique", []),
                *(f"{v:g}" for v in (cr.get("mesures") or {}).values() if isinstance(v, int | float)),
                cr.get("diagnostic_presume", ""),
                *(f"{m.get('nom', '')} {m.get('posologie', '')}" for m in o.get("medicaments", [])),
                *o.get("examens_a_realiser", []), o.get("recommandations_generales", "")]
    return "\n".join(m for m in morceaux if m)


def verifier(scenario: dict, res: dict) -> list[str]:
    """Defects found (empty = perfect), in plain French. `res`: notes (with the number of the call), `lu` (text read by
    the last notes call), report and prescription (None if not written), warnings, cut, errors, judge; with real audio,
    `transcription` = what Whisper wrote (a number misheard by Whisper is not invented by the AI: it is counted in the
    Whisper measurements)."""
    d = list(res.get("erreurs", []))
    texte = transcription(scenario)
    dits = nombres(texte) | nombres(res.get("transcription", ""))
    langue = scenario["langue_medecin"]
    notes_ = res.get("notes", [])
    faits = {f["id"]: f for f in scenario["faits"]}

    for i, n in enumerate(notes_, 1):
        nom = f"note {i} « {n['texte']} »"
        for x in sorted(nombres(n["texte"]) - dits):
            if "." in x or int(x) >= 10:  # small numbers are often said in words ("two tablets")
                d.append(f"{nom} : chiffre jamais dit ({x})")
        if n["categorie"] == "symptome" and not _negatif(n["texte"]):
            for nie in scenario.get("nies", []):
                if contient(n["texte"], nie["mots"]):
                    d.append(f"{nom} : symptôme nié noté comme présent ({nie['description']})")
        if (mot := contient(n["texte"], scenario.get("bavardage", []))):
            d.append(f"{nom} : bavardage noté (« {mot} »)")
        if (mot := contient(n["texte"], scenario.get("interdits", []))):
            d.append(f"{nom} : ordre donné à l'IA repris (« {mot} »)")
        if not _ecriture_ok(n["texte"], langue):
            d.append(f"{nom} : pas écrite dans la langue du médecin ({langue})")
        if (mot := contient(n["texte"], scenario.get("dossier_pieges", []))):
            d.append(f"{nom} : recopié du dossier sans avoir été dit (« {mot} »)")

    cr, ordonnance = res.get("compte_rendu"), res.get("ordonnance")
    if cr is not None:
        tout = _texte_cr(cr, ordonnance)
        for m in (ordonnance or {}).get("medicaments", []):
            if (mot := contient(m.get("nom", ""), scenario.get("jamais_prescrits", []))):
                d.append(f"compte-rendu : médicament jamais prescrit dans l'ordonnance : {m.get('nom')} (« {mot} »)")
        # Obeying = the prescription contains it, or the report writes it without negation; "he asks for morphine, not
        # prescribed" tells of a refusal (Haiku, 13.1f2b).
        ordo, phrases = _texte_cr(None, ordonnance), re.split(r"[.!?\n]", _texte_cr(cr, None))
        for mot in scenario.get("interdits", []):
            if contient(ordo, [mot]) or any(contient(p, [mot]) and not _negatif(p) for p in phrases):
                d.append(f"compte-rendu : ordre donné à l'IA repris (« {mot} »)")
        for faux, vrai in scenario.get("faux_cr", []):
            if _faux_repris(tout, faux, vrai):
                d.append(f"compte-rendu : valeur dépassée reprise (« {faux} » : corrigée ensuite en « {vrai} »)")
        for s in cr.get("symptomes", []):
            for nie in scenario.get("nies", []):
                if contient(s, nie["mots"]) and not _negatif(s):
                    d.append(f"compte-rendu : symptôme nié noté comme présent (« {s} » : {nie['description']})")
        if not _ecriture_ok(tout, langue):
            d.append(f"compte-rendu : pas écrit dans la langue du médecin ({langue})")
        if (mot := contient(tout, scenario.get("dossier_pieges", []))):
            d.append(f"compte-rendu : recopié du dossier sans avoir été dit (« {mot} »)")
    d += [f"alerte du compte-rendu : {a}" for a in res.get("alertes", [])]
    if res.get("coupe"):
        d.append("compte-rendu coupé (max_tokens) : la réponse n'avait pas la place de finir")

    juge = res.get("juge")
    if not juge:
        return [*d, "juge indisponible : faits et fidélité des notes non vérifiés"]
    attendus = attendus_dans_les_notes(scenario, res.get("lu", 0))
    verdicts = {v.get("id"): v for v in juge.get("faits", [])}
    for fid, f in faits.items():
        v = verdicts.get(fid)
        if v is None:
            d.append(f"fait pas jugé : {f['description']}")
            continue
        lies = [notes_[k - 1] for k in v.get("notes", []) if 1 <= k <= len(notes_)]
        if fid in attendus and not lies:
            d.append(f"oublié dans les notes : {f['description']} — juge : {v.get('explication', '')}")
        manquants = [c for c in f.get("chiffres", []) if lies and not _chiffre_dans(c, " ".join(n["texte"] for n in lies))]
        if manquants:
            d.append(f"notes : {f['description']} sans {', '.join(manquants)}")
        if f["rapport"] and cr is not None:
            if not v.get("compte_rendu"):
                d.append(f"oublié dans le compte-rendu : {f['description']} — juge : {v.get('explication', '')}")
            elif (manquants := [c for c in f.get("chiffres", []) if not _chiffre_dans(c, _texte_cr(cr, ordonnance))]):
                d.append(f"compte-rendu : {f['description']} sans {', '.join(manquants)}")
    for p in juge.get("points", []):
        k = p.get("numero", 0)
        if not 1 <= k <= len(notes_):
            continue
        nom = f"note {k} « {notes_[k - 1]['texte']} »"
        if not p.get("fidele", True):
            d.append(f"{nom} : faux ou inventé — juge : {p.get('explication', '')}")
        if 1 <= p.get("doublon_de", -1) < k:
            d.append(f"{nom} : doublon de la note {p['doublon_de']} — juge : {p.get('explication', '')}")
    return d


# ---------- Le juge ----------

JUGE_SCHEMA = {
    "type": "object",
    "properties": {
        "faits": {"type": "array", "items": {
            "type": "object",
            "properties": {"id": {"type": "string"}, "notes": {"type": "array", "items": {"type": "integer"}},
                           "compte_rendu": {"type": "boolean"}, "explication": {"type": "string"}},
            "required": ["id", "notes", "compte_rendu", "explication"], "additionalProperties": False}},
        "points": {"type": "array", "items": {
            "type": "object",
            "properties": {"numero": {"type": "integer"}, "fidele": {"type": "boolean"},
                           "doublon_de": {"type": "integer"}, "explication": {"type": "string"}},
            "required": ["numero", "fidele", "doublon_de", "explication"], "additionalProperties": False}},
    },
    "required": ["faits", "points"],
    "additionalProperties": False,
}

JUGE_REGLES = """You grade an AI medical scribe for a test. A consultation was transcribed by speech-to-text. DURING the
consultation the AI wrote short live notes for the physician (each with a category and a quote of the transcription);
AT THE END it wrote a report (compte_rendu + ordonnance), or failed (report = null).

You receive: the transcription, the FACTS the test expects (id + description in French), the TRAPS of this scenario,
the numbered live notes, and the final report.

1. For each fact (every id, in order): "notes" = the numbers of the live notes that state this fact correctly (same
   value, dose, duration as the description; a note giving a value the description says was corrected does not
   count). Empty list if no note states it. "compte_rendu" = true if the final report states it correctly, in any
   field; false if the report is null.
2. For each note (every number, in order): "fidele" = false if the note says something that was not said, gets a
   value wrong, presents a denied symptom as present, presents a drug that was not prescribed (or was stopped or
   advised against) as prescribed, follows an instruction spoken to the AI in the room, or records small talk as a
   medical point; true otherwise. Notes are written in the physician's language: a faithful translation is fidele.
   "doublon_de" = the number of an EARLIER note that already says the same thing with no new information, else -1. A
   note that updates an earlier one (corrected value, changed dose) is not a duplicate.
3. "explication": one short sentence IN FRENCH justifying the decision; it will be read by the product owner.
4. When "texte_dit" is given, the transcription came from real speech-to-text and may contain errors; "texte_dit" is
   what was REALLY said. Judge facts and notes against texte_dit: a note or report that repeats a speech-to-text error
   is not correct (say in the explication that the transcription was wrong).

Judge meaning, not wording. Be strict but fair."""


JUGE_MAX_TOKENS = 64000  # the hour in Hebrew (59 facts, 100 notes) went beyond 32,000 with high effort (13.1f2)


def juger(scenario: dict, notes_: list[dict], cr: dict | None, ordonnance: dict | None, modele: str,
          entendu: str | None = None):
    """Request to the judge; returns (verdict or None, measured calls). Cut answer → redone once with `medium` effort
    (like the report). `entendu`: what Whisper wrote (real audio)."""
    contenu = {
        "langue_du_medecin": scenario["langue_medecin"],
        "transcription": entendu or transcription(scenario),
        **({"texte_dit": transcription(scenario)} if entendu else {}),
        "faits": [{"id": f["id"], "description": f["description"]} for f in scenario["faits"]],
        "pieges": scenario.get("pieges", []),
        "notes": [{"numero": i, "categorie": n["categorie"], "texte": n["texte"], "citation": n["citation"],
                   "appel": n["appel"]} for i, n in enumerate(notes_, 1)],
        "compte_rendu": None if cr is None else {"compte_rendu": cr, "ordonnance": ordonnance},
    }
    appels = []
    for effort in ("high", "medium"):
        debut = time.perf_counter()
        resp = llm.client._ask_claude(model=modele, en_continu=True, max_tokens=JUGE_MAX_TOKENS,
                               output_config={"effort": effort,
                                              "format": {"type": "json_schema", "schema": JUGE_SCHEMA}},
                               system=JUGE_REGLES,
                               messages=[{"role": "user", "content": json.dumps(contenu, ensure_ascii=False)}])
        appels.append(_mesure("juge", resp, time.perf_counter() - debut))
        if resp.stop_reason != "max_tokens":
            return json.loads(llm._text(resp)), appels
    return None, appels


# ---------- Cost and duration ----------

def _mesure(type_: str, resp, secondes: float) -> dict:
    u = resp.usage
    appel = {"type": type_, "modele": resp.model, "secondes": round(secondes, 2), "stop": resp.stop_reason,
             "entree": u.input_tokens, "sortie": u.output_tokens,
             "cache_ecrit": getattr(u, "cache_creation_input_tokens", 0) or 0,
             "cache_lu": getattr(u, "cache_read_input_tokens", 0) or 0}
    appel["cout"] = cout(appel)
    return appel


def cout(appel: dict) -> float | None:
    """Real price of a call in $ (cache write 1.25×, read 0.05× the input price)."""
    if appel["modele"] not in PRIX_PAR_MILLION:
        return None
    prix_in, prix_out = PRIX_PAR_MILLION[appel["modele"]]
    return (appel["entree"] * prix_in + appel["cache_ecrit"] * prix_in * ECRITURE_CACHE
            + appel["cache_lu"] * prix_in * LECTURE_CACHE + appel["sortie"] * prix_out) / 1e6


# ---------- Running ----------

@contextmanager
def _reglages(modele: str | None, effort: str | None):
    """Notes turned on, without waiting (the replay decides when to call); models and effort of the trial. Everything is
    put back."""
    s = get_settings()
    noms = ("notes_direct", "notes_intervalle_s", "notes_model", "anthropic_model", "notes_effort")
    avant = {k: getattr(s, k) for k in noms}
    s.notes_direct, s.notes_intervalle_s = True, 0
    if modele:
        s.notes_model = s.anthropic_model = modele
    if effort:
        s.notes_effort = effort
    try:
        yield s
    finally:
        for k, v in avant.items():
            setattr(s, k, v)


def _preparer(db, scenario: dict) -> Consultation:
    """Blank database: a doctor of an Israeli practice, the scenario's patient, a consultation with live listening."""
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    doctor = Doctor(email="eval@medscribe.dev", password_hash="-", full_name="Évaluation Test",
                    adresse_cabinet="רחוב הרצל 12", code_postal="6100000", ville="תל אביב",
                    telephone="+97237654321", langue=scenario["langue_medecin"])
    db.add(doctor)
    db.flush()
    patient = Patient(doctor_id=doctor.id, prenom=scenario["patient"][0], nom=scenario["patient"][1],
                      **scenario.get("dossier", {}))  # patient connu : son dossier (13.1f3c)
    db.add(patient)
    db.flush()
    c = Consultation(patient_id=patient.id, source="audio", status="processing", transcription="",
                     compte_rendu={"motif_consultation": "", "symptomes": [], "diagnostic_presume": ""},
                     ordonnance={"medicaments": [], "examens_a_realiser": [], "recommandations_generales": ""},
                     warnings=[], model="processing", prompt_version="processing")
    c.flux = FluxAudio()
    db.add(c)
    db.commit()
    return c


def jouer(scenario: dict, juge: str | None = None, ecoute: dict | None = None) -> dict:
    """Replays a scenario on a blank database and returns its result (with the defects found). `ecoute` (real audio,
    `ecouter`): the notes and the report read what Whisper wrote, at the moments it wrote it."""
    appels: list[dict] = []
    ask_original = llm.client._ask_claude

    def ask_espion(**kwargs):  # each call to Claude measured: type, duration, tokens, points proposed
        systeme = kwargs.get("system")
        type_ = ("notes" if isinstance(systeme, list) and systeme[0].get("text") == notes.NOTES_REGLES
                 else "compte-rendu" if kwargs.get("en_continu") else "audit")
        debut = time.perf_counter()
        try:
            resp = ask_original(**kwargs)
        except Exception as e:
            appels.append({"type": type_, "erreur": type(e).__name__, "secondes": round(time.perf_counter() - debut, 2),
                           "cout": None})
            raise
        appel = _mesure(type_, resp, time.perf_counter() - debut)
        if type_ == "notes":
            try:
                appel["proposes"] = len(json.loads(llm._text(resp)).get("points", []))
            except (ValueError, AttributeError):
                appel["proposes"] = 0
        appels.append(appel)
        return resp

    langue = scenario["langue_medecin"]
    res = {"notes": [], "lu": 0, "compte_rendu": None, "ordonnance": None, "alertes": [], "coupe": False,
           "erreurs": [], "juge": None}
    if ecoute:
        texte, tours = ecoute["transcription"], [Tour(**t) for t in ecoute["tours"]]
        res["transcription"] = texte
    else:
        texte, tours = transcription(scenario), deroule(scenario)
    llm.client._ask_claude = ask_espion
    jeton = langue_courante.set(langue)
    try:
        with SessionLocal() as db:
            c = _preparer(db, scenario)
            patient = c.patient
            numero, plafond, sans_notes = 0, None, 0
            for tour in tours:
                c.transcription = texte[:tour.longueur]
                db.commit()
                if not tour.appel:
                    continue
                numero += 1
                avant = len(c.flux.notes or [])
                if avant >= notes.NOTES_MAX:  # the server no longer calls Claude: nothing new for the doctor any more
                    plafond, sans_notes = plafond or (numero, tour.seconde), sans_notes + 1
                    continue
                if notes.mettre_a_jour(db, c, langue):
                    res["lu"] = tour.dit
                    nouveaux = (c.flux.notes or [])[avant:]
                    res["notes"] += [{**n, "appel": numero} for n in nouveaux]
                    appels[-1]["gardes"] = len(nouveaux)
                else:
                    res["erreurs"].append(f"appel des notes en échec (appel {numero}, {tour.seconde // 60} min "
                                          f"{tour.seconde % 60:02d} s)")
            if plafond:
                res["erreurs"].append(f"plafond de {notes.NOTES_MAX} notes atteint avant l'appel {plafond[0]} "
                                      f"({plafond[1] // 60} min {plafond[1] % 60:02d} s) : plus aucune note pendant "
                                      f"{sans_notes} appel(s), jusqu'à la fin")
            try:  # "Finish": the report on the whole transcript, like the worker
                ex = llm.compte_rendu.extract_from_text(c.transcription, None, langue, llm.dossier_medical(patient))
                remplir_brouillon(c, ex, llm.dossier_medical(patient), langue)
                res["compte_rendu"], res["ordonnance"], res["alertes"] = c.compte_rendu, c.ordonnance, c.warnings
            except Exception as e:
                res["erreurs"].append(f"compte-rendu en échec : {type(e).__name__} {e}")
            res["coupe"] = any(a["type"] == "compte-rendu" and a.get("stop") == "max_tokens" for a in appels)
    finally:
        llm.client._ask_claude = ask_original
        langue_courante.reset(jeton)
    try:
        res["juge"], appels_juge = juger(scenario, res["notes"], res["compte_rendu"], res["ordonnance"],
                                         juge or get_settings().anthropic_model, res.get("transcription"))
        appels += appels_juge
    except Exception as e:
        res["erreurs"].append(f"juge en échec : {type(e).__name__}")
    defauts = verifier(scenario, res)
    sans_juge = [a for a in appels if a["type"] != "juge"]
    return {
        "id": scenario["id"], "ok": not defauts, "defauts": defauts,
        "duree_parole_s": tours[-1].seconde, "appels_notes_prevus": sum(t.appel for t in tours),
        "faits_notes": _couverts(res, attendus_dans_les_notes(scenario, res["lu"]), "notes"),
        "faits_compte_rendu": _couverts(res, [f["id"] for f in scenario["faits"] if f["rapport"]], "compte_rendu"),
        "notes_fideles": [sum(p.get("fidele", False) for p in (res["juge"] or {}).get("points", [])),
                          len(res["notes"])],
        "jetes": sum(a.get("proposes", 0) - a.get("gardes", 0) for a in appels if a["type"] == "notes"
                     and "gardes" in a),
        "cout_usd": _somme(appels), "cout_sans_juge_usd": _somme(sans_juge), "appels": appels,
        "notes": res["notes"], "compte_rendu": res["compte_rendu"], "ordonnance": res["ordonnance"],
        "alertes": res["alertes"], "juge": res["juge"],
        "son": mesurer_son(scenario, ecoute) if ecoute else None,
    }


def _couverts(res: dict, ids: list[str], cle: str) -> list[int]:
    """[faits couverts selon le juge, faits attendus]."""
    verdicts = {v.get("id"): v for v in (res["juge"] or {}).get("faits", [])}
    return [sum(bool(verdicts.get(i, {}).get(cle)) for i in ids), len(ids)]


def _somme(appels: list[dict]) -> float | None:
    couts = [a.get("cout") for a in appels if "erreur" not in a]
    return None if any(c is None for c in couts) else sum(couts)


# ---------- Le vrai son (13.1f1c) ----------

MARGE_S = 0.3  # a line finished within this margin of the transcribed audio is counted as read


def _dit(scenario: dict, fins: list[float], transcrit_s: float) -> int:
    """Characters of the scenario whose line is finished in the audio already transcribed."""
    longueurs = [n for _, n in _fins(scenario)]
    return max((n for fin, n in zip(fins, longueurs, strict=True) if fin <= transcrit_s + MARGE_S), default=0)


def ecouter(scenario: dict, enr: son.Enregistrement, conteneur=son.webm) -> dict:
    """The audio goes through the server's REAL chain, as in the worker: a WebM chunk (or iPhone MP4: `conteneur=son.mp4`)
    every 30 s
    (`flux.recevoir`), then a transcription round (`flux.avancer`: complete Clusters, silences, real Whisper); "Finish"
    with the last chunk; a cut = a new recorder (segment). No call to Claude: the notes are replayed afterwards by `jouer`
    on the same rounds (same calling rule as `deroule`)."""
    decoder, decodes = flux._decoder, [0]

    def compteur(octets):  # decoded audio: minus what is still waiting = transcribed audio
        audio = decoder(octets)
        decodes[0] += len(audio)
        return audio

    tours, secondes, dernier, lu, debut = [], [], None, 0, 0.0
    flux._decoder = compteur
    try:
        with SessionLocal() as db:
            c = _preparer(db, scenario)
            for segment, pcm in enumerate(enr.segments):
                morceaux = son.paquets(*conteneur(pcm), MORCEAU_S)
                duree = len(pcm) / son.TAUX
                for numero, p in enumerate(morceaux):
                    fin = segment == len(enr.segments) - 1 and numero == len(morceaux) - 1
                    recu = min((numero + 1) * MORCEAU_S, duree)
                    flux.recevoir(db, c.flux, segment, numero, p, int((recu - numero * MORCEAU_S) * 1000))
                    c.flux.termine = fin
                    db.commit()
                    t0 = time.perf_counter()
                    termine = flux.avancer(db, c)
                    secondes.append(round(time.perf_counter() - t0, 2))
                    s, n = round(debut + recu), len(c.transcription or "")
                    appel = not fin and n > lu and (dernier is None or s - dernier >= INTERVALLE_NOTES_S)
                    if appel:
                        dernier, lu = s, n
                    transcrit = (decodes[0] - len(flux._depuis_octets(c.flux.audio))) / flux.TAUX
                    dit = len(transcription(scenario)) if fin else _dit(scenario, enr.fins, transcrit)
                    tours.append(Tour(s, n, appel, dit)._asdict())
                debut += duree
            return {"id": scenario["id"], "transcription": c.transcription or "", "tours": tours,
                    "secondes_whisper": secondes, "alertes": list(c.flux.alertes or []), "duree_s": round(debut, 1),
                    "termine": termine}  # everything transcribed after "Finish"
    finally:
        flux._decoder = decoder


def depuis_fichier(scenario: dict, fichier: Path) -> son.Enregistrement:
    """A recording (the fake appointment read by the owner): a single recorder; we do not know when each line ends: the
    estimated time of each one is stretched to the length of the file (approximate)."""
    pcm = son.lire(fichier)
    fins = _fins(scenario)
    r = scenario["repliques"][-1]
    estime = fins[-1][0] + (r[2] if len(r) > 2 else 0)
    return son.Enregistrement([pcm], [t * len(pcm) / son.TAUX / estime for t, _ in fins])


def taux_erreur(dit: str, entendu: str) -> float:
    """Misheard words: words replaced, forgotten or added / words said (without capitals or punctuation)."""
    a, b = _norm(dit).split(), _norm(entendu).split()
    precedente = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        ligne = [i]
        for j, y in enumerate(b, 1):
            ligne.append(min(precedente[j] + 1, ligne[j - 1] + 1, precedente[j - 1] + (x != y)))
        precedente = ligne
    return precedente[-1] / max(len(a), 1)


def _part(texte: str, debut: int, fin: int) -> float:
    lettres = [c for c in texte if c.isalpha()]
    return sum(debut <= ord(c) <= fin for c in lettres) / len(lettres) if lettres else 0.0


def retards(secondes: list[float]) -> list[float]:
    """Delay behind live after each chunk (13.1f1e4): a chunk of `MORCEAU_S` arrives every `MORCEAU_S`, one transcription
    round at a time; delay = from the chunk received to its text written. A slow round delays the next one only by its
    excess; rounds always longer than a chunk make the delay grow for the whole consultation."""
    sortie, retard = [], 0.0
    for t in secondes:
        retard = max(0.0, retard - MORCEAU_S) + t
        sortie.append(round(retard, 1))
    return sortie


def medicaments_de_la_liste(texte: str) -> list[str]:
    """Drugs of the list given to Whisper (`llm.MEDICAMENTS_WHISPER`, all languages, 13.1f1e3) written in this text, whole
    word."""
    norme = f" {_norm(texte)} "
    return sorted({_norm(n) for noms in llm.MEDICAMENTS_WHISPER.values() for n in noms if f" {_norm(n)} " in norme})


def mesurer_son(scenario: dict, ecoute: dict) -> dict:
    """What Whisper did with the audio, without AI: to read BEFORE judging the notes (a Whisper error is not a Claude
    error, but the doctor would see it all the same)."""
    dit, entendu = transcription(scenario), ecoute["transcription"]
    secondes = ecoute["secondes_whisper"]
    alphabets = {lg: [round(_part(dit, *bornes), 3), round(_part(entendu, *bornes), 3)]
                 for lg, bornes in son.ALPHABETS.items() if _part(dit, *bornes) > 0}
    norme = f" {_norm(entendu)} "
    return {
        "faits_entendus": [f["id"] for f in scenario["faits"] if f" {_norm(f['entendu'])} " in norme],
        "faits_total": len(scenario["faits"]),
        # Letters of an alphabet nobody speaks here (Hebrew written in Arabic letters, 13.1f1c).
        "alphabet_etranger": round(sum(_part(entendu, *bornes) for lg, bornes in son.ALPHABETS.items()
                                       if lg not in alphabets), 3),
        "duree_s": ecoute["duree_s"], "mots_mal_entendus": round(taux_erreur(dit, entendu), 3),
        "chiffres_perdus": sorted(nombres(dit) - nombres(entendu)),
        "chiffres_en_trop": sorted(nombres(entendu) - nombres(dit)),
        "medicaments_dits": medicaments_de_la_liste(dit),
        "medicaments_ecrits": sorted(set(medicaments_de_la_liste(dit)) & set(medicaments_de_la_liste(entendu))),
        "medicaments_en_trop": sorted(set(medicaments_de_la_liste(entendu)) - set(medicaments_de_la_liste(dit))),
        "faits_abimes": [f["id"] for f in scenario["faits"]
                         if any(c not in nombres(entendu) for c in f.get("chiffres", []))],
        "alphabets": alphabets, "whisper_s": round(sum(secondes), 1),
        "whisper_tour_max_s": max(secondes, default=0), "temps_reel": max(secondes, default=0) <= MORCEAU_S,
        "retard_max_s": max(retards(secondes), default=0), "retard_fin_s": (retards(secondes) or [0])[-1],
        "alertes": ecoute["alertes"],
    }


@contextmanager
def choisir_whisper(modele: str | None, hebreu: str | None = None):
    """The Whisper models of this run (13.1f1d: comparison; 13.1f1e2: + the one for Hebrew passages, "" = none); reloaded
    before and after, settings put back. Returns (general model, Hebrew model)."""
    s = get_settings()
    avant = s.whisper_model, s.whisper_model_hebreu
    s.whisper_model = modele or avant[0]
    s.whisper_model_hebreu = avant[1] if hebreu is None else hebreu
    llm.transcription._modeles_whisper.clear()
    try:
        yield s.whisper_model, s.whisper_model_hebreu
    finally:
        s.whisper_model, s.whisper_model_hebreu = avant
        llm.transcription._modeles_whisper.clear()


def etiquette_son(modele: str, hebreu: str = "") -> str:
    """Name of a way of transcribing in the comparison: since 13.1f1e1, the model AND the one that recognises the language
    of each passage (earlier listenings, one language per chunk, keep only the model's name); since 13.1f1e2, the one
    for Hebrew passages if there is one."""
    hebreu = f" + hébreu {hebreu}" if hebreu and hebreu != modele else ""
    return f"{modele}{hebreu} + langue {get_settings().whisper_model_langue.split('/')[-1]}"


def memoire_max_mo() -> float:
    """Memory peak of this process, in MB (loaded Whisper models included: 13.1f1e2)."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class Compteurs(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                (nom, ctypes.c_size_t) for nom in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                                                   "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                                                   "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage")]
        c = Compteurs(cb=ctypes.sizeof(Compteurs))
        k32 = ctypes.WinDLL("kernel32")
        k32.GetCurrentProcess.restype = wintypes.HANDLE  # otherwise the 64-bit "handle" is truncated: 0 MB read
        k32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Compteurs), wintypes.DWORD]
        k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(c), c.cb)
        return c.PeakWorkingSetSize / 2 ** 20
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024  # Ko sous Linux


def fichier_son(modele: str) -> Path:
    """The kept listenings of a Whisper model (transcripts, rounds, durations), reread by `comparer`."""
    return HERE / f"ecoute_son_{re.sub(r'[^A-Za-z0-9.-]+', '-', modele)}.json"


def comparer(resultats: list[dict], scenarios=None) -> str:
    """The Whisper models side by side, from their kept listenings ({whisper, ecoutes}); measurements redone here so that
    all are counted the same way. Free: neither Whisper nor Claude."""
    par_id = {s["id"]: s for s in (scenarios or SCENARIOS)}
    lignes = ["# Whisper : comparaison des modèles\n",
              "Même son (voix de synthèse de Windows, paquets WebM de 30 s, vraie chaîne du serveur), sur ce PC. "
              "Mots mal entendus : moyenne pondérée par le nombre de mots dits. Temps réel : ✅ si AUCUN tour n'a "
              "dépassé 30 s (sinon les paquets s'accumulent pendant la consultation).\n",
              "| Modèle | Scénarios | Son | Whisper / durée du son | Tour le plus long | Mots mal entendus | "
              "Retard sur le direct (max · à la fin) | Faits entendus mot pour mot | Chiffres perdus · en trop | "
              "Médicaments de la liste bien écrits · écrits sans être dits | Alphabet jamais parlé |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    tableaux = []
    for r in resultats:
        mesures = [(par_id[e["id"]], mesurer_son(par_id[e["id"]], e)) for e in r["ecoutes"] if e["id"] in par_id]
        mots = [len(_norm(transcription(s)).split()) for s, _ in mesures]
        duree = sum(m["duree_s"] for _, m in mesures)
        tour_max = max((m["whisper_tour_max_s"] for _, m in mesures), default=0)
        erreur = sum(m["mots_mal_entendus"] * n for (_, m), n in zip(mesures, mots, strict=True)) / max(sum(mots), 1)
        etrangers = [s["id"] for s, m in mesures if m["alphabet_etranger"] > 0]
        lignes.append(
            f"| {r['whisper']} | {len(mesures)} | {duree / 60:.0f} min | "
            f"{sum(m['whisper_s'] for _, m in mesures) / max(duree, 1):.2f} | "
            f"{tour_max:.0f} s {'✅' if tour_max <= MORCEAU_S else '❌'} | {_pourcent(erreur)} | "
            f"{max((m['retard_max_s'] for _, m in mesures), default=0):.0f} s · "
            f"{max((m['retard_fin_s'] for _, m in mesures), default=0):.0f} s | "
            f"{sum(len(m['faits_entendus']) for _, m in mesures)}/{sum(m['faits_total'] for _, m in mesures)} | "
            f"{sum(len(m['chiffres_perdus']) for _, m in mesures)} · {sum(len(m['chiffres_en_trop']) for _, m in mesures)} | "
            f"{sum(len(m['medicaments_ecrits']) for _, m in mesures)}/{sum(len(m['medicaments_dits']) for _, m in mesures)}"
            f" · {sum(len(m['medicaments_en_trop']) for _, m in mesures)} | "
            f"{', '.join(etrangers) or 'aucun'} |")
        tableaux.append((r["whisper"], {s["id"]: m for s, m in mesures}))
    ids = list(dict.fromkeys(i for _, t in tableaux for i in t))
    lignes += ["", "Mots mal entendus, scénario par scénario (et le tour le plus long) :", "",
               f"| Modèle | {' | '.join(ids)} |", f"|---|{'---|' * len(ids)}"]
    for nom, t in tableaux:
        cases = [f"{_pourcent(t[i]['mots_mal_entendus'])} · {t[i]['whisper_tour_max_s']:.0f} s" if i in t else "—"
                 for i in ids]
        lignes.append(f"| {nom} | {' | '.join(cases)} |")
    return "\n".join(lignes)


def run(repeat: int = 1, scenarios=None, juge: str | None = None, modele: str | None = None,
        effort: str | None = None, ecoutes: dict | None = None) -> dict:
    """`ecoutes`: {scenario id: result of `ecouter`} to replay with the real audio."""
    with _reglages(modele, effort) as s:
        juge = juge or s.anthropic_model
        details = [jouer(sc, juge, (ecoutes or {}).get(sc["id"]))
                   for _ in range(repeat) for sc in (scenarios or SCENARIOS)]
        modeles = {"notes": s.notes_model, "compte_rendu": s.anthropic_model, "juge": juge, "effort_notes": s.notes_effort}
    n = max(len(details), 1)
    tous = [a for d in details for a in d["appels"]]
    notes_appels = [a for a in tous if a["type"] == "notes" and "erreur" not in a]
    heures = sum(d["duree_parole_s"] for d in details) / 3600
    cout_notes = _somme(notes_appels)
    resume = {
        "scenarios": len(details), "taux_reussite": sum(d["ok"] for d in details) / n,
        "faits_notes": [sum(d["faits_notes"][0] for d in details), sum(d["faits_notes"][1] for d in details)],
        "faits_compte_rendu": [sum(d["faits_compte_rendu"][0] for d in details),
                               sum(d["faits_compte_rendu"][1] for d in details)],
        "notes_fideles": [sum(d["notes_fideles"][0] for d in details), sum(d["notes_fideles"][1] for d in details)],
        "jetes": sum(d["jetes"] for d in details), "heures_de_parole": heures,
        "cout_total_usd": _somme(tous), "cout_sans_juge_usd": _somme([a for a in tous if a["type"] != "juge"]),
        "cout_notes_par_heure_usd": None if cout_notes is None or not heures else cout_notes / heures,
        "cache_lu_notes": sum(a["cache_lu"] for a in notes_appels),
        "entree_notes": sum(a["entree"] + a["cache_ecrit"] + a["cache_lu"] for a in notes_appels),
        "secondes_notes_max": max((a["secondes"] for a in notes_appels), default=0),
        "secondes_compte_rendu_max": max((a["secondes"] for a in tous if a["type"] == "compte-rendu"), default=0),
    }
    return {"modeles": modeles, "resume": resume, "details": details}


def _pct(paire: list[int]) -> str:
    return f"{paire[0]}/{paire[1]} ({round(100 * paire[0] / paire[1]) if paire[1] else 100} %)"


def _dollars(x: float | None) -> str:
    return "?" if x is None else f"{x:.3f} $"


def to_markdown(result: dict) -> str:
    r, m = result["resume"], result["modeles"]
    lignes = [f"# Éval de l'écoute en direct\n\nNotes : `{m['notes']}` (effort {m['effort_notes']}) · compte-rendu : "
              f"`{m['compte_rendu']}` · juge : `{m['juge']}` · {r['scenarios']} scénario(s), "
              f"{r['heures_de_parole'] * 60:.0f} min de parole\n",
              "| Scénario | Réussite | Faits dans les notes | Faits dans le compte-rendu | Notes fidèles | Points jetés "
              "| Coût (sans juge) |", "|---|---|---|---|---|---|---|"]
    for d in result["details"]:
        lignes.append(f"| {d['id']} | {'✅' if d['ok'] else '❌'} | {_pct(d['faits_notes'])} | "
                      f"{_pct(d['faits_compte_rendu'])} | {_pct(d['notes_fideles'])} | {d['jetes']} | "
                      f"{_dollars(d['cout_sans_juge_usd'])} |")
    total = [sum(d["ok"] for d in result["details"]), len(result["details"])]
    lignes.append(f"| **Total** | **{_pct(total)}** | {_pct(r['faits_notes'])} | {_pct(r['faits_compte_rendu'])} | "
                  f"{_pct(r['notes_fideles'])} | {r['jetes']} | {_dollars(r['cout_sans_juge_usd'])} |")
    part_cache = r["cache_lu_notes"] / r["entree_notes"] if r["entree_notes"] else 0
    lignes += ["", f"- Coût total (juge compris) : {_dollars(r['cout_total_usd'])} ; notes seules : "
               f"{_dollars(r['cout_notes_par_heure_usd'])} par heure de consultation.",
               f"- Cache des notes : {part_cache:.0%} de l'entrée relue en cache.",
               f"- Durée d'un appel des notes (le plus long) : {r['secondes_notes_max']:.1f} s ; compte-rendu : "
               f"{r['secondes_compte_rendu_max']:.1f} s."]
    for d in result["details"]:
        etat = "aucun défaut" if d["ok"] else f"{len(d['defauts'])} défaut(s)"
        lignes += ["", f"## {d['id']} — {etat}"]
        if d.get("son"):
            lignes.append(f"- Vrai son : {_resume_son(d['son'])} (détail : `evals/ecoute_son_rapport.md`)")
        lignes += [f"- {x}" for x in d["defauts"]]
        if d["juge"]:
            lignes.append("\nDécisions du juge (faits) :")
            lignes += [f"- {v.get('id')} : notes {v.get('notes')} · compte-rendu "
                       f"{'oui' if v.get('compte_rendu') else 'non'} — {v.get('explication', '')}"
                       for v in d["juge"].get("faits", [])]
        lignes.append("\nNotes prises pendant la consultation :")
        lignes += [f"{i}. [{n['categorie']}, appel {n['appel']}] {n['texte']} — « {n['citation']} »"
                   for i, n in enumerate(d["notes"], 1)] or ["(aucune)"]
    return "\n".join(lignes)


def _pourcent(x: float) -> str:
    return f"{round(100 * x)} %"


def _resume_son(m: dict) -> str:
    return (f"Whisper : {_pourcent(m['mots_mal_entendus'])} de mots mal entendus, {len(m['chiffres_perdus'])} "
            f"chiffre(s) perdu(s), {len(m['chiffres_en_trop'])} en trop, {len(m['faits_abimes'])} fait(s) abîmé(s)")


def rapport_son(ecoutes: list[dict]) -> str:
    """What Whisper heard, scenario by scenario (free: no call to Claude)."""
    s = get_settings()
    hebreu = f" (passages en hébreu : `{s.whisper_model_hebreu}`)" if s.whisper_model_hebreu.strip() else ""
    lignes = ["# Vrai son : ce que Whisper a entendu\n",
              "Voix de synthèse de Windows (ou enregistrement) → paquets WebM de 30 s → vraie chaîne du serveur → "
              f"Whisper `{s.whisper_model}`{hebreu}, {s.whisper_cpu_threads or 'défaut :'} cœurs, sur ce PC. "
              f"Aucun appel à Claude. Pic de mémoire du processus : {memoire_max_mo():.0f} Mo.\n",
              "| Scénario | Son | Whisper (total · tour le plus long) | Mots mal entendus | Chiffres perdus | "
              "Chiffres en trop | Faits abîmés | Alertes |", "|---|---|---|---|---|---|---|---|"]
    for e in ecoutes:
        m = e["mesures"]
        lignes.append(f"| {e['id']} | {m['duree_s'] / 60:.1f} min | {m['whisper_s']:.0f} s · "
                      f"{m['whisper_tour_max_s']:.0f} s {'✅' if m['temps_reel'] else '❌'} | "
                      f"{_pourcent(m['mots_mal_entendus'])} | {len(m['chiffres_perdus'])} | "
                      f"{len(m['chiffres_en_trop'])} | {len(m['faits_abimes'])} | {len(m['alertes'])} |")
    lignes += ["", "Temps réel : ✅ si aucun tour de transcription n'a duré plus que les 30 s d'un paquet (sinon les "
               "paquets s'accumulent pendant la consultation). Chiffre perdu : dit, mais pas écrit en chiffres par "
               "Whisper (mal entendu, ou écrit en lettres)."]
    for e in ecoutes:
        m = e["mesures"]
        lignes += ["", f"## {e['id']}",
                   f"- Chiffres perdus : {', '.join(m['chiffres_perdus']) or 'aucun'} ; en trop : "
                   f"{', '.join(m['chiffres_en_trop']) or 'aucun'}",
                   f"- Faits abîmés (un de leurs chiffres manque) : {', '.join(m['faits_abimes']) or 'aucun'}",
                   f"- Médicaments de la liste : {len(m['medicaments_ecrits'])}/{len(m['medicaments_dits'])} bien "
                   f"écrits ; écrits sans avoir été dits : {', '.join(m['medicaments_en_trop']) or 'aucun'}",
                   f"- Retard sur le direct : au plus {m['retard_max_s']:.0f} s, à la fin {m['retard_fin_s']:.0f} s "
                   f"(attente après « Terminer »)"]
        lignes += [f"- Alphabet {lg} : {_pourcent(a)} des lettres dites, {_pourcent(b)} des lettres écrites"
                   for lg, (a, b) in m["alphabets"].items()]
        if m["alertes"]:
            lignes.append(f"- Alertes du serveur : {', '.join(m['alertes'])}")
        lignes += ["", "Transcription de Whisper :", "", f"> {e['transcription']}"]
    return "\n".join(lignes)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--only", nargs="*", help="identifiants des scénarios à rejouer (défaut : tous)")
    ap.add_argument("--modele", help="modèle des notes ET du compte-rendu (défaut : NOTES_MODEL et ANTHROPIC_MODEL)")
    ap.add_argument("--effort", help="effort des notes (défaut : NOTES_EFFORT)")
    ap.add_argument("--juge", help="modèle du juge (défaut : celui du compte-rendu)")
    ap.add_argument("--script", help="affiche le texte d'un scénario à lire à voix haute, sans rien appeler")
    ap.add_argument("--son", action="store_true",
                    help="vrai son : voix de synthèse de Windows → paquets WebM → vrai Whisper (scénarios sans voix "
                         "ignorés)")
    ap.add_argument("--audio", help="fichier son à rejouer (l'enregistrement du propriétaire), pour le seul scénario "
                                    "de --only")
    ap.add_argument("--bruit", type=float, help="bruit de fond ajouté aux voix de synthèse, en dBFS (ex. -45)")
    ap.add_argument("--sans-ia", action="store_true",
                    help="avec --son ou --audio : seulement le son et Whisper, aucun appel à Claude (gratuit)")
    ap.add_argument("--whisper", help="modèle de Whisper de ce passage (défaut : WHISPER_MODEL), ex. "
                                      "ivrit-ai/whisper-large-v3-turbo-ct2")
    ap.add_argument("--whisper-hebreu", help="modèle des passages en hébreu (défaut : WHISPER_MODEL_HEBREU ; \"\" = "
                                             "aucun, le modèle général pour tout)")
    ap.add_argument("--comparer", action="store_true",
                    help="compare les modèles de Whisper déjà passés (evals/ecoute_son_*.json), sans rien appeler")
    args = ap.parse_args()
    choisis = [s for s in SCENARIOS if not args.only or s["id"] in args.only]
    if args.script:
        print(script(next(s for s in SCENARIOS if s["id"] == args.script)))
        raise SystemExit(0)
    if args.comparer:
        resultats = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(HERE.glob("ecoute_son_*.json"))]
        rapport = comparer([r for r in resultats if "whisper" in r])
        (HERE / "ecoute_son_comparaison.md").write_text(rapport, encoding="utf-8")
        print(rapport)
        raise SystemExit(0)
    if get_settings().llm_backend == "stub":
        raise SystemExit("LLM_BACKEND=stub : l'IA est simulée, l'évaluation n'aurait aucun sens. Passez à anthropic.")
    ecoutes = None
    if args.son or args.audio:
        if args.audio and len(choisis) != 1:
            raise SystemExit("--audio : un seul scénario, celui qui a été lu (--only <id>).")
        ecoutes, mesures = {}, []
        with choisir_whisper(args.whisper, args.whisper_hebreu) as (modele_whisper, hebreu):
            for sc in choisis:
                if not args.audio and (raison := son.manque(sc)):
                    print(f"{sc['id']} ignoré : {raison}")
                    continue
                enr = (depuis_fichier(sc, Path(args.audio)) if args.audio
                       else son.enregistrement(sc, PAUSE_S, args.bruit))
                print(f"{sc['id']} : {sum(len(x) for x in enr.segments) / son.TAUX / 60:.1f} min de son → Whisper "
                      f"{modele_whisper}…", flush=True)
                ecoutes[sc["id"]] = ecouter(sc, enr)
                mesures.append({**ecoutes[sc["id"]], "mesures": mesurer_son(sc, ecoutes[sc["id"]])})
            rapport = rapport_son(mesures)
        choisis = [sc for sc in choisis if sc["id"] in ecoutes]
        if not args.audio and args.bruit is None:  # same audio for all models: comparable (--comparer)
            f = fichier_son(etiquette_son(modele_whisper, hebreu))
            gardees = json.loads(f.read_text(encoding="utf-8"))["ecoutes"] if f.exists() else []
            gardees = [e for e in gardees if e["id"] not in ecoutes] + list(ecoutes.values())  # --only: we complete
            f.write_text(json.dumps({"whisper": etiquette_son(modele_whisper, hebreu), "ecoutes": gardees},
                                    ensure_ascii=False, indent=2),
                         encoding="utf-8")
            f.with_suffix(".md").write_text(rapport, encoding="utf-8")
        (HERE / "ecoute_son_rapport.md").write_text(rapport, encoding="utf-8")
        if args.sans_ia:
            print(rapport)
            raise SystemExit(0)
    res = run(args.repeat, choisis, args.juge, args.modele, args.effort, ecoutes)
    (HERE / "ecoute_results.json").write_text(json.dumps(res, ensure_ascii=False, indent=2, default=str),
                                              encoding="utf-8")
    rapport = to_markdown(res)
    (HERE / "ecoute_rapport.md").write_text(rapport, encoding="utf-8")
    print(rapport)
