"""The RAG flow: ingest documents, retrieve chunks, build the prompt, generate."""
import time
import uuid

from .ingestion import extract_text, split_text

# prompt template from the llama.cpp reference article
TEMPLATE = """
Answer the question based on the following context:

{context}

Question: {question}
Answer:
"""


class RagService:
    def __init__(self, llm, store):
        self.llm = llm
        self.store = store

    def ingest(self, filename: str, data: bytes) -> dict:
        text = extract_text(filename, data)
        chunks = split_text(text)
        if not chunks:
            raise ValueError("The document has no text to index")
        vectors = self.llm.embed(chunks)
        document_id = str(uuid.uuid4())
        self.store.add_chunks(document_id, filename, chunks, vectors)
        return {"document_id": document_id, "source": filename, "chunks": len(chunks), "characters": len(text)}

    def search(self, query: str, top_k: int) -> list[dict]:
        vector = self.llm.embed([query])[0]
        return self.store.search(vector, top_k)

    def ask(self, question: str, top_k: int) -> dict:
        start = time.time()
        sources = self.search(question, top_k)
        context = "\n\n".join(s["text"] for s in sources)
        answer = self.llm.generate(TEMPLATE.format(context=context, question=question))
        return {
            "question": question,
            "answer": answer.strip(),
            "time_taken": round(time.time() - start, 2),
            "sources": sources,
        }
