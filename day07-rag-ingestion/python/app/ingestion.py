"""Ingestion pipeline: read a document -> split into chunks.

Embedding and storing happen in vector_store.py.
"""
import io
from pathlib import Path

from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from .config import CHUNK_OVERLAP, CHUNK_SIZE

SUPPORTED = {".txt", ".md", ".pdf"}

splitter = RecursiveCharacterTextSplitter(
    chunk_size=CHUNK_SIZE,
    chunk_overlap=CHUNK_OVERLAP,
    length_function=len,
)


def extract_text(filename: str, data: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED:
        raise ValueError(f"Unsupported file type '{suffix}'. Use .txt, .md or .pdf")
    if suffix == ".pdf":
        reader = PdfReader(io.BytesIO(data))
        return "\n\n".join(page.extract_text() or "" for page in reader.pages)
    return data.decode("utf-8")


def split_text(text: str) -> list[str]:
    return [chunk for chunk in splitter.split_text(text) if chunk.strip()]
