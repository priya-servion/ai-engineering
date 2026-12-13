"""RAG v1 API.

    fastapi dev api.py   ->  http://127.0.0.1:8000/docs
"""
import os
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel, Field

from rag_v1 import RagV1

rag: RagV1 | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global rag
    rag = RagV1(strategy=os.getenv("CHUNKING", "recursive"))
    yield


app = FastAPI(title="Day 11 - RAG v1", lifespan=lifespan)


class Question(BaseModel):
    question: str = Field(min_length=3, examples=["How many days can I work from home?"])
    category: Literal["hr", "it", "finance", "general"] | None = None


class Source(BaseModel):
    source: str
    page: int
    section: str
    category: str
    score: float | None
    text: str


class Answer(BaseModel):
    question: str
    status: Literal["answered", "no_answer", "fallback"]
    answer: str
    retrieval: str
    sources: list[Source]


@app.get("/health")
def health():
    return {"status": "ok", "chunks": len(rag.chunks), "threshold": rag.threshold}


@app.post("/ask", response_model=Answer)
def ask(body: Question):
    return rag.ask(body.question, body.category)
