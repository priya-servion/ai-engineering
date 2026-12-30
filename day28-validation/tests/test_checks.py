"""The checkers have to be right before their scores mean anything."""
from evals import checks
from evals.judge import parse

PROPOSAL = {
    "proposal_id": "p", "session_id": "s", "request_id": "r", "status": "completed", "overview": "o", "risks": [],
    "next_steps": [], "open_questions": [], "warnings": [], "created_at": "t",
    "spec": {"requirements": [{"id": "REQ-1", "area": "callback"}]},
    "recommendations": [{"requirement_ids": ["REQ-1"], "references": ["R1"],
                         "recommendation": "Offer a callback when the estimated wait is above two minutes."}],
    "references": [{"id": "R1", "origin": "cxone_kb", "source": "queue_callback#When to offer a callback",
                    "text": "Offer a callback when the estimated wait time is above a threshold, for example two minutes."}],
    "checklist": None,
    "trace": [{"step": s} for s in ["analyze", "gather", "draft", "validate", "finalize"]],
}
CASE = {"status_in": ["completed"], "must_areas": ["callback"], "must_cite_docs": ["queue_callback"],
        "checklist": None, "min_cited_share": 1.0}


def failing(results):
    return [name for name, ok, _ in results if not ok]


def test_good_proposal_passes():
    assert failing(checks.check_proposal(PROPOSAL, CASE)) == []


def test_unknown_citation_and_missing_document_fail():
    bad = {**PROPOSAL, "recommendations": [{**PROPOSAL["recommendations"][0], "references": ["R9"]}]}
    assert {"citations_exist", "cited_share"} <= set(failing(checks.check_proposal(bad, CASE)))
    other = {**CASE, "must_cite_docs": ["wem_quality"]}
    assert failing(checks.check_proposal(PROPOSAL, other)) == ["retrieval"]


def test_invented_requirement_and_uncovered_requirement_fail():
    bad = {**PROPOSAL, "recommendations": [{**PROPOSAL["recommendations"][0], "requirement_ids": ["REQ-7"]}]}
    assert {"coverage", "no_invented_requirements"} <= set(failing(checks.check_proposal(bad, CASE)))


def test_trajectory():
    steps = ["analyze", "gather", "draft", "validate", "finalize"]
    assert checks.trajectory_ok([{"step": s} for s in steps], "completed")[0]
    revised = steps[:4] + ["draft", "validate", "finalize"]
    assert checks.trajectory_ok([{"step": s} for s in revised], "partial")[0]
    assert not checks.trajectory_ok([{"step": s} for s in ["analyze", "draft", "finalize"]], "completed")[0]
    assert checks.trajectory_ok([{"step": "analyze"}, {"step": "finalize"}], "needs_clarification")[0]


def test_overlap_separates_grounded_from_invented():
    ref = ["Start with two or three parallel chats per agent and adjust after measuring handle time."]
    assert checks.overlap("Start with two or three chats per agent, then adjust.", ref) >= checks.GROUNDED_AT
    assert checks.overlap("CXone has a hard platform limit of six chats for every licence tier.", ref) < checks.GROUNDED_AT


def test_answer_checks():
    case = {"expect_sections": ["digital_channels#Concurrency"], "must_mention": ["chat"]}
    answer = {"session_id": "s", "request_id": "r", "answered_from_documents": True, "warnings": [],
              "standalone_question": "q", "answer": "Start with two or three chats per agent [R1]",
              "sources": [{"id": "R1", "source": "digital_channels#Concurrency",
                           "text": "Start with two or three parallel chats per agent."}]}
    assert failing(checks.check_answer(answer, case)) == []
    wrong = {**answer, "answer": "Six is the platform limit [R4]"}
    assert {"citations_exist", "relevant_answer"} <= set(failing(checks.check_answer(wrong, case)))
    refused = {**answer, "answered_from_documents": False, "sources": []}
    assert failing(checks.check_answer(refused, {"covered": False})) == []


def test_error_checks():
    body = {"error": "invalid_input", "message": "m", "request_id": "r"}
    assert failing(checks.check_error(422, body, 422, "invalid_input")) == []
    assert "no_internals" in failing(checks.check_error(500, {**body, "message": 'Traceback File "x"'}, 500,
                                                       "invalid_input"))


def test_judge_reply_parsing():
    assert parse("PASS\nEverything is in the reference.") == ("pass", "Everything is in the reference.")
    assert parse("**FAIL** - invents a six chat limit")[0] == "fail"
    assert parse("I am not sure") == (None, "")
