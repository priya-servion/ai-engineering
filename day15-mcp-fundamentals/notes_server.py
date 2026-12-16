"""My own sample MCP server: read-only access to my AI engineering notes (knowledge/playbook.md).

The same notes the day 14 agent used, but now any MCP host can use them without
me writing a new integration for it.

Tools      search_notes, get_section
Resources  notes://sections, notes://section/{slug}
Prompt     explain_topic

It only reads one local file: no network, no writes, no shell. That keeps it
"trusted" for the sandbox exercise.
"""
import re
import sys
from pathlib import Path

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ResourceNotFoundError, ToolError

NOTES_FILE = Path(__file__).resolve().parent / "knowledge" / "playbook.md"
STOPWORDS = {"a", "an", "the", "of", "and", "or", "to", "in", "on", "for", "is", "are", "we",
             "it", "be", "with", "that", "this", "how", "what", "do", "i", "my", "should"}

mcp = MCPServer(
    "AI Engineering Notes",
    instructions="Read-only search over my AI engineering notes. Use search_notes first, then get_section.",
)


def log(msg):
    # stdout is the protocol channel for stdio servers, so anything else goes to stderr
    print(f"[notes_server] {msg}", file=sys.stderr)


def slugify(title):
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def load_sections():
    parts = re.split(r"^## ", NOTES_FILE.read_text(encoding="utf-8"), flags=re.MULTILINE)[1:]
    sections = []
    for part in parts:
        title, _, body = part.partition("\n")
        sections.append({"title": title.strip(), "slug": slugify(title), "text": body.strip()})
    return sections


def words(text):
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS}


def find_section(name):
    for s in load_sections():
        if name.strip().lower() in (s["title"].lower(), s["slug"]):
            return s
    return None


@mcp.tool()
def search_notes(query: str, top_k: int = 3) -> list[dict]:
    """Search my AI engineering notes by keywords.

    Returns the best matching sections with a short preview and a score
    (number of query words found). Use get_section to read a whole section.
    """
    query_words = words(query)
    hits = []
    for s in load_sections():
        score = len(query_words & words(s["title"] + " " + s["text"]))
        if score:
            hits.append({"title": s["title"], "slug": s["slug"], "score": score,
                         "preview": " ".join(s["text"].split())[:160]})
    hits.sort(key=lambda h: h["score"], reverse=True)
    log(f"search_notes({query!r}) -> {len(hits)} hits")
    return hits[:max(1, min(top_k, 5))]


@mcp.tool()
def get_section(title: str) -> str:
    """Return the full text of one notes section, by its title or slug (e.g. 'Chunking' or 'human-approval')."""
    section = find_section(title)
    if section is None:
        available = ", ".join(s["title"] for s in load_sections())
        raise ToolError(f"No section called {title!r}. Available: {available}")
    return f"## {section['title']}\n\n{section['text']}"


@mcp.resource("notes://sections", mime_type="text/plain")
def list_sections() -> str:
    """All section titles with their slugs, one per line."""
    return "\n".join(f"{s['slug']}: {s['title']}" for s in load_sections())


@mcp.resource("notes://section/{slug}", mime_type="text/markdown")
def section_resource(slug: str) -> str:
    """One notes section as markdown."""
    section = find_section(slug)
    if section is None:
        raise ResourceNotFoundError(f"Unknown section slug: {slug}")
    return f"## {section['title']}\n\n{section['text']}"


@mcp.prompt()
def explain_topic(topic: str, audience: str = "a new team member") -> str:
    """Explain a topic from the notes to someone, using only what the notes say."""
    return (
        f"Explain '{topic}' to {audience}.\n"
        "First call search_notes to find the relevant sections, then get_section to read them.\n"
        "Only use what the notes say and mention which section each point comes from. "
        "If the notes do not cover it, say so."
    )


if __name__ == "__main__":
    log(f"serving {len(load_sections())} sections from {NOTES_FILE.name}")
    mcp.run()
