from functools import lru_cache
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

from .config import TOP_K
from .embeddings import OllamaClient
from .rag import RagService
from .vector_store import VectorStore

app = FastAPI(title="RAG Ingestion and Retrieval API")


@lru_cache
def get_rag() -> RagService:
    return RagService(OllamaClient(), VectorStore())


RagDep = Annotated[RagService, Depends(get_rag)]


class Query(BaseModel):
    question: str = Field(min_length=3)
    top_k: int = Field(default=TOP_K, ge=1, le=10)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/documents", status_code=status.HTTP_201_CREATED)
async def upload_document(file: UploadFile, rag: RagDep):
    data = await file.read()
    try:
        return rag.ingest(file.filename, data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/documents")
def list_documents(rag: RagDep):
    return rag.store.list_documents()


@app.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: str, rag: RagDep):
    if not rag.store.delete_document(document_id):
        raise HTTPException(status_code=404, detail="Document not found")


@app.post("/search")
def search(query: Query, rag: RagDep):
    """Retrieval only: the most similar chunks, no LLM answer."""
    return {"question": query.question, "results": rag.search(query.question, query.top_k)}


@app.post("/ask")
def ask(query: Query, rag: RagDep):
    """Full RAG: retrieve chunks, add them to the prompt, generate an answer."""
    return rag.ask(query.question, query.top_k)
