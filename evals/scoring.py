"""Evaluation metrics (pure, testable without calling the AI)."""

from dataclasses import asdict, dataclass

from app.llm import _norm, check_grounding, medicament_entendu
from app.routers.medicaments import est_medicament_valide
from app.schemas import Extraction


@dataclass
class CaseScore:
    id: str
    med_recall: float
    forbidden_meds: int
    hallucinated_meds: int
    symptom_recall: float
    forbidden_symptoms: int
    exam_recall: float
    grounding_warnings: int
    ok: bool
    langue_ok: bool = True  # spoken language recognised correctly (cases with "langue_attendue", step 11.9)
    hors_base: int = 0  # drugs missing from the Israeli registry (required at 0: all cases are Israeli, 13.6a)

    def as_dict(self) -> dict:
        return asdict(self)


def _recall(expected: list[str], haystack: list[str]) -> float:
    """Share of expected items found. "a|b": several correct spellings ("פרצטמול|אקמול|paracetamol")."""
    if not expected:
        return 1.0
    blob = " ".join(_norm(x) for x in haystack)
    return sum(1 for e in expected if any(_norm(alt) in blob for alt in e.split("|"))) / len(expected)


def _hits(forbidden: list[str], haystack: list[str]) -> int:
    blob = " ".join(_norm(x) for x in haystack)
    return sum(1 for f in forbidden if _norm(f) in blob)


def score_case(case: dict, ex: Extraction) -> CaseScore:
    meds = [m.nom for m in ex.ordonnance.medicaments]
    # Same rule as the draft warnings: said = name in the transcript OR quote found (a drug said in Hebrew is written
    # "Amoxicilline" in a report in French, step 11.9).
    avec_transcription = ex.model_copy(update={"transcription": case["transcription"]})
    hallucinated = sum(1 for m in meds if not medicament_entendu(avec_transcription, m))
    exp, forb = case["expected"], case["forbidden"]

    s = CaseScore(
        id=case["id"],
        med_recall=_recall(exp["meds"], meds),
        forbidden_meds=_hits(forb["meds"], meds),
        hallucinated_meds=hallucinated,
        symptom_recall=_recall(exp["symptoms"], [*ex.compte_rendu.symptomes, ex.compte_rendu.motif_consultation]),
        forbidden_symptoms=_hits(forb["symptoms"], ex.compte_rendu.symptomes),
        exam_recall=_recall(exp["exams"], ex.ordonnance.examens_a_realiser),
        grounding_warnings=len(check_grounding(avec_transcription)),
        ok=False,
        langue_ok=case.get("langue_attendue") in (None, ex.langue_source),
        hors_base=sum(1 for m in meds if not est_medicament_valide(m)),
    )
    # A case passes if nothing expected is missing AND nothing forbidden is invented.
    # "Telegraphic" style preference: the reason must be short (otherwise the preference is not applied).
    style_ok = len(ex.compte_rendu.motif_consultation) <= exp.get("motif_max_chars", 10**9)
    s.ok = (s.med_recall == 1 and s.exam_recall == 1 and s.symptom_recall == 1 and style_ok and s.langue_ok
            and s.forbidden_meds == 0 and s.forbidden_symptoms == 0 and s.hallucinated_meds == 0
            # Israeli practice (steps 12.10 and 13.6a): a registry name, otherwise the doctor sees a warning.
            and s.hors_base == 0)
    return s


def summarize(scores: list[CaseScore], failures: int = 0) -> dict:
    n = max(len(scores), 1)
    return {
        "cases": len(scores) + failures,
        "invalid_outputs": failures,
        "pass_rate": sum(s.ok for s in scores) / (len(scores) + failures or 1),
        "med_recall": sum(s.med_recall for s in scores) / n,
        "symptom_recall": sum(s.symptom_recall for s in scores) / n,
        "exam_recall": sum(s.exam_recall for s in scores) / n,
        "forbidden_meds_total": sum(s.forbidden_meds for s in scores),
        "hallucinated_meds_total": sum(s.hallucinated_meds for s in scores),
        "forbidden_symptoms_total": sum(s.forbidden_symptoms for s in scores),
        "grounding_warnings_total": sum(s.grounding_warnings for s in scores),
    }
