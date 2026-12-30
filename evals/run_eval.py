"""Evaluates the quality of the extraction on SYNTHETIC consultations (no real data).

Usage (ANTHROPIC_API_KEY in .env or the environment; ANTHROPIC_MODEL to compare models):
    python -m evals.run_eval            # 1 run
    python -m evals.run_eval --repeat 3 # 3 runs (measures stability)

Each run really calls the Claude API: this uses credits (a few cents per case).

Writes evals/results.json and prints a Markdown table to paste into the README.
Run again at every change of prompt (PROMPT_VERSION) or model, and compare.
"""

import argparse
import json
import os
from pathlib import Path

from cryptography.fernet import Fernet

# Only the Anthropic key is useful here; throwaway values are given for the rest of the config.
os.environ.setdefault("SECRET_KEY", "evaluation-only-" + "x" * 32)
os.environ.setdefault("ENCRYPTION_KEY", Fernet.generate_key().decode())

from app import llm
from app.config import get_settings
from evals.scoring import score_case, summarize

HERE = Path(__file__).parent


# Public prices in $ per million tokens (input, output), to estimate the cost of a consultation.
PRIX_PAR_MILLION = {"claude-opus-5-5": (4.0, 20.0), "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50)}


def run(repeat: int = 1, extractor=None, only: list[str] | None = None) -> dict:
    extractor = extractor or llm.compte_rendu.extract_from_text
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    if only:  # rejouer seulement certains cas (moins cher)
        cases = [c for c in cases if c["id"] in only]
    scores, failures, details = [], 0, []
    tokens_in = tokens_out = 0
    for _ in range(repeat):
        for case in cases:
            try:
                # Writing preferences (the form, never the content) and the doctor's language (that of the report, step 11.9;
                # French by default). Drugs: Israeli registry only since 13.5a.
                ex = extractor(case["transcription"], case.get("preferences"), case.get("langue", "fr"))
            except llm.LLMError as e:
                failures += 1
                details.append({"id": case["id"], "erreur": str(e)})
                continue
            s = score_case(case, ex)
            scores.append(s)
            usage = getattr(ex, "_usage", None) or {}
            tokens_in += usage.get("input_tokens", 0)
            tokens_out += usage.get("output_tokens", 0)
            # What the AI really wrote and what the doctor would see in the margin: to understand a failure without having to
            # run (and pay for) the evaluation again.
            details.append({"id": case["id"], "ok": s.ok, "sortie": ex.model_dump(exclude={"transcription"}),
                            "alertes": llm.check_grounding(ex), "tokens": usage})

    model = get_settings().anthropic_model
    n = max(len(scores), 1)
    tokens = {"entree_total": tokens_in, "sortie_total": tokens_out,
              "entree_par_consultation": tokens_in / n, "sortie_par_consultation": tokens_out / n}
    if model in PRIX_PAR_MILLION and tokens_in:
        prix_in, prix_out = PRIX_PAR_MILLION[model]
        tokens["cout_estime_par_consultation_usd"] = (tokens_in * prix_in + tokens_out * prix_out) / 1e6 / n
    return {"prompt_version": llm.PROMPT_VERSION, "model": model, "summary": summarize(scores, failures),
            "tokens": tokens, "cases": [s.as_dict() for s in scores], "details": details}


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
        f"| Alertes affichées au médecin (total) | {s['grounding_warnings_total']} |",
    ]
    t = result.get("tokens") or {}
    if t.get("entree_total"):
        rows.append(f"| Tokens par consultation (entrée / sortie, réflexion incluse) | "
                    f"{t['entree_par_consultation']:.0f} / {t['sortie_par_consultation']:.0f} |")
    if "cout_estime_par_consultation_usd" in t:
        rows.append(f"| Coût estimé par consultation (extraction seule) | {t['cout_estime_par_consultation_usd']:.3f} $ |")
    return (f"Modèle `{result['model']}` · prompt `{result['prompt_version']}` · {s['cases']} exécutions\n\n"
            "| Métrique | Résultat |\n|---|---|\n" + "\n".join(rows))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--only", nargs="*", help="identifiants des cas à rejouer (défaut : tous)")
    args = ap.parse_args()
    if get_settings().llm_backend == "stub":
        raise SystemExit("LLM_BACKEND=stub : l'IA est simulée, l'évaluation n'aurait aucun sens. Passez à anthropic.")
    res = run(args.repeat, only=args.only)
    (HERE / "results.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(to_markdown(res))
