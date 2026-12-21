"""The handbook PDF split into its numbered sections. Used by the agent tools and the tests."""
import re
from functools import lru_cache
from pathlib import Path

from pypdf import PdfReader

PDF_PATH = Path(__file__).resolve().parent / "data" / "acme_employee_handbook.pdf"
# headings are on their own line in the extracted text (checked on day 11)
HEADING = re.compile(r"^Section (\d+) - (.+?)(?: \(continued\))?\s*$")


@lru_cache(maxsize=1)
def load_pages():
    return [page.extract_text() or "" for page in PdfReader(str(PDF_PATH)).pages]


@lru_cache(maxsize=1)
def load_sections():
    """{"Introduction": {...}, "Annual Leave": {"number": 1, "pages": [1], "text": ...}, ...}
    A '(continued)' heading on the next page is merged into the section with the same number."""
    by_number = {0: {"title": "Introduction", "number": 0, "pages": [], "lines": []}}
    current = 0
    for page_no, text in enumerate(load_pages(), start=1):
        for line in text.splitlines():
            m = HEADING.match(line.strip())
            if m:
                current = int(m.group(1))
                by_number.setdefault(current, {"title": m.group(2).strip(), "number": current, "pages": [],
                                               "lines": []})
                continue
            if line.strip():
                section = by_number[current]
                section["lines"].append(line.strip())
                if page_no not in section["pages"]:
                    section["pages"].append(page_no)

    sections = {}
    for s in sorted(by_number.values(), key=lambda s: s["number"]):
        sections[s["title"]] = {"title": s["title"], "number": s["number"], "pages": s["pages"],
                                "text": " ".join(" ".join(s["lines"]).split())}
    return sections


def section_titles():
    return [t for t in load_sections() if t != "Introduction"]
