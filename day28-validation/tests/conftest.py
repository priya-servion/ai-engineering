"""Day 28 tests run against the day 27 application: offline LLM stand-in, keyword retrieval and a temporary
database, so they need no API key, no embedding model and don't touch day27-capstone/data."""
import json
import os
import sys
import tempfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent.parent
APP_DIR = HERE.parent / "day27-capstone"
TMP = Path(tempfile.mkdtemp(prefix="day28-tests-"))
os.environ.update({"LLM_MODE": "offline", "RETRIEVER": "keyword", "DB_PATH": str(TMP / "test.db"),
                   "CHROMA_DIR": str(TMP / "chroma"), "MCP_TIMEOUT_S": "30"})
for path in (APP_DIR, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import app  # noqa: E402,F401  (day 27 package; adds the day 21 / 23 folders to sys.path)

try:
    import mcp  # noqa: F401
    HAS_MCP = True
except ImportError:
    HAS_MCP = False


def golden(name):
    return json.loads((HERE / "golden" / name).read_text(encoding="utf-8"))


def pytest_collection_modifyitems(config, items):
    skip = pytest.mark.skip(reason="mcp package not installed")
    for item in items:
        if "mcp" in item.keywords and not HAS_MCP:
            item.add_marker(skip)


@pytest.fixture(scope="session")
def services():
    from app.services import get_services
    return get_services()


@pytest.fixture(scope="session")
def client():
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from app.main import app as api
    return TestClient(api, raise_server_exceptions=False)


class FakeTools:
    """The day 16 MCP server's answers, without starting it (the real server is used in the `mcp` tests)."""

    def __init__(self, fail=False):
        self.fail, self.calls = fail, []

    def call(self, calls):
        from app.mcp_tools import ToolsUnavailable
        self.calls.append(calls)
        if self.fail:
            raise ToolsUnavailable("NETWORK: all 2 attempts failed")
        out = []
        for tool, args in calls:
            if tool == "get_checklist":
                out.append({"tool": tool, "result": {"title": f"{args['project_type']} project",
                                                     "project_type": args["project_type"],
                                                     "items": [{"category": "scope", "item": "Agree the scope",
                                                                "reason": "base"}]}})
            else:
                out.append({"tool": tool, "result": {"results": [
                    {"document": "security_guidelines", "section": "PII", "snippet": "Mask personal data.",
                     "score": 3}]}})
        return out


@pytest.fixture
def offline(services):
    """The day 27 services with the fake MCP tools: the whole flow except HTTP."""
    from app.workflow import Workflow
    return {**services, "tools": FakeTools(),
            "workflow": Workflow(services["kb"], services["llm"], FakeTools(), services["settings"].top_k)}


def propose(services, text):
    """What POST /v1/proposals does, without HTTP: guard -> session -> workflow -> saved proposal."""
    from app import db, proposals
    from app.guard import check_input
    clean, notes = check_input(text, "requirements text")
    session_id = db.create_session("test")["session_id"]
    return proposals.create(services, clean, session_id, "test-request", notes)


def ask(services, question, session_id=None):
    """What POST /v1/chat does, without HTTP."""
    from app import db
    from app.guard import check_input
    clean, notes = check_input(question, "question")
    session_id = session_id or db.create_session("test")["session_id"]
    out = services["chat"].ask(session_id, clean)
    return {"session_id": session_id, "request_id": "test-request", **out, "warnings": notes + out["warnings"]}
