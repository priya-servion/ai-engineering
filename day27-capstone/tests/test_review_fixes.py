"""Day 30 code review findings (day30-handover/CODE_REVIEW.md), each with the test that shows the fix."""
import dataclasses
import shutil

import pytest

from app import db
from app.config import ConfigError, load_settings
from app.guard import mask_text
from app.knowledge import KnowledgeBase
from app.workflow import analyze_requirements


class FailingLLM:
    offline = False

    def structured(self, *args, **kwargs):
        from reliability.errors import ReliabilityError
        raise ReliabilityError("TIMEOUT", "llm:analyze", "slow", "req-test", 3, "all attempts failed")


def test_analyze_reports_when_it_fell_back():
    """CR-04: the analyze endpoint used to fall back to rules without saying so."""
    spec, note, fell_back = analyze_requirements(FailingLLM(), "Callers should be offered a callback when the "
                                                              "wait is long. Agents need a screen pop in Salesforce.")
    assert fell_back and "TIMEOUT" in note
    assert [r.id for r in spec.requirements] == ["REQ-1", "REQ-2"]


def test_session_ids_are_not_guessable():
    """CR-02: 10 hex characters (40 bits) was the only protection of a session."""
    sid = db.create_session("t")["session_id"]
    assert len(sid.split("_", 1)[1]) == 32


def test_names_in_titles_are_masked():
    """CR-03: the customer field became the session title unmasked."""
    assert "Daniel Brooks" not in mask_text("Retail - Mr. Daniel Brooks")
    assert mask_text("Retail company") == "Retail company"


def test_removed_builtin_document_leaves_the_index(services, tmp_path):
    """CR-06: a built-in file deleted from knowledge/cxone stayed searchable."""
    settings = services["settings"]
    for p in settings.knowledge_dir.glob("*.md"):
        if p.name != "queue_callback.md":
            shutil.copy(p, tmp_path / p.name)
    KnowledgeBase(dataclasses.replace(settings, knowledge_dir=tmp_path)).load_builtin()
    try:
        assert "queue_callback.md" not in {d["filename"] for d in db.documents()}
    finally:
        assert KnowledgeBase(settings).load_builtin() == 1          # put it back for the other tests
    assert db.count_chunks() == len(db.all_chunks())


@pytest.mark.parametrize("name", ["TOP_K", "LLM_TIMEOUT_S", "MCP_TIMEOUT_S"])
def test_bad_numbers_in_the_config_give_a_clear_error(name):
    """CR-07: a typo in a number setting crashed with a ValueError traceback."""
    with pytest.raises(ConfigError, match=name):
        load_settings({"LLM_MODE": "offline", name: "three"})
