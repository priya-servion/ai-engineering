"""Shared fixtures. The expensive ones (embeddings, LLM answers) are built once per test session."""
import json
import os
from pathlib import Path

import pytest
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def llm_available():
    return bool(os.getenv("GROQ_API_KEY")) or os.getenv("LLM_PROVIDER", "").lower() == "ollama"


def pytest_collection_modifyitems(config, items):
    skip_llm = pytest.mark.skip(reason="no GROQ_API_KEY (and LLM_PROVIDER is not ollama)")
    skip_emb = pytest.mark.skip(reason="SKIP_EMBEDDINGS=1")
    for item in items:
        if "llm" in item.keywords and not llm_available():
            item.add_marker(skip_llm)
        if "embeddings" in item.keywords and os.getenv("SKIP_EMBEDDINGS") == "1":
            item.add_marker(skip_emb)


@pytest.fixture(scope="session")
def golden():
    return json.loads((ROOT / "golden_dataset.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def tool_cases():
    return json.loads((ROOT / "tool_cases.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def llm():
    from rag_pipeline import get_llm
    return get_llm()


@pytest.fixture(scope="session")
def pipeline():
    from rag_pipeline import CONFIGS, RagPipeline
    return RagPipeline(**CONFIGS["baseline"])


@pytest.fixture(scope="session")
def baseline_answers(pipeline, golden):
    """Every golden question answered once by the baseline pipeline: {id: (chunks, answer)}."""
    out = {}
    for item in golden:
        chunks = pipeline.retrieve(item["question"])
        out[item["id"]] = (chunks, pipeline.answer(item["question"], chunks))
    return out
