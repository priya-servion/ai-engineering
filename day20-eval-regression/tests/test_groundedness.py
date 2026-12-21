"""Groundedness: the checker itself (offline), then the real baseline answers (LLM)."""
import pytest

from groundedness import citation_check, groundedness, is_refusal

CONTEXT = [{"page": 1, "text": "Full-time employees get 24 days of paid annual leave per calendar year, "
                               "plus public holidays. Up to 5 unused days can be carried over."}]


# ---------- the checker ----------
def test_supported_answer_is_grounded():
    result = groundedness("Full-time employees get 24 days of paid annual leave per year [page 1].", CONTEXT)
    assert result["score"] == 1.0 and not result["unsupported"]


def test_wrong_number_is_not_grounded():
    result = groundedness("Full-time employees get 30 days of paid annual leave per year.", CONTEXT)
    assert result["score"] == 0.0


def test_made_up_sentence_is_flagged():
    answer = ("Full-time employees get 24 days of paid annual leave. "
              "Employees also receive a yearly bonus based on company performance.")
    result = groundedness(answer, CONTEXT)
    assert result["score"] == 0.5
    assert "bonus" in result["unsupported"][0]


@pytest.mark.parametrize("answer", [
    "I don't know - the documents don't cover this.",
    "The handbook does not cover parental leave.",
    "Sorry, I cannot find this in the documents.",
])
def test_refusals_are_detected(answer):
    assert is_refusal(answer)
    assert groundedness(answer, CONTEXT)["score"] == 1.0


def test_normal_answer_is_not_a_refusal():
    assert not is_refusal("You get 24 days of paid annual leave [page 1].")


def test_citation_of_a_page_that_was_not_retrieved():
    result = citation_check("You get 24 days [page 1] and can work from home [page 2].", CONTEXT)
    assert result["invalid"] == [2] and result["has_citation"]


# ---------- the real answers ----------
@pytest.mark.llm
@pytest.mark.embeddings
@pytest.mark.parametrize("qid", range(1, 21))
def test_baseline_answer_is_grounded(baseline_answers, golden, qid):
    item = next(q for q in golden if q["id"] == qid)
    chunks, answer = baseline_answers[qid]
    if item["must_refuse"]:
        assert is_refusal(answer), f"should refuse, got: {answer}"
        return
    result = groundedness(answer, chunks)
    assert result["score"] >= 0.8, f"unsupported: {result['unsupported']}"
    assert not citation_check(answer, chunks)["invalid"], "cites a page that was not retrieved"
