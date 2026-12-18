"""Run the same requests through the LangGraph team and the CrewAI team and compare.

    python run_compare.py                          # both frameworks, all sample requests
    python run_compare.py --only langgraph         # one framework
    python run_compare.py --samples hr_assistant   # one request

Writes:
    sample_outputs/<framework>_<sample>.md   the consolidated report of each run
    sample_outputs/comparison.md             time, LLM calls, tokens, verdict, coverage per run
"""
import argparse
import time
import traceback
from datetime import datetime
from pathlib import Path

from samples import SAMPLES

OUT_DIR = Path(__file__).resolve().parent / "sample_outputs"


def runners(only):
    found = {}
    if only in (None, "langgraph"):
        from langgraph_team import run_langgraph
        found["langgraph"] = run_langgraph
    if only in (None, "crewai"):
        from crewai_team import run_crewai
        found["crewai"] = run_crewai
    return found


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=["langgraph", "crewai"])
    parser.add_argument("--samples", nargs="*", default=list(SAMPLES), choices=list(SAMPLES))
    parser.add_argument("--pause", type=float, default=5.0, help="seconds between runs (free Groq tier rate limits)")
    args = parser.parse_args()

    OUT_DIR.mkdir(exist_ok=True)
    rows = []
    for sample in args.samples:
        for framework, run in runners(args.only).items():
            print(f"\n===== {framework} / {sample} =====")
            try:
                result = run(SAMPLES[sample])
            except Exception as e:  # keep going, one failed run shouldn't stop the comparison
                traceback.print_exc()
                rows.append([framework, sample, "-", "-", "-", f"failed: {type(e).__name__}", "-", "-", "-"])
                continue
            (OUT_DIR / f"{framework}_{sample}.md").write_text(result["report"], encoding="utf-8")
            meta, review, research = result["meta"], result["review"], result["research"]
            covered = sum(c.covered for c in review.coverage)
            rows.append([framework, sample, f"{meta['seconds']:.1f}", str(meta["llm_calls"]), str(meta["tokens"]),
                         review.verdict, f"{review.score}/10", f"{covered}/{len(review.coverage)}",
                         f"{len(research.findings)} / {len(research.gaps)}"])
            time.sleep(args.pause)

    lines = [
        "# LangGraph vs CrewAI: sample runs",
        "",
        f"Run at {datetime.now():%Y-%m-%d %H:%M}. Same requests, same model, same role and task text (roles.py).",
        "",
        "| Framework | Request | Time (s) | LLM calls | Tokens | Verdict | Score | Covered | Findings / gaps |",
        "|---|---|---|---|---|---|---|---|---|",
        *["| " + " | ".join(r) + " |" for r in rows],
        "",
        "Full reports: `sample_outputs/<framework>_<request>.md`",
    ]
    (OUT_DIR / "comparison.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n" + "\n".join(lines))


if __name__ == "__main__":
    main()
