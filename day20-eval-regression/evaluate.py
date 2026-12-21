"""Run one config over the golden dataset and save the results.

    python evaluate.py                                  # baseline, without RAGAS
    python evaluate.py --config candidate_prompt --ragas
    python evaluate.py --config baseline --ragas --save-baseline
    python evaluate.py --config baseline --ragas --judge openai/gpt-oss-120b   # second judge

Per question: retrieved chunks, answer, retrieval metrics, correctness, groundedness, citations, pass/fail.
With --ragas also: context precision, context recall, faithfulness, response relevancy (LLM as judge).
The judge model comes from --judge or JUDGE_MODEL, and should not be the model being evaluated.
Writes results/<config>.json and results/<config>.md (+ results/<config>_ragas_<judge>.csv with --ragas).
--save-baseline copies the json to baselines/.
"""
import argparse
import json
import os
import shutil
import time
from datetime import datetime
from pathlib import Path

from metrics import answer_scores, passed, retrieval_scores, summarise
from rag_pipeline import CONFIGS, RagPipeline, get_embeddings, get_llm

HERE = Path(__file__).resolve().parent
GOLDEN = json.loads((HERE / "golden_dataset.json").read_text(encoding="utf-8"))
RESULTS, BASELINES = HERE / "results", HERE / "baselines"

# below these averages the metric is marked "needs work" in the report
RAGAS_TARGETS = {"llm_context_precision_with_reference": 0.7, "context_recall": 0.7, "faithfulness": 0.8,
                 "answer_relevancy": 0.8}


def run_ragas(rows, judge, embeddings, csv_path):
    """Same RAGAS setup as day 10 (ragas 0.3 API). Per-question scores also go to a CSV."""
    from ragas import EvaluationDataset, RunConfig, evaluate
    from ragas.embeddings import LangchainEmbeddingsWrapper
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import Faithfulness, LLMContextPrecisionWithReference, LLMContextRecall, ResponseRelevancy

    dataset = EvaluationDataset.from_list([{
        "user_input": r["question"], "retrieved_contexts": [c["text"] for c in r["contexts"]],
        "response": r["answer"], "reference": r["reference"]} for r in rows])
    result = evaluate(dataset=dataset,
                      metrics=[LLMContextPrecisionWithReference(), LLMContextRecall(), Faithfulness(),
                               ResponseRelevancy()],
                      llm=LangchainLLMWrapper(judge), embeddings=LangchainEmbeddingsWrapper(embeddings),
                      run_config=RunConfig(max_workers=2, timeout=180))
    df = result.to_pandas()
    df.insert(0, "id", [r["id"] for r in rows])
    df.to_csv(csv_path, index=False)
    metric_cols = [c for c in df.columns if c not in ("id", "user_input", "retrieved_contexts", "response", "reference")]
    for row, (_, scores) in zip(rows, df.iterrows()):
        row["ragas"] = {c: (None if scores[c] != scores[c] else round(float(scores[c]), 3)) for c in metric_cols}
    return {c: round(float(df[c].mean()), 3) for c in metric_cols}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="baseline", choices=CONFIGS)
    parser.add_argument("--ragas", action="store_true", help="also run RAGAS (many extra LLM calls)")
    parser.add_argument("--judge", default=os.getenv("JUDGE_MODEL"),
                        help="model for the RAGAS judge (default: JUDGE_MODEL, else the pipeline model)")
    parser.add_argument("--save-baseline", action="store_true")
    args = parser.parse_args()

    llm, embeddings = get_llm(), get_embeddings()
    pipeline = RagPipeline(**CONFIGS[args.config], embeddings=embeddings, llm=llm)

    rows = []
    for item in GOLDEN:
        start = time.perf_counter()
        chunks = pipeline.retrieve(item["question"])
        answer = pipeline.answer(item["question"], chunks)
        row = {**item, "contexts": chunks, "answer": answer, "latency_s": round(time.perf_counter() - start, 2),
               **retrieval_scores(item, chunks), **answer_scores(item, answer, chunks)}
        row["passed"] = passed(row)
        rows.append(row)
        print(f"Q{item['id']:>2} {'PASS' if row['passed'] else 'FAIL'}  ground={row['groundedness']:.2f}  "
              f"{item['question'][:60]}")

    summary = summarise(rows)
    RESULTS.mkdir(exist_ok=True)
    judge_name = None
    if args.ragas:
        judge_name = args.judge or getattr(llm, "model_name", None) or getattr(llm, "model", "same")
        if not args.judge:
            print("note: no --judge / JUDGE_MODEL set, the pipeline model is judging its own answers")
        print(f"running RAGAS with judge {judge_name} ...")
        csv_path = RESULTS / f"{args.config}_ragas_{judge_name.replace('/', '-')}.csv"
        summary["ragas"] = run_ragas(rows, get_llm(args.judge) if args.judge else llm, embeddings, csv_path)
        print(f"saved {csv_path.relative_to(HERE)}")

    out = {"config": args.config, "settings": CONFIGS[args.config], "run_at": datetime.now().isoformat(timespec="seconds"),
           "judge": judge_name, "summary": summary, "rows": rows}
    json_path = RESULTS / f"{args.config}.json"
    json_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    (RESULTS / f"{args.config}.md").write_text(to_markdown(out), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"saved {json_path.relative_to(HERE)}")

    if args.save_baseline:
        BASELINES.mkdir(exist_ok=True)
        shutil.copy(json_path, BASELINES / f"{args.config}.json")
        print(f"saved as baseline: baselines/{args.config}.json")


