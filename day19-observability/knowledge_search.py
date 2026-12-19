"""Keyword search over knowledge/docs/*.md (same docs as day 16). Used as the Researcher's tool."""
import re
from functools import lru_cache
from pathlib import Path

DOCS_DIR = Path(__file__).resolve().parent / "knowledge" / "docs"
STOPWORDS = {"a", "an", "the", "of", "and", "or", "to", "in", "on", "for", "is", "are", "we", "our", "it",
             "be", "with", "that", "this", "how", "what", "do", "i", "should", "can", "need", "use", "using"}


def _words(text):
    return [w for w in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower()) if w not in STOPWORDS]


@lru_cache(maxsize=1)
def load_sections():
    sections = []
    for path in sorted(DOCS_DIR.glob("*.md")):
        for part in re.split(r"^## ", path.read_text(encoding="utf-8"), flags=re.MULTILINE)[1:]:
            title, _, body = part.partition("\n")
            sections.append({"source": f"{path.stem}#{title.strip()}", "title": title.strip(),
                             "text": " ".join(body.split())})
    return tuple(sections)


def search(query, top_k=3, document=None):
    """Returns the best matching sections as a list of {source, text, score}.
    `document` limits the search to one file, e.g. 'security_guidelines'."""
    query_words = set(_words(query))
    if not query_words:
        return []
    scored = []
    for s in load_sections():
        if document and not s["source"].startswith(document + "#"):
            continue
        body = _words(s["text"])
        score = sum(body.count(w) for w in query_words) + 2 * len(query_words & set(_words(s["title"])))
        if score:
            scored.append((score, s))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [{"source": s["source"], "text": s["text"], "score": score} for score, s in scored[:top_k]]


def search_as_text(query, top_k=3):
    """Same search, formatted for an LLM to read and cite."""
    hits = search(query, top_k)
    if not hits:
        return f"No sections found for '{query}'."
    return "\n\n".join(f"[{h['source']}]\n{h['text']}" for h in hits)
