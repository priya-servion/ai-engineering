"""RAG API.

    fastapi dev api.py      ->  http://127.0.0.1:8000/docs
"""
import shutil
from pathlib import Path
from dataclasses import asdict
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, UploadFile
from pydantic import BaseModel, Field

from rag_service import DATA_DIR, RagService

rag: RagService | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global rag
    rag = RagService()  # loads and indexes every PDF in data/
    yield


app = FastAPI(title="Day 9 - Source-aware RAG API", lifespan=lifespan)


class Question(BaseModel):
    question: str = Field(min_length=3, examples=["How many days of annual leave do I get?"])
    top_k: int = Field(default=3, ge=1, le=10)


class SourceOut(BaseModel):
    chunk: int
    source: str
    page: int
    score: float
    content: str


class Answer(BaseModel):
    question: str
    answer: str
    sources: list[SourceOut]


class Retrieved(BaseModel):
    question: str
    context: str
    sources: list[SourceOut]


@app.get("/health")
def health():
    return {"status": "ok", "files": rag.files, "chunks": rag.chunk_count}


@app.post("/retrieve", response_model=Retrieved)
def retrieve(body: Question):
    """Only the retriever + context assembly - shows exactly what the LLM would see."""
    sources = rag.retrieve(body.question, body.top_k)
    return {
        "question": body.question,
        "context": rag.build_context(sources),
        "sources": [asdict(s) for s in sources],
    }


@app.post("/ask", response_model=Answer)
def ask(body: Question):
    """Full RAG: retrieve, assemble context, generate a grounded answer with sources."""
    result = rag.ask(body.question, body.top_k)
    result["sources"] = [asdict(s) for s in result["sources"]]
    return result


@app.post("/documents", status_code=201)
def upload(file: UploadFile):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")
    path = DATA_DIR / Path(file.filename).name  # drop any folder parts from the name
    with path.open("wb") as f:
        shutil.copyfileobj(file.file, f)
    chunks = rag.add_pdf(path)
    return {"file": file.filename, "chunks": chunks}
