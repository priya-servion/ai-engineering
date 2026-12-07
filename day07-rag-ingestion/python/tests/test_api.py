"""API tests with a fake embedding model and an in-memory Qdrant,
so they run without Ollama or a Qdrant server."""
import hashlib
import math
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from app.ingestion import split_text
from app.main import app, get_rag
from app.rag import RagService
from app.vector_store import VectorStore

SAMPLE_DOCS = Path(__file__).resolve().parent.parent.parent / "sample_docs"


class FakeLLM:
    """Bag-of-words vectors: texts sharing words end up close together."""

    def embed(self, texts):
        vectors = []
        for text in texts:
            v = [0.0] * 64
            for word in re.findall(r"[a-z]+", text.lower()):
                v[int(hashlib.md5(word.encode()).hexdigest(), 16) % 64] += 1
            norm = math.sqrt(sum(x * x for x in v)) or 1
            vectors.append([x / norm for x in v])
        return vectors

    def generate(self, prompt):
        self.last_prompt = prompt
        return "fake answer"


@pytest.fixture
def client():
    rag = RagService(FakeLLM(), VectorStore(QdrantClient(":memory:")))
    app.dependency_overrides[get_rag] = lambda: rag
    yield TestClient(app)
    app.dependency_overrides.clear()


def upload(client, name):
    path = SAMPLE_DOCS / name
    return client.post("/documents", files={"file": (name, path.read_bytes(), "text/plain")})


def test_upload_creates_chunks(client):
    r = upload(client, "sample.txt")
    assert r.status_code == 201
    assert r.json()["chunks"] == 1  # 982 characters, under the 1000 chunk size
    docs = client.get("/documents").json()
    assert docs[0]["source"] == "sample.txt" and docs[0]["chunks"] == r.json()["chunks"]


def test_unsupported_file_is_rejected(client):
    r = client.post("/documents", files={"file": ("photo.png", b"...", "image/png")})
    assert r.status_code == 400


def test_search_returns_most_relevant_chunk(client):
    for name in ("sample.txt", "architecture.md", "account_help.md"):
        upload(client, name)
    r = client.post("/search", json={"question": "Which authentication does the application use?", "top_k": 2})
    results = r.json()["results"]
    assert len(results) == 2
    assert results[0]["source"] == "architecture.md"
    assert "OpenID Connect" in results[0]["text"]


def test_ask_puts_retrieved_context_in_prompt(client):
    upload(client, "sample.txt")
    r = client.post("/ask", json={"question": "What is llama.cpp?"})
    body = r.json()
    assert body["answer"] == "fake answer"
    assert any("llama.cpp" in s["text"] for s in body["sources"])
    rag = app.dependency_overrides[get_rag]()
    assert "llama.cpp library is a C/C++" in rag.llm.last_prompt
    assert rag.llm.last_prompt.strip().endswith("Answer:")


def test_delete_document(client):
    doc_id = upload(client, "account_help.md").json()["document_id"]
    assert client.delete(f"/documents/{doc_id}").status_code == 204
    assert client.get("/documents").json() == []
    assert client.delete(f"/documents/{doc_id}").status_code == 404


def test_validation_errors(client):
    assert client.post("/search", json={"question": "hi"}).status_code == 422
    assert client.post("/search", json={"question": "hello there", "top_k": 50}).status_code == 422


def test_chunks_respect_size_and_overlap():
    text = " ".join(f"word{i}" for i in range(600))
    chunks = split_text(text)
    assert all(len(c) <= 1000 for c in chunks)
    assert chunks[0][-100:].split()[-1] in chunks[1]  # overlapping text
