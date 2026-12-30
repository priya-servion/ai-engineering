"""Step 3: missing and invalid input, requests the knowledge base can't answer, failing dependencies."""
import pytest
from conftest import FakeTools, ask, golden, propose

from app.chat import NOT_COVERED
from app.schemas import ChatIn, ProposalIn
from app.workflow import Workflow
from evals import checks

CASES = golden("api_cases.json")["cases"]
ACCEPTANCE = {c["id"]: c for c in golden("acceptance.json")["scenarios"]}


@pytest.mark.parametrize("model,body", [
    (ProposalIn, {"requirements": " " * 40}),          # DEF-09
    (ProposalIn, {"requirements": "too short"}),
    (ProposalIn, {"requirements": "x" * 8001}),
    (ChatIn, {"question": "     "}),                    # DEF-09
    (ChatIn, {"question": "x" * 1001}),
])
def test_invalid_input_is_rejected_by_the_contract(model, body):
    with pytest.raises(ValueError):
        model(**body)


def test_vague_request_asks_questions(offline):
    p = propose(offline, ACCEPTANCE["AT-05"]["requirements"])
    assert p["status"] == "needs_clarification" and p["open_questions"] and not p["recommendations"]


def test_request_that_is_not_about_a_contact_centre(offline):
    """DEF-02: this used to come back 'completed' with made-up recommendations."""
    p = propose(offline, ACCEPTANCE["AT-06"]["requirements"])
    assert p["status"] == "needs_clarification" and not p["recommendations"]
    assert "contact centre" in p["open_questions"][0]


def test_requirement_without_documents_makes_the_proposal_partial(offline):
    """DEF-03: a requirement the knowledge base doesn't cover can't give a 'completed' proposal."""
    p = propose(offline, "Callers should be offered a callback when the wait is long. We also want our agents to "
                         "receive a weekly lottery ticket for motivation and a free gym membership.")
    assert p["status"] == "partial"
    assert any("no knowledge base match" in w for w in p["warnings"])


@pytest.mark.parametrize("case", golden("qa.json")["not_covered"], ids=lambda c: c["id"])
def test_questions_outside_the_knowledge_base(offline, case):
    a = ask(offline, case["question"])
    assert a["answer"] == NOT_COVERED and not a["answered_from_documents"] and a["sources"] == []


def test_mcp_server_unavailable_gives_a_partial_proposal(services):
    flow = {**services, "workflow": Workflow(services["kb"], services["llm"], FakeTools(fail=True))}
    p = propose(flow, ACCEPTANCE["AT-01"]["requirements"])
    assert p["status"] == "partial" and p["checklist"] is None and p["recommendations"]
    assert any("delivery tools unavailable" in w for w in p["warnings"])


def test_retrieval_failure_falls_back_to_keyword_search(offline, monkeypatch):
    class Broken:
        def search(self, query, k):
            raise ConnectionError("vector store down")
    monkeypatch.setattr(offline["kb"], "vector", Broken())
    a = ask(offline, "When should we offer a callback to callers in the queue?")
    assert a["answered_from_documents"] and any("keyword search used instead" in w for w in a["warnings"])


@pytest.mark.api
@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_api_case(client, case):
    """golden/api_cases.json through HTTP (negative NT-* and security ST-* cases)."""
    from run_validation import build_request

    class Adapter:
        def call(self, method, path, **kw):
            r = client.request(method, path, **kw)
            return r.status_code, r.json(), r.headers
    path, kw = build_request(Adapter(), case)
    r = client.request(case["method"], path, **kw)
    body = r.json()
    failed = [f"{n}: {d}" for n, ok, d in checks.check_error(r.status_code, body, case["expect_status"],
                                                             case.get("expect_error")) if not ok]
    failed += [f"leak: {v}" for v in case.get("must_not_contain", []) if v in r.text]
    assert not failed, failed
