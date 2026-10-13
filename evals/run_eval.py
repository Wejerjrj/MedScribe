"""Évalue la qualité de l'extraction sur des consultations SYNTHÉTIQUES (aucune donnée réelle).

Usage (ANTHROPIC_API_KEY dans .env ou l'environnement ; ANTHROPIC_MODEL pour comparer des modèles) :
    python -m evals.run_eval            # 1 passage
    python -m evals.run_eval --repeat 3 # 3 passages (mesure la stabilité)

Chaque passage appelle réellement l'API Claude : cela consomme des crédits (quelques centimes par cas).

Écrit evals/results.json et affiche un tableau Markdown à coller dans le README.
Relancer à chaque changement de prompt (PROMPT_VERSION) ou de modèle, et comparer.
"""

import argparse
import json
import os
from pathlib import Path

from cryptography.fernet import Fernet

# Seule la clé Anthropic est utile ici ; on fournit des valeurs jetables pour le reste de la config.
os.environ.setdefault("SECRET_KEY", "evaluation-only-" + "x" * 32)
os.environ.setdefault("ENCRYPTION_KEY", Fernet.generate_key().decode())

from app import llm  # noqa: E402
from app.config import get_settings  # noqa: E402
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
    return {"prompt_version": llm.PROMPT_VERSION, "model": get_settings().anthropic_model,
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
    if get_settings().llm_backend == "stub":
        raise SystemExit("LLM_BACKEND=stub : l'IA est simulée, l'évaluation n'aurait aucun sens. Passez à anthropic.")
    res = run(args.repeat)
    (HERE / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(to_markdown(res))
