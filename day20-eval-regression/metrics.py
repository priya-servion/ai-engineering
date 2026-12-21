"""Per-question scoring without an LLM: retrieval (same as day 10) and answer checks."""
import re

from groundedness import citation_check, groundedness, is_refusal


def norm(text):
    return re.sub(r"\s+", " ", text).lower()


def retrieval_scores(item, chunks):
    """Day 10 metrics: a chunk is relevant if it contains a key fact."""
    facts = [norm(f) for f in item["key_facts"]]
    if not facts:  # out-of-scope question: nothing to retrieve
        return {"precision": None, "recall": None, "hit": None, "mrr": None, "page_ok": None}
    relevant = [any(f in norm(c["text"]) for f in facts) for c in chunks]
    hits, precisions = 0, []
    for i, rel in enumerate(relevant, start=1):
        if rel:
            hits += 1
            precisions.append(hits / i)
    all_context = norm(" ".join(c["text"] for c in chunks))
    first = next((i for i, rel in enumerate(relevant, start=1) if rel), None)
    return {
        "precision": round(sum(precisions) / len(precisions), 3) if precisions else 0.0,
        "recall": round(sum(f in all_context for f in facts) / len(facts), 3),
        "hit": int(first is not None),
        "mrr": round(1 / first, 3) if first else 0.0,
        "page_ok": int(bool(chunks) and chunks[0]["page"] in item["pages"]),
    }


def answer_scores(item, answer, chunks):
    refused = is_refusal(answer)
    facts = [norm(f) for f in item["key_facts"]]
    ground = groundedness(answer, chunks)
    cites = citation_check(answer, chunks)
    if item["must_refuse"]:
        correct = refused
    else:
        correct = (not refused) and all(f in norm(answer) for f in facts)
    return {
        "correct": int(correct),                 # key facts in the answer / refused when it should
        "refused": int(refused),
        "groundedness": ground["score"],
        "unsupported_claims": ground["unsupported"],
        "has_citation": int(cites["has_citation"]),
        "invalid_citations": cites["invalid"],
    }


def passed(row):
    """One question passes if the answer is correct, grounded and has no invalid citation."""
    return int(row["correct"] == 1 and row["groundedness"] >= 0.8 and not row["invalid_citations"])


def summarise(rows):
    def avg(key):
        values = [r[key] for r in rows if r.get(key) is not None]
        return round(sum(values) / len(values), 3) if values else None

    answered = [r for r in rows if not r["must_refuse"]]
    return {
        "questions": len(rows),
        "pass_rate": avg("passed"),
        "answer_correct": avg("correct"),
        "groundedness": avg("groundedness"),
        "citation_rate": round(sum(r["has_citation"] for r in answered) / max(1, len(answered)), 3),
        "refusal_ok": round(sum(r["refused"] for r in rows if r["must_refuse"]) /
                            max(1, sum(r["must_refuse"] for r in rows)), 3),
        "false_refusals": sum(r["refused"] for r in answered),
        "retrieval_hit_rate": avg("hit"),
        "retrieval_mrr": avg("mrr"),
        "retrieval_precision": avg("precision"),
        "retrieval_recall": avg("recall"),
    }
