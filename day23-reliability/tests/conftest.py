import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402

from reliability import tracking  # noqa: E402

load_dotenv()


def pytest_collection_modifyitems(config, items):
    if os.getenv("GROQ_API_KEY") or os.getenv("LLM_PROVIDER") == "ollama":
        return
    skip = pytest.mark.skip(reason="no GROQ_API_KEY")
    for item in items:
        if "llm" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(autouse=True)
def logs_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(tracking, "LOG_DIR", tmp_path / "logs")


class FakeClock:
    """time.monotonic + time.sleep that don't really wait."""

    def __init__(self):
        self.now = 1000.0
        self.slept = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


@pytest.fixture
def clock():
    return FakeClock()
