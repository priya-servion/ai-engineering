"""Step 6: response quality over the whole golden set, as scores with a threshold (like an eval in CI).
One answer can be phrased many ways, so these are rates over many examples, not exact strings."""
import pytest
from conftest import ask, golden, propose

from evals import checks

QA = golden("qa.json")
SCENARIOS = golden("acceptance.json")["scenarios"]
MIN_RETRIEVAL_HIT_RATE = 0.8
MIN_GROUNDED_SHARE = 0.9


def test_retrieval_hit_rate(offline):
    hits = [checks.retrieval_scores(ask(offline, c["question"])["sources"], c["expect_sections"])["hit"]
            for c in QA["single"]]
    rate = sum(hits) / len(hits)
    assert rate >= MIN_RETRIEVAL_HIT_RATE, f"hit rate {rate:.0%}"


def test_answers_are_grounded_and_cite_real_sources(offline):
    for c in QA["single"]:
        a = ask(offline, c["question"])
        if not a["sources"]:
            continue
        assert checks.citations(a["answer"]) <= {s["id"] for s in a["sources"]}, c["id"]
        assert checks.overlap(a["answer"], [s["text"] for s in a["sources"]]) >= checks.GROUNDED_AT, c["id"]


def test_recommendations_are_grounded_in_their_references(offline):
    scores = []
    for case in SCENARIOS:
        p = propose(offline, case["requirements"])
        scores += checks.grounded_scores(p).values()
    share = sum(s >= checks.GROUNDED_AT for s in scores) / len(scores)
    assert share >= MIN_GROUNDED_SHARE, f"{share:.0%} grounded"


@pytest.mark.parametrize("case", QA["follow_ups"], ids=[c["id"] for c in QA["follow_ups"]])
def test_follow_up_retrieval(offline, case):
    a, sid = None, None
    for turn in case["turns"]:
        a = ask(offline, turn, sid)
        sid = a["session_id"]
    hit = checks.retrieval_scores(a["sources"], case["expect_sections"])["hit"]
    if not hit and case.get("known_defect"):
        pytest.xfail(f"{case['known_defect']} (open): searched for '{a['standalone_question']}'")
    assert hit, (a["standalone_question"], a["sources"])
