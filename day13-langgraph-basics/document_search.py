"""Tool 2 - document search over the Acme handbook (same PDF as days 9-11).

The handbook is split into its sections, and a keyword search (BM25) ranks them.
`topic` (from the requirement parser) narrows the search to the matching sections.
"""
import re
from functools import lru_cache
from pathlib import Path

from pypdf import PdfReader
from rank_bm25 import BM25Okapi

PDF_PATH = Path(__file__).resolve().parent.parent / "day09-rag-pipeline" / "data" / "acme_employee_handbook.pdf"
HEADING = re.compile(r"^Section \d+ - (.+?)(?: \(continued\))?\s*$", re.MULTILINE)
TOPIC_SECTIONS = {
    "leave": "Annual Leave",
    "remote_work": "Remote Work",
    "it_security": "IT Security",
    "expenses": "Expense Claims",
}
STOPWORDS = {"a", "an", "the", "of", "and", "or", "to", "in", "on", "for", "is", "are", "do", "does", "i",
             "my", "me", "can", "how", "what", "when", "it", "be", "with", "at", "need", "should", "this"}


def _tokens(text):
    return [w for w in re.findall(r"\w+", text.lower()) if w not in STOPWORDS]


@lru_cache(maxsize=1)
def load_sections():
    sections, current = [], "Introduction"
    for page_no, page in enumerate(PdfReader(PDF_PATH).pages, start=1):
        text, start = page.extract_text(), 0
        parts = []
        for m in HEADING.finditer(text):
            parts.append((current, text[start:m.start()]))
            current, start = m.group(1).strip(), m.start()
        parts.append((current, text[start:]))
        sections += [{"section": s, "page": page_no, "text": " ".join(body.split())} for s, body in parts if body.strip()]
    return sections


@lru_cache(maxsize=1)
def _index():
    return BM25Okapi([_tokens(s["text"]) for s in load_sections()])


def search_documents(query: str, topic: str | None = None, k: int = 2) -> dict:
    sections = load_sections()
    scores = _index().get_scores(_tokens(query))
    ranked = sorted(range(len(sections)), key=lambda i: scores[i], reverse=True)

    wanted = TOPIC_SECTIONS.get(topic or "")
    if wanted and any(wanted in sections[i]["section"] and scores[i] > 0 for i in ranked):
        ranked = [i for i in ranked if wanted in sections[i]["section"]]

    results = [{**sections[i], "score": round(float(scores[i]), 2)} for i in ranked[:k] if scores[i] > 0]
    if not results:
        return {"query": query, "results": [], "note": "Nothing in the handbook matches this."}
    return {"query": query, "results": results}
