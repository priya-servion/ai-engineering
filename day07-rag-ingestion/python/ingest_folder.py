"""Ingest every .txt/.md/.pdf file in a folder (default: ../sample_docs).

    python ingest_folder.py
    python ingest_folder.py path/to/my/docs
"""
import sys
from pathlib import Path

from app.embeddings import OllamaClient
from app.ingestion import SUPPORTED
from app.rag import RagService
from app.vector_store import VectorStore

folder = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent.parent / "sample_docs")
rag = RagService(OllamaClient(), VectorStore())

for path in sorted(folder.iterdir()):
    if path.suffix.lower() in SUPPORTED:
        result = rag.ingest(path.name, path.read_bytes())
        print(f"{path.name}: {result['chunks']} chunks ({result['characters']} characters)")

print("\nIn the vector store now:")
for doc in rag.store.list_documents():
    print(f"  {doc['source']} - {doc['chunks']} chunks - id {doc['document_id']}")
