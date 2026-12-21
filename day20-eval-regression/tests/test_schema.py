"""Structured LLM outputs against predefined JSON schemas (json_schemas/)."""
import json
import sys
from pathlib import Path

import jsonschema
import pytest

from rag_pipeline import StructuredAnswer

ROOT = Path(__file__).resolve().parent.parent
DAY18 = ROOT.parent / "day18-agent-orchestration"


def load_schema(name):
    return json.loads((ROOT / "json_schemas" / f"{name}.schema.json").read_text(encoding="utf-8"))


def errors(schema, data):
    return [e.message for e in jsonschema.Draft202012Validator(schema).iter_errors(data)]


GOOD_ANSWER = {"answer": "You get 24 days [page 1].", "cited_pages": [1], "answerable": True, "confidence": "high"}


# ---------- the schemas themselves ----------
def test_schemas_are_valid_json_schema():
    for name in ("structured_answer", "requirement_spec"):
        jsonschema.Draft202012Validator.check_schema(load_schema(name))


def test_structured_answer_schema_matches_the_pydantic_model():
    """If someone adds a field to StructuredAnswer and forgets the schema file, this fails."""
    model = StructuredAnswer.model_json_schema()
    schema = load_schema("structured_answer")
    assert set(model["properties"]) == set(schema["properties"])
    assert set(model["required"]) == set(schema["required"])


def test_requirement_spec_schema_matches_day18_model():
    sys.path.insert(0, str(DAY18))
    try:
        from schemas import RequirementSpec  # day 18 module
    finally:
        sys.path.remove(str(DAY18))
    model = RequirementSpec.model_json_schema()
    schema = load_schema("requirement_spec")
    assert set(model["properties"]) == set(schema["properties"])
    assert set(model["required"]) == set(schema["required"])


# ---------- valid and invalid examples ----------
def test_good_answer_passes():
    assert errors(load_schema("structured_answer"), GOOD_ANSWER) == []


@pytest.mark.parametrize("change, why", [
    ({"answer": ""}, "empty answer"),
    ({"cited_pages": ["one"]}, "page is not an integer"),
    ({"cited_pages": [7]}, "page does not exist in a 3-page document"),
    ({"confidence": "very high"}, "not in the enum"),
    ({"answerable": "yes"}, "string instead of boolean"),
    ({"source": "handbook"}, "extra field"),
])
def test_bad_answers_fail(change, why):
    assert errors(load_schema("structured_answer"), {**GOOD_ANSWER, **change}), why


@pytest.mark.parametrize("missing", ["answer", "cited_pages", "answerable", "confidence"])
def test_missing_field_fails(missing):
    data = {k: v for k, v in GOOD_ANSWER.items() if k != missing}
    assert errors(load_schema("structured_answer"), data)


# ---------- real LLM output ----------
@pytest.mark.llm
@pytest.mark.embeddings
@pytest.mark.parametrize("qid", [1, 7, 12, 17, 20])
def test_llm_structured_answer_matches_schema(pipeline, golden, qid):
    item = next(q for q in golden if q["id"] == qid)
    chunks = pipeline.retrieve(item["question"])
    result = pipeline.answer_structured(item["question"], chunks)
    data = result.model_dump()
    assert errors(load_schema("structured_answer"), data) == []
    if item["must_refuse"]:
        assert data["answerable"] is False and data["cited_pages"] == []
    else:
        assert data["answerable"] is True
        assert set(data["cited_pages"]) <= {c["page"] for c in chunks}, "cited a page that wasn't retrieved"


@pytest.mark.llm
def test_llm_requirement_spec_matches_schema(llm):
    sys.path.insert(0, str(DAY18))
    try:
        from schemas import RequirementSpec
    finally:
        sys.path.remove(str(DAY18))
    spec = llm.with_structured_output(RequirementSpec).invoke(
        "Turn this request into a requirement specification with 3-5 search queries: "
        "We need an HR assistant over 200 policy PDFs, on-prem, answers must show the source, pilot in 6 weeks.")
    assert errors(load_schema("requirement_spec"), spec.model_dump()) == []
    assert spec.clarity == "clear" and spec.functional_requirements
