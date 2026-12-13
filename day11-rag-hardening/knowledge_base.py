"""Loads the handbook, tags every section with metadata and chunks it with different strategies.

Same knowledge base as Day 9 / Day 10: day09-rag-pipeline/data/acme_employee_handbook.pdf
"""
import re
from pathlib import Path

from langchain_community.document_loaders import PyPDFLoader
from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import CharacterTextSplitter, RecursiveCharacterTextSplitter

ROOT = Path(__file__).resolve().parent.parent
PDF_PATH = ROOT / "day09-rag-pipeline" / "data" / "acme_employee_handbook.pdf"
EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

CHUNK_SIZE = 300
CHUNK_OVERLAP = 50

# section title -> category, used for metadata filters
CATEGORIES = {
    "Annual Leave": "hr",
    "Remote Work": "hr",
    "IT Security": "it",
    "Expense Claims": "finance",
}
HEADING = re.compile(r"^Section \d+ - (.+?)(?: \(continued\))?\s*$", re.MULTILINE)


def get_embeddings():
    return HuggingFaceEmbeddings(model_name=EMBED_MODEL)


def category_for(section):
    return next((cat for title, cat in CATEGORIES.items() if title in section), "general")


def load_sections():
    """One Document per section per page, with source / page / section / category metadata."""
    sections = []
    current = "Introduction"
    for page in PyPDFLoader(str(PDF_PATH)).load():
        text = page.page_content
        parts, start = [], 0
        for m in HEADING.finditer(text):
            parts.append((current, text[start:m.start()]))
            current = m.group(1).strip()
            start = m.start()  # keep the heading with its section
        parts.append((current, text[start:]))

        for section, body in parts:
            if body.strip():
                sections.append(Document(
                    page_content=body.strip(),
                    metadata={
                        "source": PDF_PATH.name,
                        "page": page.metadata.get("page", 0) + 1,
                        "section": section,
                        "category": category_for(section),
                    },
                ))
    return sections


# --- chunking strategies -----------------------------------------------------------

def fixed_size_chunks(docs, embeddings=None):
    """Cuts every CHUNK_SIZE characters, ignoring words and sentences. No overlap."""
    splitter = CharacterTextSplitter(separator="", chunk_size=CHUNK_SIZE, chunk_overlap=0)
    return splitter.split_documents(docs)


def paragraph_chunks(docs, embeddings=None):
    """One chunk per paragraph (blank line). In this handbook every section is a single
    paragraph, so this is one chunk per section."""
    splitter = CharacterTextSplitter(separator="\n\n", chunk_size=1000, chunk_overlap=0)
    return splitter.split_documents(docs)


def recursive_chunks(docs, embeddings=None):
    """Tries paragraph -> line -> sentence -> word boundaries before cutting."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    return splitter.split_documents(docs)


def semantic_chunks(docs, embeddings):
    """Splits where the meaning changes: embeds each sentence and breaks at big similarity drops."""
    from langchain_experimental.text_splitter import SemanticChunker

    splitter = SemanticChunker(embeddings, breakpoint_threshold_type="percentile")
    return splitter.split_documents(docs)


STRATEGIES = {
    "fixed": fixed_size_chunks,
    "paragraph": paragraph_chunks,
    "recursive": recursive_chunks,
    "semantic": semantic_chunks,
}


def build_chunks(strategy, embeddings):
    chunks = STRATEGIES[strategy](load_sections(), embeddings)
    for i, c in enumerate(chunks):
        c.metadata["chunk_id"] = f"{strategy}-{i}"
    return chunks
