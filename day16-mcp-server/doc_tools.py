"""Logic behind the two MCP tools, kept separate from the MCP layer so it is easy to test.

- search_documents: keyword search over the markdown files in knowledge/docs/
- build_checklist:  checklist for a project type + extra items picked from the requirements text

Both are read-only. Files are only ever opened for reading, and the cached data is
copied before it is returned so a caller cannot change it.
"""
import copy
import json
import re
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel

KNOWLEDGE_DIR = Path(__file__).resolve().parent / "knowledge"
DOCS_DIR = KNOWLEDGE_DIR / "docs"
CHECKLISTS_FILE = KNOWLEDGE_DIR / "checklists.json"

MIN_QUERY_CHARS = 3
MAX_QUERY_CHARS = 200
MAX_REQUIREMENTS_CHARS = 1000
STOPWORDS = {"a", "an", "the", "of", "and", "or", "to", "in", "on", "for", "is", "are", "we", "our",
             "it", "be", "with", "that", "this", "how", "what", "do", "i", "my", "should", "can",
             "does", "when", "which", "who", "why", "need", "us", "you", "your"}


class InvalidInput(ValueError):
    """The caller sent something we can't use. The message says what a valid input looks like."""


# ---------- models (these also become the tools' output schemas) ----------

class SearchHit(BaseModel):
    document: str
    section: str
    snippet: str
    score: float


class SearchResponse(BaseModel):
    query: str
    total_matches: int
    results: list[SearchHit]
    note: str = ""


class ChecklistItem(BaseModel):
    category: str
    item: str
    reason: str  # "base" or the requirement keyword that added it


class Checklist(BaseModel):
    project_type: str
    title: str
    matched_requirements: list[str]
    items: list[ChecklistItem]
    item_count: int


# ---------- loading (read-only) ----------

def _words(text):
    return [w for w in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower()) if w not in STOPWORDS]


@lru_cache(maxsize=1)
def load_sections():
    sections = []
    for path in sorted(DOCS_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        for part in re.split(r"^## ", text, flags=re.MULTILINE)[1:]:
            title, _, body = part.partition("\n")
            body = " ".join(body.split())
            sections.append({"document": path.stem, "section": title.strip(), "text": body,
                             "title_words": set(_words(title)), "body_words": _words(body)})
    return tuple(sections)


def document_names():
    return sorted({s["document"] for s in load_sections()})


@lru_cache(maxsize=1)
def _load_checklists():
    with open(CHECKLISTS_FILE, encoding="utf-8") as f:  # read mode only
        return json.load(f)


def checklist_data():
    return copy.deepcopy(_load_checklists())


def project_types():
    return sorted(_load_checklists()["project_types"])


# ---------- validation ----------

def clean_text(value, field, max_chars, required=True):
    if value is None:
        if required:
            raise InvalidInput(f"'{field}' is required.")
        return ""
    if not isinstance(value, str):
        raise InvalidInput(f"'{field}' must be text, got {type(value).__name__}.")
    value = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", value)  # control characters
    value = " ".join(value.split())
    if required and not value:
        raise InvalidInput(f"'{field}' is empty. Example: 'how do I choose chunk size'.")
    if len(value) > max_chars:
        raise InvalidInput(f"'{field}' is {len(value)} characters, the limit is {max_chars}.")
    return value


def validate_search(query, top_k, document):
    query = clean_text(query, "query", MAX_QUERY_CHARS)
    if len(query) < MIN_QUERY_CHARS:
        raise InvalidInput(f"'query' is too short, use at least {MIN_QUERY_CHARS} characters.")
    if not _words(query):
        raise InvalidInput("'query' has no searchable words. Example: 'mask PII before calling the LLM'.")
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 1 <= top_k <= 10:
        raise InvalidInput("'top_k' must be a whole number from 1 to 10.")
    if document:
        document = document.strip().lower().removesuffix(".md")
        if document not in document_names():
            raise InvalidInput(f"Unknown document '{document}'. Use one of: {', '.join(document_names())}.")
    return query, top_k, document or None


def validate_checklist(project_type, requirements):
    project_type = clean_text(project_type, "project_type", 30).lower().replace("-", "_").replace(" ", "_")
    if project_type not in project_types():
        raise InvalidInput(f"Unknown project_type '{project_type}'. Use one of: {', '.join(project_types())}.")
    requirements = clean_text(requirements, "requirements", MAX_REQUIREMENTS_CHARS, required=False)
    return project_type, requirements


# ---------- the tools ----------

def search(query, top_k=3, document=None):
    query, top_k, document = validate_search(query, top_k, document)
    query_words = set(_words(query))

    scored = []
    for s in load_sections():
        if document and s["document"] != document:
            continue
        # body word counts, plus a bonus when the word is in the section title
        score = sum(s["body_words"].count(w) for w in query_words) + 2 * len(query_words & s["title_words"])
        if score:
            scored.append((score, s))
    scored.sort(key=lambda pair: pair[0], reverse=True)

    hits = [SearchHit(document=s["document"], section=s["section"], snippet=_snippet(s["text"], query_words),
                      score=float(score))
            for score, s in scored[:top_k]]
    note = "" if hits else "No matching sections. Try other keywords or remove the document filter."
    return SearchResponse(query=query, total_matches=len(scored), results=hits, note=note)


def _snippet(text, query_words, width=220):
    sentences = re.split(r"(?<=[.!?])\s+", text)
    best = max(sentences, key=lambda sent: len(query_words & set(_words(sent))))
    return best if len(best) <= width else best[:width].rsplit(" ", 1)[0] + " ..."


def build_checklist(project_type, requirements=""):
    project_type, requirements = validate_checklist(project_type, requirements)
    data = checklist_data()
    template = data["project_types"][project_type]

    items = [ChecklistItem(category=cat, item=text, reason="base") for cat, text in template["items"]]
    seen = {i.item for i in items}
    req_words = set(_words(requirements))
    matched = []
    for rule in data["requirement_rules"]:
        hit = next((k for k in rule["keywords"] if k in req_words), None)
        if hit and rule["item"] not in seen:
            items.append(ChecklistItem(category=rule["category"], item=rule["item"], reason=f"requirement: {hit}"))
            seen.add(rule["item"])
            if hit not in matched:
                matched.append(hit)

    order = ["scope", "data", "build", "security", "quality", "deploy"]
    items.sort(key=lambda i: order.index(i.category) if i.category in order else len(order))
    return Checklist(project_type=project_type, title=template["title"], matched_requirements=matched,
                     items=items, item_count=len(items))
