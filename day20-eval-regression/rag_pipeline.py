"""The day 9 / day 10 RAG pipeline, with versioned prompts so a prompt change can be regression-tested.

A config = retrieval settings + prompt version. "baseline" is the day 10 setup.
The two candidates each change one thing, so a regression can be traced to that change.
"""
import os
import uuid
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from langchain_chroma import Chroma
from langchain_community.document_loaders import PyPDFLoader
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pydantic import BaseModel, Field

load_dotenv()

PDF_PATH = Path(__file__).resolve().parent / "data" / "acme_employee_handbook.pdf"
EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REFUSAL = "I don't know - the documents don't cover this."

PROMPTS = {
    # day 10 prompt: grounded, cites pages, refuses when the context has no answer
    "v1": f"""Answer the question only using the context below.
Cite the page for each fact, e.g. [page 2].
If the context does not contain the answer, reply: "{REFUSAL}"

Context:
{{context}}

Question:
{{question}}

Answer:""",
    # a "friendlier" rewrite someone might try: no citation rule, no refusal rule, more helpful tone
    "v2": """You are a friendly HR assistant. Use the context below to help the employee.
Give a complete and helpful answer.

Context:
{context}

Question:
{question}

Answer:""",
}

CONFIGS = {
    "baseline": {"chunk_size": 500, "chunk_overlap": 100, "k": 3, "prompt": "v1"},
    "candidate_prompt": {"chunk_size": 500, "chunk_overlap": 100, "k": 3, "prompt": "v2"},      # prompt change
    "candidate_retrieval": {"chunk_size": 250, "chunk_overlap": 0, "k": 2, "prompt": "v1"},     # retrieval change
}


class StructuredAnswer(BaseModel):
    """The JSON shape for structured answers (schema test: json_schemas/structured_answer.schema.json)."""
    answer: str = Field(description="The answer, only from the context")
    cited_pages: list[int] = Field(description="Pages the answer comes from; empty if not answerable")
    answerable: bool = Field(description="False if the context does not contain the answer")
    confidence: Literal["high", "medium", "low"]


def get_llm(model=None):
    if os.getenv("LLM_PROVIDER", "groq").lower() == "ollama":
        from langchain_ollama import ChatOllama
        return ChatOllama(model=model or os.getenv("OLLAMA_MODEL", "llama3.2"), temperature=0)
    from langchain_groq import ChatGroq
    return ChatGroq(model=model or os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"), temperature=0)


def get_embeddings():
    return HuggingFaceEmbeddings(model_name=EMBED_MODEL)


class RagPipeline:
    def __init__(self, chunk_size, chunk_overlap, k, prompt="v1", embeddings=None, llm=None):
        self.k = k
        self.prompt_version = prompt
        pages = PyPDFLoader(str(PDF_PATH)).load()
        splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        self.chunks = splitter.split_documents(pages)
        self.store = Chroma.from_documents(self.chunks, embeddings or get_embeddings(),
                                           collection_name=f"eval_{uuid.uuid4().hex[:8]}")
        self._llm = llm
        self.chain = None

    @property
    def llm(self):
        if self._llm is None:
            self._llm = get_llm()
        return self._llm

    def retrieve(self, question):
        """Top-k chunks as [{"page": int, "text": str, "score": float}], best first."""
        results = self.store.similarity_search_with_relevance_scores(question, k=self.k)
        return [{"page": d.metadata.get("page", 0) + 1, "text": d.page_content, "score": round(s, 3)}
                for d, s in results]

    @staticmethod
    def format_context(contexts):
        return "\n\n".join(f"[page {c['page']}]\n{c['text']}" for c in contexts)

    def answer(self, question, contexts):
        if self.chain is None:
            prompt = PromptTemplate.from_template(PROMPTS[self.prompt_version])
            self.chain = prompt | self.llm | StrOutputParser()
        return self.chain.invoke({"context": self.format_context(contexts), "question": question}).strip()

    def answer_structured(self, question, contexts):
        """Same task, but the model must return a StructuredAnswer."""
        prompt = PromptTemplate.from_template(PROMPTS["v1"]).format(
            context=self.format_context(contexts), question=question)
        return self.llm.with_structured_output(StructuredAnswer).invoke(prompt)