def fmt(value):
    return "-" if value is None else (f"{value:.2f}" if isinstance(value, float) else str(value))


def to_markdown(out):
    s = out["summary"]
    lines = [f"# Evaluation: {out['config']}", "", f"Settings: `{out['settings']}`, run at {out['run_at']}", "",
             "## Summary", "", "| Metric | Value |", "|---|---|"]
    lines += [f"| {k} | {fmt(v)} |" for k, v in s.items() if k != "ragas"]
    if "ragas" in s:
        lines += ["", f"### RAGAS (judge: {out['judge']})", "", "| Metric | Mean | Target | |", "|---|---|---|---|"]
        for k, v in s["ragas"].items():
            target = RAGAS_TARGETS.get(k)
            flag = "needs work" if target and v is not None and v < target else ""
            lines.append(f"| {k} | {fmt(v)} | {fmt(target)} | {flag} |")

    ragas_cols = list(s.get("ragas", {}))
    lines += ["", "## Per question", "",
              "| # | Type | Pass | Correct | Grounded | Cited | Hit | MRR | " + " | ".join(ragas_cols) + " |",
              "|---|---|---|---|---|---|---|---|" + "---|" * len(ragas_cols)]
    for r in out["rows"]:
        ragas = " | ".join(fmt(r.get("ragas", {}).get(c)) for c in ragas_cols)
        lines.append(f"| {r['id']} | {r['type']} | {'yes' if r['passed'] else 'NO'} | {r['correct']} | "
                     f"{fmt(r['groundedness'])} | {r['has_citation']} | {fmt(r['hit'])} | {fmt(r['mrr'])} | {ragas} |")

    lines += ["", "## Failed questions", ""]
    for r in [r for r in out["rows"] if not r["passed"]]:
        lines += [f"**Q{r['id']}. {r['question']}**  ",
                  f"Expected: {r['reference']}  ",
                  f"Got: {r['answer']}  ",
                  f"Pages retrieved: {[c['page'] for c in r['contexts']]} (expected {r['pages'] or 'none'})  "]
        if r["unsupported_claims"]:
            lines.append(f"Unsupported claims: {r['unsupported_claims']}  ")
        if r["invalid_citations"]:
            lines.append(f"Cited pages that were not retrieved: {r['invalid_citations']}  ")
        lines.append("")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
