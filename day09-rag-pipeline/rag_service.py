"""RAG pipeline used by the API: same steps as source_aware_rag.py, wrapped in a class.

retriever -> context assembly -> grounded generation -> answer + source references
"""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from langchain_chroma import Chroma
from langchain_community.document_loaders import PyPDFLoader
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

load_dotenv()

DATA_DIR = Path(os.getenv("DATA_DIR", "data"))
CHUNK_SIZE = 500
CHUNK_OVERLAP = 100
EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

PROMPT = PromptTemplate(
    template="""You are a helpful assistant. Answer the question only using the context below.
Each chunk starts with its chunk number and page number.
- After every fact, cite where it came from, e.g. [Chunk 2, page 3].
- If the context does not contain the answer, reply exactly:
  "I don't know - the documents don't cover this."
- Do not use any outside knowledge.

Context:
{context}

Question:
{question}

Answer:""",
    input_variables=["context", "question"],
)


def get_llm():
    """Groq as in the video; LLM_PROVIDER=ollama runs it on a local model instead."""
    if os.getenv("LLM_PROVIDER", "groq").lower() == "ollama":
        from langchain_ollama import ChatOllama
        return ChatOllama(model=os.getenv("OLLAMA_MODEL", "llama3.2"), temperature=0)

    from langchain_groq import ChatGroq
    return ChatGroq(model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"), temperature=0)


@dataclass
class Source:
    chunk: int
    source: str
    page: int
    score: float
    content: str


class RagService:
    def __init__(self, data_dir: Path = DATA_DIR, llm=None):
        self.embeddings = HuggingFaceEmbeddings(model_name=EMBED_MODEL)
        self.vector_store = Chroma(collection_name="day9_rag", embedding_function=self.embeddings)
        self.splitter = RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
        self.chain = PROMPT | (llm or get_llm()) | StrOutputParser()
        self.files = []
        self.chunk_count = 0
        for pdf in sorted(Path(data_dir).glob("*.pdf")):
            self.add_pdf(pdf)

    def add_pdf(self, path: Path) -> int:
        pages = PyPDFLoader(str(path)).load()
        chunks = self.splitter.split_documents(pages)
        for c in chunks:
            c.metadata["source"] = Path(path).name  # keep only the file name, not the full path
        self.vector_store.add_documents(chunks)
        self.files.append(Path(path).name)
        self.chunk_count += len(chunks)
        return len(chunks)

    # 1. Retriever
    def retrieve(self, question: str, k: int = 3) -> list[Source]:
        results = self.vector_store.similarity_search_with_relevance_scores(question, k=k)
        return [
            Source(
                chunk=i + 1,
                source=doc.metadata.get("source", "PDF"),
                page=doc.metadata.get("page", 0) + 1,  # PyPDFLoader pages start at 0
                score=round(score, 3),
                content=doc.page_content,
            )
            for i, (doc, score) in enumerate(results)
        ]

    # 2. Context assembly
    @staticmethod
    def build_context(sources: list[Source]) -> str:
        return "\n\n".join(
            f"[Chunk {s.chunk} | {s.source} | page {s.page}]\n{s.content}" for s in sources
        )

    # 3. Grounded generation
    def ask(self, question: str, k: int = 3) -> dict:
        sources = self.retrieve(question, k)
        context = self.build_context(sources)
        answer = self.chain.invoke({"context": context, "question": question})
        return {"question": question, "answer": answer.strip(), "sources": sources}
