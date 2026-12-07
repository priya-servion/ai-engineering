"""Ask questions against the ingested documents (like ask_question() in the
llama.cpp article) and save the answers to sample_outputs/answers.md.

Run ingest_folder.py first.
"""
from pathlib import Path

from app.embeddings import OllamaClient
from app.rag import RagService
from app.vector_store import VectorStore

QUESTIONS = [
    # the three questions from the llama.cpp article
    "What is RAG and how does it work?",
    "What is llama.cpp?",
    "How does LocalAI relate to cloud AI services?",
    # semantic search: different words from the docs
    "I cannot log in anymore. What should I do?",
    "How does authentication work?",
]

rag = RagService(OllamaClient(), VectorStore())
out = ["# Sample questions and answers\n"]

for question in QUESTIONS:
    result = rag.ask(question, top_k=3)
    print(f"Question: {question}")
    print(f"Answer: {result['answer']}")
    print(f"Time taken: {result['time_taken']:.2f} seconds")
    print("\nSource documents:")
    out += [f"## {question}\n", f"**Answer:** {result['answer']}\n", f"Time taken: {result['time_taken']:.2f} s\n", "Sources:"]
    for i, s in enumerate(result["sources"], start=1):
        print(f"Document {i}: {s['source']} (score {s['score']})")
        print(f"Content: {s['text'][:150]}...\n")
        out.append(f"- {s['source']} (score {s['score']}): {s['text'][:150].replace(chr(10), ' ')}...")
    out.append("")
    print("-" * 60)

Path("sample_outputs").mkdir(exist_ok=True)
Path("sample_outputs/answers.md").write_text("\n".join(out), encoding="utf-8")
print("Saved sample_outputs/answers.md")
