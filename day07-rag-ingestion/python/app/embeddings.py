"""Calls to Ollama: embeddings (nomic-embed-text) and answers (llama3.2)."""
import httpx

from .config import CHAT_MODEL, EMBED_MODEL, OLLAMA_URL


class OllamaClient:
    def __init__(self, base_url=OLLAMA_URL, embed_model=EMBED_MODEL, chat_model=CHAT_MODEL):
        self.http = httpx.Client(base_url=base_url, timeout=300)
        self.embed_model = embed_model
        self.chat_model = chat_model

    def embed(self, texts: list[str]) -> list[list[float]]:
        r = self.http.post("/api/embed", json={"model": self.embed_model, "input": texts})
        r.raise_for_status()
        return r.json()["embeddings"]

    def generate(self, prompt: str) -> str:
        r = self.http.post(
            "/api/generate",
            json={"model": self.chat_model, "prompt": prompt, "stream": False, "options": {"temperature": 0.2}},
        )
        r.raise_for_status()
        return r.json()["response"]
