"""Compare a candidate run against the saved baseline.

    python regression.py candidate_prompt              # results/candidate_prompt.json vs baselines/baseline.json
    python regression.py candidate_retrieval --baseline baseline

A metric regresses if it drops more than its tolerance. A question regresses if it passed in the
baseline and fails now. Writes results/regression_<candidate>.md and exits with code 1 on a
regression, so it can run in CI.
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# how much a metric may drop before it counts as a regression (LLM answers vary a little run to run)
TOLERANCE = {
    "pass_rate": 0.05, "answer_correct": 0.05, "groundedness": 0.05, "citation_rate": 0.10,
    "refusal_ok": 0.0, "retrieval_hit_rate": 0.0, "retrieval_mrr": 0.05,
    "retrieval_precision": 0.05, "retrieval_recall": 0.05,
    # RAGAS
    "llm_context_precision_with_reference": 0.05, "context_recall": 0.05, "faithfulness": 0.05,
    "answer_relevancy": 0.05,
}
LOWER_IS_BETTER = {"false_refusals"}


def compare(baseline, candidate):
    """Returns (metric rows, question changes, regressed?)."""
    metrics = []
    b_sum = {**baseline["summary"], **baseline["summary"].get("ragas", {})}
    c_sum = {**candidate["summary"], **candidate["summary"].get("ragas", {})}
    for name, b in b_sum.items():
        c = c_sum.get(name)
        if not isinstance(b, (int, float)) or not isinstance(c, (int, float)) or name == "questions":
            continue
        delta = round(c - b, 3)
        if name in LOWER_IS_BETTER:
            bad = c > b
        else:
            bad = delta < -TOLERANCE.get(name, 0.05)
        metrics.append({"metric": name, "baseline": b, "candidate": c, "delta": delta, "regressed": bad})

    b_rows = {r["id"]: r for r in baseline["rows"]}
    changes = []
    for r in candidate["rows"]:
        before = b_rows.get(r["id"])
        if before and before["passed"] != r["passed"]:
            changes.append({"id": r["id"], "question": r["question"],
                            "change": "fixed" if r["passed"] else "broke",
                            "baseline_answer": before["answer"], "candidate_answer": r["answer"],
                            "groundedness": (before["groundedness"], r["groundedness"])})
    regressed = any(m["regressed"] for m in metrics) or any(c["change"] == "broke" for c in changes)
    return metrics, changes, regressed


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("candidate")
    parser.add_argument("--baseline", default="baseline")
    args = parser.parse_args()

    base_file = HERE / "baselines" / f"{args.baseline}.json"
    cand_file = HERE / "results" / f"{args.candidate}.json"
    for f in (base_file, cand_file):
        if not f.exists():
            sys.exit(f"missing {f.relative_to(HERE)}: run evaluate.py first (with --save-baseline for the baseline)")
    baseline = json.loads(base_file.read_text(encoding="utf-8"))
    candidate = json.loads(cand_file.read_text(encoding="utf-8"))

    metrics, changes, regressed = compare(baseline, candidate)
    lines = [f"# Regression: {args.candidate} vs {args.baseline}", "",
             f"Baseline settings: `{baseline['settings']}` ({baseline['run_at']})  ",
             f"Candidate settings: `{candidate['settings']}` ({candidate['run_at']})", "",
             f"**Result: {'REGRESSION' if regressed else 'no regression'}**", ""]
    b_judge, c_judge = baseline.get("judge"), candidate.get("judge")
    if b_judge and c_judge and b_judge != c_judge:
        lines += [f"Note: RAGAS judges differ ({b_judge} vs {c_judge}), "
                  "so the RAGAS deltas are not a fair comparison.", ""]
    lines += ["| Metric | Baseline | Candidate | Delta | |", "|---|---|---|---|---|"]
    lines += [f"| {m['metric']} | {m['baseline']} | {m['candidate']} | {m['delta']:+} | "
              f"{'REGRESSED' if m['regressed'] else ''} |" for m in metrics]
    lines += ["", "## Questions that changed", ""]
    if not changes:
        lines.append("None.")
    for c in changes:
        lines += [f"**Q{c['id']} {c['change'].upper()}**: {c['question']}  ",
                  f"Baseline: {c['baseline_answer']}  ",
                  f"Candidate: {c['candidate_answer']}  ",
                  f"Groundedness: {c['groundedness'][0]} -> {c['groundedness'][1]}", ""]
    out = HERE / "results" / f"regression_{args.candidate}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    sys.exit(1 if regressed else 0)


if __name__ == "__main__":
    main()
