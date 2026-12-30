"""Step 2: requirement intake, knowledge retrieval, solution drafting, sessions and the API responses."""
import pytest
from conftest import ask, golden, propose

from app import db
from app.workflow import rule_based_spec
from evals import checks

QA = golden("qa.json")
RETAIL = golden("acceptance.json")["scenarios"][0]["requirements"]


def test_requirement_intake_gives_structured_requirements():
    spec = rule_based_spec(RETAIL)
    assert [r.id for r in spec.requirements] == [f"REQ-{i}" for i in range(1, len(spec.requirements) + 1)]
    assert {"callback", "crm_integration", "security_compliance", "reporting"} <= {r.area for r in spec.requirements}
    assert any("5 months" in c for c in spec.constraints)


@pytest.mark.parametrize("case", QA["single"], ids=[c["id"] for c in QA["single"]])
def test_retrieval_and_answer(offline, case):
    a = ask(offline, case["question"])
    failed = [f"{n}: {d}" for n, ok, d in checks.check_answer(a, case) if not ok]
    if failed and case["id"] == "QA-09":
        pytest.xfail("DEF-13 (open): keyword search ranks 'Training and go-live' above 'Hypercare'")
    assert not failed, failed


def test_drafting_covers_every_requirement_with_sources(offline):
    p = propose(offline, RETAIL)
    req_ids = {r["id"] for r in p["spec"]["requirements"]}
    assert {i for rec in p["recommendations"] for i in rec["requirement_ids"]} == req_ids
    ref_ids = {r["id"] for r in p["references"]}
    assert all(rec["references"] and set(rec["references"]) <= ref_ids for rec in p["recommendations"])
    assert p["checklist"]["project_type"] == "api"


def test_session_keeps_proposal_and_follow_ups(offline):
    p = propose(offline, RETAIL)
    ask(offline, "How should callbacks be routed?", p["session_id"])
    second = ask(offline, "What happens if the customer doesn't answer it?", p["session_id"])
    assert "callbacks" in second["standalone_question"]
    assert [m["role"] for m in db.history(p["session_id"])] == ["user", "assistant"] * 3
    assert db.latest_proposal(p["session_id"])["proposal_id"] == p["proposal_id"]


@pytest.mark.api
def test_api_responses_match_the_contract(client):
    r = client.post("/v1/proposals", json={"requirements": RETAIL}, headers={"X-Request-ID": "ft-contract"})
    assert r.status_code == 200 and r.headers["X-Request-ID"] == "ft-contract"
    assert checks.PROPOSAL_FIELDS <= set(r.json())
    c = client.post("/v1/chat", json={"session_id": r.json()["session_id"], "question": "How should callbacks be routed?"})
    assert c.status_code == 200 and checks.CHAT_FIELDS <= set(c.json())
    s = client.get(f"/v1/sessions/{r.json()['session_id']}").json()
    assert len(s["proposals"]) == 1 and len(s["messages"]) == 4


@pytest.mark.api
def test_document_lifecycle(client):
    question = "How do we set up proactive outage notification calls with an outbound campaign?"
    doc = ("# Outbound\n\n## Proactive notification calls\nFor a planned outage an outbound campaign calls the "
           "affected customers with a recorded message. Upload the call list with phone number and outage area, set "
           "calling hours, and report reached and not reached calls.\n")
    assert not client.post("/v1/chat", json={"question": question}).json()["answered_from_documents"]
    up = client.post("/v1/documents", files={"file": ("outbound.md", doc.encode(), "text/markdown")})
    assert up.status_code == 201
    assert client.post("/v1/chat", json={"question": question}).json()["answered_from_documents"]
    assert client.delete(f"/v1/documents/{up.json()['document_id']}").status_code == 200
    assert not client.post("/v1/chat", json={"question": question}).json()["answered_from_documents"]
