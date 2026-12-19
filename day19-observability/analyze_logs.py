"""Reads the local execution logs (logs/*.jsonl) and writes a latency / token / cost / failure report.
This is the same data Langfuse shows in its dashboard, so the numbers can be checked without it.

    python analyze_logs.py            # latest log per scenario
    python analyze_logs.py --all      # every log file

Writes sample_outputs/observability_report.md. Only standard library.
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOG_DIR = HERE / "logs"
OUT = HERE / "sample_outputs" / "observability_report.md"
STAGES = ["requirement_analyst", "knowledge_retriever", "solution_designer"]


def load_runs(all_files):
    files = sorted(LOG_DIR.glob("*.jsonl"))
    runs = {}
    for f in files:  # sorted by timestamp, so later files replace earlier ones of the same scenario
        records = [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]
        if records:
            key = f.stem if all_files else records[0]["run"]
            runs[key] = records
    return runs


def percentile(values, p):
    values = sorted(values)
    if not values:
        return 0
    index = min(len(values) - 1, round(p / 100 * (len(values) - 1)))
    return values[index]


def main():
    runs = load_runs("--all" in sys.argv)
    if not runs:
        sys.exit("No logs yet. Run python run_samples.py first.")

    run_rows, failures = [], []
    by_name = defaultdict(lambda: {"ms": [], "in": 0, "out": 0, "cost": 0.0, "fail": 0})
    stage_time = defaultdict(int)
    total_stage_time = 0

    for run, records in runs.items():
        root = next((r for r in records if r["name"] == "solution_workflow"), {})
        gens = [r for r in records if r["type"] == "generation"]
        scores = {r["name"][6:]: r["value"] for r in records if r["type"] == "score"}
        steps = [r for r in records if r["type"] not in ("score",) and r["name"] != "solution_workflow"]
        slowest = max(steps, key=lambda r: r.get("duration_ms", 0), default={})
        tokens_in = sum(r.get("input_tokens", 0) for r in gens)
        tokens_out = sum(r.get("output_tokens", 0) for r in gens)
        cost = sum(r.get("cost_usd", 0.0) for r in gens)
        run_rows.append(
            f"| {run} | {root.get('metadata', {}).get('status', '?')} | {root.get('duration_ms', 0) / 1000:.1f} | "
            f"{len(gens)} | {tokens_in} / {tokens_out} | ${cost:.5f} | "
            f"{slowest.get('name', '-')} ({slowest.get('duration_ms', 0) / 1000:.1f}s) | "
            f"{scores.get('retrieval_coverage', '-')} | {sum(r['status'] not in ('ok',) for r in steps)} |")

        for r in steps:
            stats = by_name[r["name"]]
            stats["ms"].append(r.get("duration_ms", 0))
            stats["in"] += r.get("input_tokens", 0)
            stats["out"] += r.get("output_tokens", 0)
            stats["cost"] += r.get("cost_usd", 0.0)
            if r["status"] != "ok":
                stats["fail"] += 1
                failures.append(f"| {run} | {r['name']} | {r['status']} | {r.get('error', '')[:120]} |")
            if r["name"] in STAGES:
                stage_time[r["name"]] += r.get("duration_ms", 0)
                total_stage_time += r.get("duration_ms", 0)

    step_rows = []
    for name, s in sorted(by_name.items(), key=lambda kv: -sum(kv[1]["ms"])):
        avg = sum(s["ms"]) / len(s["ms"])
        step_rows.append(f"| {name} | {len(s['ms'])} | {avg / 1000:.2f} | {percentile(s['ms'], 95) / 1000:.2f} | "
                         f"{max(s['ms']) / 1000:.2f} | {s['in']} / {s['out']} | ${s['cost']:.5f} | {s['fail']} |")

    share_rows = [f"| {st} | {stage_time[st] / 1000:.1f} | {100 * stage_time[st] / total_stage_time:.0f}% |"
                  for st in STAGES if total_stage_time]

    # a few facts pulled out automatically; the interpretation goes in OBSERVABILITY.md
    gen_stats = {n: s for n, s in by_name.items() if n.endswith(".llm")}
    facts = []
    if share_rows:
        top = max(STAGES, key=lambda st: stage_time[st])
        facts.append(f"Most stage time is spent in `{top}` ({100 * stage_time[top] / total_stage_time:.0f}%).")
    if gen_stats:
        priciest = max(gen_stats, key=lambda n: gen_stats[n]["cost"])
        biggest = max(gen_stats, key=lambda n: gen_stats[n]["in"] / len(gen_stats[n]["ms"]))
        facts.append(f"Highest LLM cost: `{priciest}`. Largest prompts on average: `{biggest}` "
                     f"({gen_stats[biggest]['in'] / len(gen_stats[biggest]['ms']):.0f} input tokens per call).")
    if failures:
        facts.append(f"{len(failures)} steps ended with an error or warning across {len(runs)} runs.")

    lines = [
        "# Observability report (from logs/)", "",
        f"Runs analysed: {len(runs)}", "",
        "## Per run", "",
        "| Run | Status | Total (s) | LLM calls | Tokens in / out | Est. cost | Slowest step | Retrieval coverage | Failed / warned steps |",
        "|---|---|---|---|---|---|---|---|---|", *run_rows, "",
        "## Per step (all runs)", "",
        "| Step | Count | Avg (s) | p95 (s) | Max (s) | Tokens in / out | Est. cost | Errors / warnings |",
        "|---|---|---|---|---|---|---|---|", *step_rows, "",
        "## Time per stage", "",
        "| Stage | Total (s) | Share |", "|---|---|---|", *share_rows, "",
        "## Failures and warnings", "",
        "| Run | Step | Status | Message |", "|---|---|---|---|", *(failures or ["| - | - | - | none |"]), "",
        "## Quick facts", "", *[f"- {f}" for f in facts], "",
        "Costs are estimates from `PRICES_PER_M` in tracing.py.",
    ]
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
