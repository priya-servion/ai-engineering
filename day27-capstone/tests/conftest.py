import os
import sys
import tempfile
from pathlib import Path

import pytest

# settings are read when the services start, so set them before the app is imported
TMP = Path(tempfile.mkdtemp(prefix="capstone-tests-"))
os.environ.update({"LLM_MODE": "offline", "RETRIEVER": "keyword", "DB_PATH": str(TMP / "test.db"),
                   "CHROMA_DIR": str(TMP / "chroma"), "MCP_TIMEOUT_S": "30"})
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import app  # noqa: E402,F401  (adds the day 21 / 23 folders to sys.path)

try:
    import mcp  # noqa: F401
    HAS_MCP = True
except ImportError:
    HAS_MCP = False


def pytest_collection_modifyitems(config, items):
    skip = pytest.mark.skip(reason="mcp package not installed")
    for item in items:
        if "mcp" in item.keywords and not HAS_MCP:
            item.add_marker(skip)


@pytest.fixture(scope="session")
def services():
    from app.services import get_services
    return get_services()


class FakeTools:
    """Stands in for the day 16 MCP server in unit tests (the real one is used in test_api.py)."""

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
                out.append({"tool": tool, "result": {"title": "API project", "project_type": args["project_type"],
                                                     "items": [{"category": "scope", "item": "Agree the API contract",
                                                                "reason": "base"}]}})
            else:
                out.append({"tool": tool, "result": {"results": [
                    {"document": "security_guidelines", "section": "PII", "snippet": "Mask personal data.", "score": 3}]}})
        return out
