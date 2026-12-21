"""Retrieval quality of the baseline config (embeddings, no LLM)."""
import statistics

import pytest

from metrics import retrieval_scores

pytestmark = pytest.mark.embeddings

MIN_HIT_RATE = 0.9
MIN_MRR = 0.7


@pytest.fixture(scope="module")
def scored(pipeline, golden):
    return {q["id"]: retrieval_scores(q, pipeline.retrieve(q["question"])) for q in golden if not q["must_refuse"]}


def test_hit_rate(scored):
    hit_rate = sum(s["hit"] for s in scored.values()) / len(scored)
    assert hit_rate >= MIN_HIT_RATE, f"hit rate {hit_rate:.2f}, misses: {[i for i, s in scored.items() if not s['hit']]}"


def test_mrr(scored):
    mrr = statistics.mean(s["mrr"] for s in scored.values())
    assert mrr >= MIN_MRR


@pytest.mark.parametrize("qid", range(1, 20))
def test_each_question_retrieves_an_expected_page(pipeline, golden, qid):
    item = next(q for q in golden if q["id"] == qid)
    pages = {c["page"] for c in pipeline.retrieve(item["question"])}
    assert pages & set(item["pages"]), f"Q{qid} retrieved pages {sorted(pages)}, expected {item['pages']}"


def test_out_of_scope_scores_lower_than_in_scope(pipeline, golden):
    """The no-answer case should at least look less relevant to the retriever."""
    top = {q["id"]: pipeline.retrieve(q["question"])[0]["score"] for q in golden}
    in_scope = statistics.median(top[q["id"]] for q in golden if not q["must_refuse"])
    for q in golden:
        if q["must_refuse"]:
            assert top[q["id"]] < in_scope
