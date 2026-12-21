"""The regression comparison logic (offline), plus a quality gate on the latest baseline run if there is one."""
import json
from pathlib import Path

import pytest

from regression import compare

ROOT = Path(__file__).resolve().parent.parent


def run(summary, passed_ids):
    rows = [{"id": i, "question": f"q{i}", "passed": int(i in passed_ids), "answer": "a", "groundedness": 1.0}
            for i in range(1, 6)]
    return {"summary": summary, "rows": rows}


BASE = {"pass_rate": 0.8, "groundedness": 0.95, "refusal_ok": 1.0, "false_refusals": 0, "questions": 5}


def test_same_results_no_regression():
    _, changes, regressed = compare(run(BASE, {1, 2, 3, 4}), run(BASE, {1, 2, 3, 4}))
    assert not regressed and not changes


def test_small_drop_within_tolerance():
    _, _, regressed = compare(run(BASE, {1, 2, 3, 4}), run({**BASE, "groundedness": 0.92}, {1, 2, 3, 4}))
    assert not regressed


def test_big_drop_is_a_regression():
    metrics, _, regressed = compare(run(BASE, {1, 2, 3, 4}), run({**BASE, "groundedness": 0.70}, {1, 2, 3, 4}))
    assert regressed and next(m for m in metrics if m["metric"] == "groundedness")["regressed"]


def test_question_that_broke_is_a_regression():
    _, changes, regressed = compare(run(BASE, {1, 2, 3, 4}), run(BASE, {1, 2, 3, 5}))
    assert regressed
    assert {c["id"]: c["change"] for c in changes} == {4: "broke", 5: "fixed"}


def test_more_false_refusals_is_a_regression():
    _, _, regressed = compare(run(BASE, {1, 2, 3, 4}), run({**BASE, "false_refusals": 1}, {1, 2, 3, 4}))
    assert regressed


def test_ragas_metrics_are_compared_too():
    base = run({**BASE, "ragas": {"faithfulness": 0.95}}, {1, 2, 3, 4})
    cand = run({**BASE, "ragas": {"faithfulness": 0.60}}, {1, 2, 3, 4})
    metrics, _, regressed = compare(base, cand)
    assert regressed and any(m["metric"] == "faithfulness" and m["regressed"] for m in metrics)


# ---------- quality gate ----------
BASELINE_FILE = ROOT / "baselines" / "baseline.json"


@pytest.mark.skipif(not BASELINE_FILE.exists(), reason="no saved baseline yet (evaluate.py --save-baseline)")
def test_saved_baseline_meets_minimum_quality():
    summary = json.loads(BASELINE_FILE.read_text(encoding="utf-8"))["summary"]
    assert summary["pass_rate"] >= 0.8
    assert summary["groundedness"] >= 0.85
    assert summary["refusal_ok"] == 1.0
    assert summary["retrieval_hit_rate"] >= 0.9
