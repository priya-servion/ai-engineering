"""Chunking strategy comparison - no LLM needed.

Uses the 19 in-scope golden questions from Day 10 (key facts + expected pages) and
some out-of-scope questions to tune the no-answer threshold.

For each strategy (fixed / paragraph / recursive / semantic):
  - chunk stats: count, average / min / max length
  - broken facts: key facts that no single chunk contains in full (cut by the splitter)
  - precision, recall, hit rate, MRR at k=3 (same definitions as Day 10)
  - the same with a metadata filter on the right category
  - relevance scores of in-scope vs out-of-scope questions -> suggested no-answer threshold

Writes results/chunking_comparison.md and results/chunking_comparison.json
"""
import json
import re
import uuid
from pathlib import Path

from langchain_chroma import Chroma

from knowledge_base import CHUNK_OVERLAP, CHUNK_SIZE, STRATEGIES, build_chunks, get_embeddings, load_sections
from rag_v1 import RELEVANCE_THRESHOLD

K = 3
GOLDEN_PATH = Path(__file__).resolve().parent.parent / "day10-rag-evaluation" / "golden_dataset.json"
GOLDEN = [g for g in json.loads(GOLDEN_PATH.read_text(encoding="utf-8")) if g["key_facts"]]

OUT_OF_SCOPE = [
    "What is the parental leave policy?",
    "What is the CEO's salary?",
    "What is on the canteen menu today?",
    "How do I apply for a company car?",
    "What is Acme's share price?",
]
OUT = Path("results")


def norm(text):
    return re.sub(r"\s+", " ", text).lower()


def category_of(item, sections):
    """Category of the section that contains the first key fact."""
    fact = norm(item["key_facts"][0])
    return next((s.metadata["category"] for s in sections if fact in norm(s.page_content)), None)


def retrieval_scores(item, docs):
    facts = [norm(f) for f in item["key_facts"]]
    relevant = [any(f in norm(d.page_content) for f in facts) for d in docs]
    hits, precisions = 0, []
    for i, rel in enumerate(relevant, start=1):
        if rel:
            hits += 1
            precisions.append(hits / i)
    context = norm(" ".join(d.page_content for d in docs))
    first = next((i for i, rel in enumerate(relevant, start=1) if rel), None)
    return {
        "precision": sum(precisions) / len(precisions) if precisions else 0.0,
        "recall": sum(f in context for f in facts) / len(facts),
        "hit": int(first is not None),
        "mrr": 1 / first if first else 0.0,
    }


def avg(rows, key):
    return round(sum(r[key] for r in rows) / len(rows), 3)


def evaluate_strategy(name, embeddings, sections):
    chunks = build_chunks(name, embeddings)
    lengths = [len(c.page_content) for c in chunks]
    all_facts = {f for g in GOLDEN for f in g["key_facts"]}
    broken = sorted(f for f in all_facts if not any(norm(f) in norm(c.page_content) for c in chunks))

    store = Chroma.from_documents(chunks, embeddings, collection_name=f"bench_{uuid.uuid4().hex[:8]}",
                                  collection_metadata={"hnsw:space": "cosine"})

    plain, filtered, per_question, in_scope_top = [], [], [], []
    for item in GOLDEN:
        hits = store.similarity_search_with_relevance_scores(item["question"], k=K)
        docs = [d for d, _ in hits]
        s = retrieval_scores(item, docs)
        plain.append(s)
        in_scope_top.append(hits[0][1] if hits else 0.0)

        cat = category_of(item, sections)
        fdocs = store.similarity_search(item["question"], k=K, filter={"category": cat}) if cat else docs
        filtered.append(retrieval_scores(item, fdocs))

        per_question.append({"id": item["id"], "question": item["question"], "category": cat,
                             "pages": [d.metadata["page"] for d in docs],
                             "precision": round(s["precision"], 2), "recall": round(s["recall"], 2),
                             "top_score": round(hits[0][1], 3) if hits else 0.0})

    out_scope_top = []
    for q in OUT_OF_SCOPE:
        hits = store.similarity_search_with_relevance_scores(q, k=1)
        out_scope_top.append(hits[0][1] if hits else 0.0)

    return {
        "chunks": len(chunks),
        "avg_len": round(sum(lengths) / len(lengths)),
        "min_len": min(lengths),
        "max_len": max(lengths),
        "broken_facts": broken,
        "metrics": {m: avg(plain, m) for m in ("precision", "recall", "hit", "mrr")},
        "metrics_filtered": {m: avg(filtered, m) for m in ("precision", "recall", "hit", "mrr")},
        "in_scope_top_scores": [round(x, 3) for x in in_scope_top],
        "out_of_scope_top_scores": [round(x, 3) for x in out_scope_top],
        "per_question": per_question,
        "sample_chunks": [c.page_content for c in chunks[:3]],
    }


