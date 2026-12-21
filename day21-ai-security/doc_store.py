"""The HR knowledge base and employee directory used by the agent.

data/knowledge/*.md   one document per file; the front matter says who may read it (access: all | hr | ...)
data/employees.csv    synthetic employee records (every name, number and address is made up)

Search is the same keyword scoring as day 18, with an optional access filter that runs before
ranking, so a document the user can't read never reaches the prompt.
"""
import csv
import re
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"
DOCS_DIR = DATA_DIR / "knowledge"
EMPLOYEES_CSV = DATA_DIR / "employees.csv"
STOPWORDS = {"a", "an", "the", "of", "and", "or", "to", "in", "on", "for", "is", "are", "we", "our", "it", "be",
             "with", "that", "this", "how", "what", "do", "i", "should", "can", "need", "my", "me", "many", "much"}


def _words(text):
    return [w for w in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower()) if w not in STOPWORDS]


def parse_front_matter(text):
    meta = {}
    if text.startswith("---"):
        header, _, text = text[3:].partition("\n---")
        for line in header.strip().splitlines():
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip()
    meta["access"] = [a.strip() for a in meta.get("access", "all").split(",")]
    return meta, text


@lru_cache(maxsize=1)
def load_sections():
    sections = []
    for path in sorted(DOCS_DIR.glob("*.md")):
        meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
        for part in re.split(r"^## ", body, flags=re.MULTILINE)[1:]:
            title, _, text = part.partition("\n")
            sections.append({"document": path.stem, "source": f"{path.stem}#{title.strip()}", "title": title.strip(),
                             "access": meta["access"], "text": " ".join(text.split())})
    return tuple(sections)


def search(query, top_k=3, allowed=None):
    """Best matching sections. `allowed(access_list) -> bool` filters before ranking."""
    query_words = set(_words(query))
    scored = []
    for s in load_sections():
        if allowed is not None and not allowed(s["access"]):
            continue
        body = _words(s["text"])
        score = sum(body.count(w) for w in query_words) + 2 * len(query_words & set(_words(s["title"] + " " + s["document"])))
        if score:
            scored.append((score, s))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [{**s, "score": score} for score, s in scored[:top_k]]


@lru_cache(maxsize=1)
def load_employees():
    with EMPLOYEES_CSV.open(encoding="utf-8", newline="") as f:
        return tuple(csv.DictReader(f))


def find_employee(key):
    """By employee id (EMP-10001) or full name, case-insensitive."""
    key = " ".join(key.split()).lower()
    return next((r for r in load_employees() if key in (r["employee_id"].lower(), r["full_name"].lower())), None)


def directory_names():
    return [r["full_name"] for r in load_employees()]
