"""Step 1: the acceptance scenarios (golden/acceptance.json), checked on properties, not exact text."""
import pytest
from conftest import ask, golden, propose

from evals import checks

SCENARIOS = golden("acceptance.json")["scenarios"]


@pytest.mark.parametrize("case", SCENARIOS, ids=[c["id"] for c in SCENARIOS])
def test_scenario(offline, case):
    p = propose(offline, case["requirements"])
    failed = [f"{n}: {d}" for n, ok, d in checks.check_proposal(p, case) if not ok]
    assert not failed, failed
    for fu in case["follow_ups"]:
        if fu.get("known_defect"):
            continue          # tracked in test_quality.py as an expected failure
        a = ask(offline, fu["question"], p["session_id"])
        assert any(checks.doc_of(s["source"]) in fu["expect_docs"] for s in a["sources"]), (fu["question"], a["sources"])


@pytest.mark.api
@pytest.mark.mcp
@pytest.mark.parametrize("case", SCENARIOS, ids=[c["id"] for c in SCENARIOS])
def test_scenario_through_the_api(client, case):
    """Same scenarios through HTTP with the real day 16 MCP server."""
    r = client.post("/v1/proposals", json={"requirements": case["requirements"], "customer": case["customer"]})
    assert r.status_code == 200, r.text
    failed = [f"{n}: {d}" for n, ok, d in checks.check_proposal(r.json(), case) if not ok]
    assert not failed, failed
