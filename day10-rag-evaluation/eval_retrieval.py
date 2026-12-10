"""Retrieval evaluation against the golden dataset - no LLM and no API key needed.

For every question and every config in CONFIGS:
  - a retrieved chunk counts as relevant if it contains at least one key fact
  - context precision : relevant chunks / k, weighted by rank (average precision, like RAGAS)
  - context recall    : key facts found anywhere in the retrieved context / all key facts
  - hit rate          : at least one relevant chunk retrieved
  - MRR               : 1 / rank of the first relevant chunk
  - page accuracy     : top chunk comes from an expected page

Writes results/retrieval_report.md and results/retrieval_results.json.
"""
import json
import re
from pathlib import Path

from rag_pipeline import CONFIGS, RagPipeline, get_embeddings

GOLDEN = json.loads(Path("golden_dataset.json").read_text(encoding="utf-8"))
OUT = Path("results")


def norm(text):
    return re.sub(r"\s+", " ", text).lower()


def score_question(item, chunks):
    facts = [norm(f) for f in item["key_facts"]]
    relevant = [any(f in norm(c["text"]) for f in facts) for c in chunks]

    # rank-aware precision: mean of precision@i at each relevant position
    hits, precisions = 0, []
    for i, rel in enumerate(relevant, start=1):
        if rel:
            hits += 1
            precisions.append(hits / i)
    precision = sum(precisions) / len(precisions) if precisions else 0.0

    all_context = norm(" ".join(c["text"] for c in chunks))
    recall = sum(f in all_context for f in facts) / len(facts)
    first = next((i for i, rel in enumerate(relevant, start=1) if rel), None)

    return {
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "hit": int(first is not None),
        "mrr": round(1 / first, 3) if first else 0.0,
        "page_ok": int(bool(chunks) and chunks[0]["page"] in item["pages"]),
        "retrieved_pages": [c["page"] for c in chunks],
        "relevant": relevant,
    }


def mean(values):
    return round(sum(values) / len(values), 3) if values else 0.0


def main():
    OUT.mkdir(exist_ok=True)
    embeddings = get_embeddings()
    scored_items = [g for g in GOLDEN if g["key_facts"]]  # out-of-scope questions have nothing to retrieve
    results, summary = {}, {}

    for name, cfg in CONFIGS.items():
        print(f"Evaluating retrieval: {name} {cfg}")
        pipeline = RagPipeline(**cfg, embeddings=embeddings)
        rows = []
        for item in scored_items:
            chunks = pipeline.retrieve(item["question"])
            rows.append({"id": item["id"], "type": item["type"], "question": item["question"],
                         **score_question(item, chunks), "chunks": chunks})
        results[name] = rows
        summary[name] = {
            "chunks_in_store": len(pipeline.chunks),
            **{m: mean([r[m] for r in rows]) for m in ("precision", "recall", "hit", "mrr", "page_ok")},
        }

    (OUT / "retrieval_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    write_report(results, summary)

    for name, s in summary.items():
        print(f"{name:13} precision={s['precision']}  recall={s['recall']}  hit={s['hit']}  mrr={s['mrr']}")
    print("Saved results/retrieval_report.md")


def write_report(results, summary):
    lines = ["# Retrieval evaluation\n",
             f"Golden questions scored: {len(next(iter(results.values())))} "
             "(the out-of-scope question is skipped, there is nothing to retrieve)\n",
             "## Summary\n",
             "| Config | Settings | Chunks | Precision | Recall | Hit rate | MRR | Top page correct |",
             "|---|---|---|---|---|---|---|---|"]
    for name, s in summary.items():
        cfg = CONFIGS[name]
        settings = f"size {cfg['chunk_size']}/{cfg['chunk_overlap']}, k={cfg['k']}" + (
            f", rerank top {cfg['fetch_k']}" if cfg.get("rerank") else "")
        lines.append(f"| {name} | {settings} | {s['chunks_in_store']} | {s['precision']} | {s['recall']} "
                     f"| {s['hit']} | {s['mrr']} | {s['page_ok']} |")

    lines.append("\n## Weak questions (recall < 1 or precision < 0.5)\n")
    for name, rows in results.items():
        weak = [r for r in rows if r["recall"] < 1 or r["precision"] < 0.5]
        lines.append(f"**{name}**: " + (", ".join(f"Q{r['id']} ({r['type']})" for r in weak) or "none"))
        lines.append("")

    for name, rows in results.items():
        lines += [f"\n## Per question - {name}\n",
                  "| # | Type | Question | Pages retrieved | Relevant | Precision | Recall |",
                  "|---|---|---|---|---|---|---|"]
        for r in rows:
            rel = "".join("Y" if x else "-" for x in r["relevant"])
            lines.append(f"| {r['id']} | {r['type']} | {r['question']} | {r['retrieved_pages']} | {rel} "
                         f"| {r['precision']} | {r['recall']} |")

    (OUT / "retrieval_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
