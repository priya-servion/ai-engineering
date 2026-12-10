"""The Day 9 RAG pipeline, made configurable so different settings can be compared.

Knowledge source: the Acme handbook PDF from day09-rag-pipeline/data.
"""
import os
import uuid
from pathlib import Path

from dotenv import load_dotenv
from langchain_chroma import Chroma
from langchain_community.document_loaders import PyPDFLoader
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

load_dotenv()

PDF_PATH = Path(__file__).resolve().parent.parent / "day09-rag-pipeline" / "data" / "acme_employee_handbook.pdf"
EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"

# Settings compared in the evaluation
CONFIGS = {
    "baseline": {"chunk_size": 500, "chunk_overlap": 100, "k": 3, "rerank": False},      # Day 9 setup
    "small_chunks": {"chunk_size": 250, "chunk_overlap": 50, "k": 3, "rerank": False},
    "rerank": {"chunk_size": 500, "chunk_overlap": 100, "k": 3, "rerank": True, "fetch_k": 10},
}

PROMPT = PromptTemplate.from_template(
    """Answer the question only using the context below.
Cite the page for each fact, e.g. [page 2].
If the context does not contain the answer, reply: "I don't know - the documents don't cover this."

Context:
{context}

Question:
{question}

Answer:"""
)


def get_llm():
    if os.getenv("LLM_PROVIDER", "groq").lower() == "ollama":
        from langchain_ollama import ChatOllama
        return ChatOllama(model=os.getenv("OLLAMA_MODEL", "llama3.2"), temperature=0)

    from langchain_groq import ChatGroq
    return ChatGroq(model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"), temperature=0)


def get_embeddings():
    return HuggingFaceEmbeddings(model_name=EMBED_MODEL)


class RagPipeline:
    def __init__(self, chunk_size, chunk_overlap, k, rerank=False, fetch_k=10, embeddings=None, llm=None):
        self.k = k
        self.fetch_k = fetch_k
        self.reranker = None
        if rerank:
            from sentence_transformers import CrossEncoder
            self.reranker = CrossEncoder(RERANK_MODEL)

        pages = PyPDFLoader(str(PDF_PATH)).load()
        splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        self.chunks = splitter.split_documents(pages)
        self.store = Chroma.from_documents(
            self.chunks,
            embeddings or get_embeddings(),
            collection_name=f"eval_{uuid.uuid4().hex[:8]}",  # fresh collection for each config
        )
        self.llm = llm
        self.chain = None

    def retrieve(self, question):
        """Returns the top-k chunks as [{"page": int, "text": str}], best first."""
        if self.reranker is None:
            docs = self.store.similarity_search(question, k=self.k)
        else:
            # Fetch more candidates by vector similarity, then let the cross-encoder pick the best k
            candidates = self.store.similarity_search(question, k=self.fetch_k)
            scores = self.reranker.predict([(question, d.page_content) for d in candidates])
            ranked = sorted(zip(candidates, scores), key=lambda x: x[1], reverse=True)
            docs = [d for d, _ in ranked[: self.k]]
        return [{"page": d.metadata.get("page", 0) + 1, "text": d.page_content} for d in docs]

    def answer(self, question, contexts):
        if self.chain is None:
            self.chain = PROMPT | (self.llm or get_llm()) | StrOutputParser()
        context = "\n\n".join(f"[page {c['page']}]\n{c['text']}" for c in contexts)
        return self.chain.invoke({"context": context, "question": question}).strip()
