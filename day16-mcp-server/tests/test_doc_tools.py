"""Unit tests for the tool logic and input validation (no MCP involved)."""
import hashlib

import pytest

import doc_tools
from doc_tools import InvalidInput


# ---------- search ----------

def test_search_finds_relevant_section():
    result = doc_tools.search("mask PII before sending to an external LLM")
    assert result.results, "expected at least one hit"
    top = result.results[0]
    assert top.document == "security_guidelines"
    assert top.section == "Personal data"


def test_search_respects_top_k():
    result = doc_tools.search("model", top_k=2)
    assert len(result.results) <= 2
    assert result.total_matches >= len(result.results)


def test_search_document_filter():
    result = doc_tools.search("rollback pilot", document="deployment_runbook.md")
    assert result.results
    assert {hit.document for hit in result.results} == {"deployment_runbook"}


def test_search_no_match_is_not_an_error():
    result = doc_tools.search("kubernetes helm chart")
    assert result.results == []
    assert result.note


def test_search_cleans_whitespace_and_control_chars():
    result = doc_tools.search("  chunking\t\x00 overlap \n")
    assert result.query == "chunking overlap"


@pytest.mark.parametrize("query, message", [
    (None, "required"),
    ("", "empty"),
    ("     ", "empty"),
    ("ab", "too short"),
    ("x" * 201, "limit is 200"),
    ("how do i do it", "no searchable words"),  # only stopwords
    (42, "must be text"),
])
def test_search_rejects_bad_query(query, message):
    with pytest.raises(InvalidInput, match=message):
        doc_tools.search(query)


@pytest.mark.parametrize("top_k", [0, 11, -1, "3", 2.5, True])
def test_search_rejects_bad_top_k(top_k):
    with pytest.raises(InvalidInput, match="top_k"):
        doc_tools.search("chunking", top_k=top_k)


def test_search_rejects_unknown_document():
    with pytest.raises(InvalidInput, match="Unknown document"):
        doc_tools.search("chunking", document="../../etc/passwd")


# ---------- checklist ----------

def test_checklist_base_items_only():
    result = doc_tools.build_checklist("rag")
    assert result.title == "RAG assistant"
    assert result.matched_requirements == []
    assert all(item.reason == "base" for item in result.items)
    assert result.item_count == len(result.items)


def test_checklist_adds_items_from_requirements():
    result = doc_tools.build_checklist("rag", "HR bot over 200 PDFs, on-prem only, documents contain salaries")
    assert {"on-prem", "salaries", "pdfs"} <= set(result.matched_requirements)
    reasons = [item.reason for item in result.items]
    assert "requirement: on-prem" in reasons
    texts = [item.item for item in result.items]
    assert len(texts) == len(set(texts)), "no duplicate items"


def test_checklist_items_are_grouped_by_category():
    result = doc_tools.build_checklist("agent", "needs approval before sending email, track cost")
    order = ["scope", "data", "build", "security", "quality", "deploy"]
    positions = [order.index(item.category) for item in result.items]
    assert positions == sorted(positions)


@pytest.mark.parametrize("project_type", ["MCP server", "mcp-server", " MCP_SERVER "])
def test_checklist_normalises_project_type(project_type):
    assert doc_tools.build_checklist(project_type).project_type == "mcp_server"


@pytest.mark.parametrize("project_type, requirements, message", [
    ("", "", "empty"),
    (None, "", "required"),
    ("website", "", "Unknown project_type"),
    ("rag", "x" * 1001, "limit is 1000"),
    ("rag", 123, "must be text"),
])
def test_checklist_rejects_bad_input(project_type, requirements, message):
    with pytest.raises(InvalidInput, match=message):
        doc_tools.build_checklist(project_type, requirements)


# ---------- read-only ----------

def _fingerprint():
    files = sorted(doc_tools.KNOWLEDGE_DIR.rglob("*"))
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in files if p.is_file()}


def test_tools_do_not_modify_knowledge_files():
    before = _fingerprint()
    doc_tools.search("chunking overlap", top_k=5)
    doc_tools.build_checklist("rag", "on-prem with PII and approval")
    assert _fingerprint() == before


def test_changing_a_result_does_not_change_the_source():
    first = doc_tools.build_checklist("api")
    first.items.clear()
    data = doc_tools.checklist_data()
    data["project_types"]["api"]["items"].clear()

    again = doc_tools.build_checklist("api")
    assert again.item_count == 6
