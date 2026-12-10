"""Answer quality evaluation with RAGAS (LLM-as-a-judge), as shown in the video.

1. run every golden question through the pipeline -> response + retrieved contexts
2. build a RAGAS EvaluationDataset (user_input, retrieved_contexts, response, reference)
3. score: context precision, context recall, faithfulness, response relevancy, factual correctness

Usage:
    python eval_ragas.py                 # baseline
    python eval_ragas.py --config rerank
"""
import argparse
import json
from pathlib import Path

from ragas import EvaluationDataset, RunConfig, evaluate
from ragas.embeddings import LangchainEmbeddingsWrapper
from ragas.llms import LangchainLLMWrapper
from ragas.metrics import (
    FactualCorrectness,
    Faithfulness,
    LLMContextPrecisionWithReference,
    LLMContextRecall,
    ResponseRelevancy,
)

from rag_pipeline import CONFIGS, RagPipeline, get_embeddings, get_llm

GOLDEN = json.loads(Path("golden_dataset.json").read_text(encoding="utf-8"))
OUT = Path("results")
INPUT_COLUMNS = {"id", "type", "user_input", "retrieved_contexts", "response", "reference"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="baseline", choices=CONFIGS)
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)

    llm = get_llm()
    embeddings = get_embeddings()
    pipeline = RagPipeline(**CONFIGS[args.config], embeddings=embeddings, llm=llm)

    # 1. generate responses - the pipeline only sees the question, never the reference
    samples, answers = [], []
    for item in GOLDEN:
        print(f"Q{item['id']}: {item['question']}")
        chunks = pipeline.retrieve(item["question"])
        response = pipeline.answer(item["question"], chunks)
        samples.append({
            "user_input": item["question"],
            "retrieved_contexts": [c["text"] for c in chunks],
            "response": response,
            "reference": item["reference"],
        })
        answers.append({**item, "response": response, "retrieved_pages": [c["page"] for c in chunks]})

    (OUT / f"answers_{args.config}.json").write_text(json.dumps(answers, indent=2), encoding="utf-8")

    # 2 + 3. evaluate
    dataset = EvaluationDataset.from_list(samples)
    result = evaluate(
        dataset=dataset,
        metrics=[
            LLMContextPrecisionWithReference(),
            LLMContextRecall(),
            Faithfulness(),
            ResponseRelevancy(),
            FactualCorrectness(),
        ],
        llm=LangchainLLMWrapper(llm),
        embeddings=LangchainEmbeddingsWrapper(embeddings),
        run_config=RunConfig(max_workers=2, timeout=180),  # keeps free-tier rate limits happy
    )
    print(result)

    df = result.to_pandas()
    df.insert(0, "id", [g["id"] for g in GOLDEN])
    df.insert(1, "type", [g["type"] for g in GOLDEN])
    df.to_csv(OUT / f"ragas_{args.config}.csv", index=False)
    write_report(args.config, df, answers)
    print(f"Saved results/ragas_{args.config}.csv and results/ragas_{args.config}.md")


def write_report(config, df, answers):
    cols = [c for c in df.columns if c not in INPUT_COLUMNS]  # metric names differ a bit between ragas versions
    lines = [f"# RAGAS evaluation - {config}\n", f"Settings: {CONFIGS[config]}\n",
             "## Averages\n", "| Metric | Score |", "|---|---|"]
    for c in cols:
        lines.append(f"| {c} | {df[c].mean():.3f} |")

    lines += ["\n## Per question\n",
              "| # | Type | " + " | ".join(cols) + " |",
              "|---|---|" + "---|" * len(cols)]
    for _, row in df.iterrows():
        scores = " | ".join("n/a" if row[c] != row[c] else f"{row[c]:.2f}" for c in cols)  # NaN check
        lines.append(f"| {row['id']} | {row['type']} | {scores} |")

    lines.append("\n## Answers (for manual review)\n")
    for a in answers:
        lines += [f"**Q{a['id']}. {a['question']}**  ",
                  f"Expected: {a['reference']}  ",
                  f"Got: {a['response']}  ",
                  f"Pages retrieved: {a['retrieved_pages']} (expected {a['pages'] or 'none'})\n"]

    (OUT / f"ragas_{config}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
