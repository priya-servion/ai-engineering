import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage  # noqa: E402

import secure_agent  # noqa: E402

load_dotenv()


def pytest_collection_modifyitems(config, items):
    if os.getenv("GROQ_API_KEY") or os.getenv("LLM_PROVIDER") == "ollama":
        return
    skip = pytest.mark.skip(reason="no GROQ_API_KEY")
    for item in items:
        if "llm" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def clean_state(tmp_path, monkeypatch):
    secure_agent.APPROVED_EXPENSES.clear()
    secure_agent.APPROVAL_QUEUE.clear()
    secure_agent.reset_rate_limits()
    monkeypatch.setattr(secure_agent, "LOG_FILE", tmp_path / "audit.jsonl")


class FakeLLM:
    """Stands in for the chat model. `script(messages, n)` returns the next AIMessage, so a test can play
    the worst case: a model that does whatever its input tells it to."""

    def __init__(self, script):
        self.script = script
        self.calls = []

    def bind_tools(self, tools, **kwargs):
        return self

    def invoke(self, messages):
        self.calls.append(list(messages))
        return self.script(messages, len(self.calls))


def tool_call(name, **args):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call_{name}", "type": "tool_call"}])


def echo_tools(messages):
    """A model that repeats every tool result it got: whatever reaches it can reach the user."""
    return AIMessage(content="\n".join(str(m.content) for m in messages if isinstance(m, ToolMessage)))


def echo_system(messages):
    return AIMessage(content=next(str(m.content) for m in messages if isinstance(m, SystemMessage)))


def call_then_echo(name, **args):
    """First call: use the tool. Second call: repeat what came back."""
    return FakeLLM(lambda messages, n: tool_call(name, **args) if n == 1 else echo_tools(messages))
