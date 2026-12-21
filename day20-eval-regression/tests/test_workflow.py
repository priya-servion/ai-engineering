"""The day 18 multi-agent workflow: routing rules (offline) and one full run (LLM)."""
import json
import sys
import time
from pathlib import Path

import jsonschema
import pytest

DAY18 = Path(__file__).resolve().parent.parent.parent / "day18-agent-orchestration"
sys.path.insert(0, str(DAY18))
import orchestrator as wf  # noqa: E402  (day 18 module)
from schemas import KnowledgePack, Recommendation, RequirementSpec, SolutionDesign  # noqa: E402

SPEC = RequirementSpec(summary="HR bot", objectives=[], functional_requirements=["answer policy questions"],
                       constraints=["on-prem"], search_queries=["on-prem"], clarity="clear", open_questions=[])


def state(**kw):
    return {"request": "x", "iterations": 0, "attempts": {}, "started_at": time.time(), **kw}


def knowledge(coverage):
    return KnowledgePack(queries=[], references=[], covered=[], uncovered=[], coverage=coverage)


# ---------- routing ----------
@pytest.mark.parametrize("st, expected", [
    (state(), "requirement_analyst"),
    (state(spec=SPEC), "knowledge_retriever"),
    (state(spec=SPEC, knowledge=knowledge(0.9)), "solution_designer"),
    (state(spec=SPEC, knowledge=knowledge(0.2), attempts={"knowledge_retriever": 1}), "knowledge_retriever"),
    (state(spec=SPEC, knowledge=knowledge(0.9), design=SolutionDesign(architecture="a", recommendations=[], risks=[],
                                                                       next_steps=[]), design_issues=[]), "FINISH"),
])
def test_default_route(st, expected):
    _, default, _ = wf.allowed_moves(st)
    assert default == expected


def test_vague_request_finishes():
    vague = RequirementSpec(**{**SPEC.model_dump(), "clarity": "unclear", "functional_requirements": []})
    assert wf.allowed_moves(state(spec=vague))[0] == ["FINISH"]


def test_iteration_limit_forces_finish():
    assert wf.allowed_moves(state(iterations=wf.MAX_ITERATIONS))[0] == ["FINISH"]


def test_run_budget_forces_finish():
    assert wf.allowed_moves(state(started_at=time.time() - wf.RUN_TIMEOUT_S - 1))[0] == ["FINISH"]


def test_design_validation_catches_unknown_reference():
    design = SolutionDesign(architecture="a", risks=[], next_steps=[], recommendations=[
        Recommendation(requirement="answer policy questions", recommendation="RAG", references=["R9"])])
    issues = wf.validate_design(design, SPEC, knowledge(1.0))
    assert any("unknown reference R9" in i for i in issues)


# ---------- full run ----------
@pytest.mark.llm
def test_full_run_is_bounded_and_valid(monkeypatch):
    monkeypatch.setattr(wf, "SUPERVISOR_MODE", "rules")
    result = wf.run("We need an internal HR assistant over 200 policy PDFs. It must run on-prem and show the "
                    "source of each answer. Pilot in 6 weeks.")
    assert result["status"] in ("completed", "partial")
    assert result["iterations"] <= wf.MAX_ITERATIONS
    assert result["llm_calls"] <= 4, "rules mode: analyst + up to 2 design attempts"
    schema_file = Path(__file__).resolve().parent.parent / "json_schemas" / "requirement_spec.schema.json"
    schema = json.loads(schema_file.read_text(encoding="utf-8"))
    jsonschema.validate(result["spec"].model_dump(), schema)
    known = {r.id for r in result["knowledge"].references}
    for rec in result["design"].recommendations:
        assert set(rec.references) <= known, f"cites unknown references {rec.references}"
