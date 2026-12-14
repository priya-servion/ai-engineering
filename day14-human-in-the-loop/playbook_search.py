"""Keyword (BM25) search over the sections of knowledge/playbook.md."""
import re
from functools import lru_cache
from pathlib import Path

from rank_bm25 import BM25Okapi

PLAYBOOK = Path(__file__).resolve().parent / "knowledge" / "playbook.md"
STOPWORDS = {"a", "an", "the", "of", "and", "or", "to", "in", "on", "for", "is", "are", "we", "our",
             "it", "be", "with", "that", "this", "should", "must", "need", "can", "will"}


def _tokens(text):
    return [w for w in re.findall(r"\w+", text.lower()) if w not in STOPWORDS]


@lru_cache(maxsize=1)
def load_sections():
    parts = re.split(r"^## ", PLAYBOOK.read_text(encoding="utf-8"), flags=re.MULTILINE)[1:]
    sections = []
    for part in parts:
        title, _, body = part.partition("\n")
        sections.append({"section": title.strip(), "text": " ".join(body.split())})
    return sections


@lru_cache(maxsize=1)
def _index():
    return BM25Okapi([_tokens(s["section"] + " " + s["text"]) for s in load_sections()])


def search_playbook(query: str, k: int = 3) -> list[dict]:
    sections = load_sections()
    scores = _index().get_scores(_tokens(query))
    best = sorted(range(len(sections)), key=lambda i: scores[i], reverse=True)[:k]
    return [{**sections[i], "score": round(float(scores[i]), 2)} for i in best if scores[i] > 0]