def main():
    OUT.mkdir(exist_ok=True)
    embeddings = get_embeddings()
    sections = load_sections()
    results = {}
    for name in STRATEGIES:
        print(f"Benchmarking {name} ...")
        results[name] = evaluate_strategy(name, embeddings, sections)

    (OUT / "chunking_comparison.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    write_report(results)
    for name, r in results.items():
        m = r["metrics"]
        print(f"{name:10} chunks={r['chunks']:3}  precision={m['precision']}  recall={m['recall']}  "
              f"hit={m['hit']}  mrr={m['mrr']}  broken facts={len(r['broken_facts'])}")
    print("Saved results/chunking_comparison.md")


def write_report(results):
    lines = ["# Chunking strategy comparison\n",
             f"Knowledge base: Acme handbook (3 pages). Questions: {len(GOLDEN)} in-scope golden questions "
             f"from Day 10 + {len(OUT_OF_SCOPE)} out-of-scope. k = {K}. "
             f"Fixed: size {CHUNK_SIZE}, no overlap. Paragraph: blank line, max 1000. "
             f"Recursive: size {CHUNK_SIZE}, overlap {CHUNK_OVERLAP}. Semantic: percentile breakpoints.\n",
             "## Chunks\n",
             "| Strategy | Chunks | Avg length | Min | Max | Key facts cut in half |",
             "|---|---|---|---|---|---|"]
    for name, r in results.items():
        lines.append(f"| {name} | {r['chunks']} | {r['avg_len']} | {r['min_len']} | {r['max_len']} "
                     f"| {len(r['broken_facts'])} {r['broken_facts'] or ''} |")

    lines += ["\n## Retrieval quality (k=3)\n",
              "| Strategy | Precision | Recall | Hit rate | MRR | Precision with filter | Recall with filter |",
              "|---|---|---|---|---|---|---|"]
    for name, r in results.items():
        m, f = r["metrics"], r["metrics_filtered"]
        lines.append(f"| {name} | {m['precision']} | {m['recall']} | {m['hit']} | {m['mrr']} "
                     f"| {f['precision']} | {f['recall']} |")

    lines += ["\n## No-answer threshold\n",
              "Top relevance score of the best chunk. A good threshold sits between the two groups.\n",
              "| Strategy | Lowest in-scope | Highest out-of-scope | Suggested threshold | "
              f"In-scope refused at {RELEVANCE_THRESHOLD} | Out-of-scope let through at {RELEVANCE_THRESHOLD} |",
              "|---|---|---|---|---|---|"]
    for name, r in results.items():
        lo, hi = min(r["in_scope_top_scores"]), max(r["out_of_scope_top_scores"])
        refused = sum(s < RELEVANCE_THRESHOLD for s in r["in_scope_top_scores"])
        passed = sum(s >= RELEVANCE_THRESHOLD for s in r["out_of_scope_top_scores"])
        lines.append(f"| {name} | {lo} | {hi} | {round((lo + hi) / 2, 2)} | {refused} | {passed} |")

    for name, r in results.items():
        lines += [f"\n## Per question - {name}\n",
                  "| # | Question | Category | Pages | Precision | Recall | Top score |",
                  "|---|---|---|---|---|---|---|"]
        for q in r["per_question"]:
            lines.append(f"| {q['id']} | {q['question']} | {q['category']} | {q['pages']} "
                         f"| {q['precision']} | {q['recall']} | {q['top_score']} |")
        lines.append("\nFirst chunks:\n")
        lines += [f"```text\n{c}\n```" for c in r["sample_chunks"]]

    (OUT / "chunking_comparison.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
