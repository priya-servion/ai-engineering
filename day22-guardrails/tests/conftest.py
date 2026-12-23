import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402
from langchain_core.messages import AIMessage, ToolMessage  # noqa: E402

import tools  # noqa: E402

load_dotenv()


def pytest_collection_modifyitems(config, items):
    if os.getenv("GROQ_API_KEY") or os.getenv("LLM_PROVIDER") == "ollama":
        return
    skip = pytest.mark.skip(reason="no GROQ_API_KEY")
    for item in items:
        if "llm" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def no_change_requests():
    tools.CHANGE_REQUESTS.clear()


class FakeLLM:
    """Stands in for the chat model; `script(messages, n)` returns the next reply. Records the tools it was offered."""

    def __init__(self, script):
        self.script = script
        self.calls = 0
        self.offered = []

    def bind_tools(self, specs, **kwargs):
        self.offered.append([s["function"]["name"] for s in specs])
        return self

    def invoke(self, messages):
        self.calls += 1
        return self.script(messages, self.calls)


def tool_call(name, **args):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call_{name}", "type": "tool_call"}])


def tool_results(messages):
    return [str(m.content) for m in messages if isinstance(m, ToolMessage)]
