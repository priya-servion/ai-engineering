"""RAG v1 - hardened version of the Day 9 pipeline.

- chunking strategy is configurable (recursive by default, change it after running benchmark.py)
- metadata filter by category (hr / it / finance / general)
- no-answer: refuse when nothing relevant is retrieved, or when the LLM says it doesn't know
- fallbacks: filtered search -> unfiltered search -> keyword (BM25) search -> refuse;
  if the LLM call fails, return the best passages instead of an error
- every answer comes with its sources (file, page, section, score)
"""
import os
import re
import uuid

from dotenv import load_dotenv
from langchain_chroma import Chroma
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import PromptTemplate
from rank_bm25 import BM25Okapi

from knowledge_base import build_chunks, get_embeddings

load_dotenv()

RELEVANCE_THRESHOLD = float(os.getenv("RELEVANCE_THRESHOLD", "0.35"))
NO_ANSWER = "I couldn't find this in the Acme handbook, so I can't answer it. Please check with the People team (people@acme.example)."
LLM_DOWN = "I can't generate an answer right now. These are the most relevant passages from the handbook:"

PROMPT = PromptTemplate.from_template(
    """You answer questions about the Acme employee handbook.
Use ONLY the context below. After each fact, cite it like [page 2, Remote Work].
If the context does not answer the question, reply exactly: NO_ANSWER

Context:
{context}

Question: {question}
Answer:"""
)

STOPWORDS = {"a", "an", "the", "of", "and", "or", "to", "in", "on", "for", "is", "are", "do", "does",
             "i", "my", "me", "can", "how", "what", "when", "which", "who", "it", "be", "with", "at"}


def get_llm():
    if os.getenv("LLM_PROVIDER", "groq").lower() == "ollama":
        from langchain_ollama import ChatOllama
        return ChatOllama(model=os.getenv("OLLAMA_MODEL", "llama3.2"), temperature=0)

    from langchain_groq import ChatGroq
    return ChatGroq(model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"), temperature=0)


def tokenize(text):
    return [w for w in re.findall(r"\w+", text.lower()) if w not in STOPWORDS]


class RagV1:
    def __init__(self, strategy="recursive", k=3, threshold=RELEVANCE_THRESHOLD, embeddings=None, llm=None):
        self.k = k
        self.threshold = threshold
        embeddings = embeddings or get_embeddings()
        self.chunks = build_chunks(strategy, embeddings)
        self.store = Chroma.from_documents(
            self.chunks,
            embeddings,
            collection_name=f"rag_v1_{uuid.uuid4().hex[:8]}",
            collection_metadata={"hnsw:space": "cosine"},
        )
        self.bm25 = BM25Okapi([tokenize(c.page_content) for c in self.chunks])
        self.llm = llm
        self.chain = None

    # --- retrieval with fallbacks -----------------------------------------------------

    def _vector_search(self, question, category=None):
        flt = {"category": category} if category else None
        hits = self.store.similarity_search_with_relevance_scores(question, k=self.k, filter=flt)
        return [(doc, score) for doc, score in hits if score >= self.threshold]

    def _keyword_search(self, question):
        scores = self.bm25.get_scores(tokenize(question))
        best = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[: self.k]
        return [(self.chunks[i], None) for i in best if scores[i] > 0]

    def retrieve(self, question, category=None):
        """Returns (hits, method). hits = [(Document, score or None)]"""
        if category:
            hits = self._vector_search(question, category)
            if hits:
                return hits, f"vector (filter category={category})"
        hits = self._vector_search(question)
        if hits:
            return hits, "vector" if not category else "vector (filter returned nothing, searched all)"
        hits = self._keyword_search(question)
        if hits:
            return hits, "keyword fallback (BM25)"
        return [], "nothing relevant found"

    # --- answer ---------------------------------------------------------------------------

    def ask(self, question, category=None):
        hits, method = self.retrieve(question, category)
        sources = [
            {
                "source": doc.metadata["source"],
                "page": doc.metadata["page"],
                "section": doc.metadata["section"],
                "category": doc.metadata["category"],
                "score": round(score, 3) if score is not None else None,
                "text": doc.page_content,
            }
            for doc, score in hits
        ]
        result = {"question": question, "retrieval": method, "sources": sources}

        if not hits:
            return {**result, "status": "no_answer", "answer": NO_ANSWER}

        context = "\n\n".join(f"[page {s['page']}, {s['section']}]\n{s['text']}" for s in sources)
        try:
            if self.chain is None:
                self.chain = PROMPT | (self.llm or get_llm()) | StrOutputParser()
            answer = self.chain.invoke({"context": context, "question": question}).strip()
        except Exception as e:  # LLM down / rate limited / no key
            print(f"LLM call failed: {e}")
            return {**result, "status": "fallback", "answer": LLM_DOWN}

        if "NO_ANSWER" in answer:
            return {**result, "status": "no_answer", "answer": NO_ANSWER}
        return {**result, "status": "answered", "answer": answer}


def format_answer(result):
    """Plain-text answer with the sources underneath."""
    lines = [result["answer"], ""]
    if result["sources"] and result["status"] != "no_answer":
        lines.append("Sources:")
        for i, s in enumerate(result["sources"], start=1):
            score = f", relevance {s['score']}" if s["score"] is not None else ""
            lines.append(f"  [{i}] {s['source']} - page {s['page']}, {s['section']}{score}")
            if result["status"] == "fallback":
                lines.append(f"      {s['text'][:200]}...")
    lines.append(f"(status: {result['status']}, retrieval: {result['retrieval']})")
    return "\n".join(lines)
