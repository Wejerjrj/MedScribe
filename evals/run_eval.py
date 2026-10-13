"""Évalue la qualité de l'extraction sur des consultations SYNTHÉTIQUES (aucune donnée réelle).

Usage :
    GEMINI_API_KEY=... python -m evals.run_eval            # 1 passage
    GEMINI_API_KEY=... python -m evals.run_eval --repeat 3 # 3 passages (mesure la stabilité)

Écrit evals/results.json et affiche un tableau Markdown à coller dans le README.
Relancer à chaque changement de prompt (PROMPT_VERSION) ou de modèle, et comparer.
"""

import argparse
import json
import os
from pathlib import Path

from cryptography.fernet import Fernet

# Seule la clé Gemini est utile ici ; on fournit des valeurs jetables pour le reste de la config.
os.environ.setdefault("SECRET_KEY", "evaluation-only-" + "x" * 32)
os.environ.setdefault("ENCRYPTION_KEY", Fernet.generate_key().decode())

from app import llm  # noqa: E402
from evals.scoring import score_case, summarize  # noqa: E402

HERE = Path(__file__).parent


def run(repeat: int = 1, extractor=None) -> dict:
    extractor = extractor or llm.extract_from_text
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    scores, failures = [], 0
    for _ in range(repeat):
        for case in cases:
            try:
                scores.append(score_case(case, extractor(case["transcription"])))
            except llm.LLMError:
                failures += 1
    return {"prompt_version": llm.PROMPT_VERSION, "model": os.getenv("GEMINI_MODEL", "défaut"),
            "summary": summarize(scores, failures), "cases": [s.as_dict() for s in scores]}


def to_markdown(result: dict) -> str:
    s = result["summary"]
    rows = [
        f"| Taux de cas réussis | {s['pass_rate']:.0%} |",
        f"| Rappel médicaments | {s['med_recall']:.0%} |",
        f"| Rappel symptômes | {s['symptom_recall']:.0%} |",
        f"| Rappel examens | {s['exam_recall']:.0%} |",
        f"| Médicaments interdits (inventés / patient) | {s['forbidden_meds_total']} |",
        f"| Médicaments absents de la transcription | {s['hallucinated_meds_total']} |",
        f"| Symptômes niés listés à tort | {s['forbidden_symptoms_total']} |",
        f"| Sorties invalides | {s['invalid_outputs']} |",
    ]
    return (f"Modèle `{result['model']}` · prompt `{result['prompt_version']}` · {s['cases']} exécutions\n\n"
            "| Métrique | Résultat |\n|---|---|\n" + "\n".join(rows))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeat", type=int, default=1)
    args = ap.parse_args()
    res = run(args.repeat)
    (HERE / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(to_markdown(res))
