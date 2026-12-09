"""Runs a few questions through the pipeline and saves the deliverables:

sample_outputs/retrieved_context.md  - what the retriever found + the assembled context
sample_outputs/qa_examples.md        - grounded answers with their source references
"""
from pathlib import Path

from rag_service import RagService

QUESTIONS = [
    "What is this document about?",
    "How many days of annual leave do employees get?",
    "What are the password rules?",
    "How long do I have to submit an expense claim?",
    "Can I work remotely from another country?",
    "What is the CEO's salary?",  # not in the document - should answer "I don't know"
]

out = Path("sample_outputs")
out.mkdir(exist_ok=True)
rag = RagService()

context_md = ["# Retrieved context samples\n", f"Indexed: {', '.join(rag.files)} ({rag.chunk_count} chunks)\n"]
qa_md = ["# Source-grounded Q&A examples\n"]

for q in QUESTIONS:
    print("Q:", q)
    result = rag.ask(q)

    context_md.append(f"\n## {q}\n")
    for s in result["sources"]:
        context_md.append(f"- Chunk {s.chunk} - {s.source}, page {s.page}, relevance {s.score}")
    context_md.append("\nContext sent to the LLM:\n\n```text\n" + rag.build_context(result["sources"]) + "\n```\n")

    qa_md.append(f"\n## Q: {q}\n\n{result['answer']}\n\n**Sources:**\n")
    for s in result["sources"]:
        qa_md.append(f"- [Chunk {s.chunk}] {s.source}, page {s.page} (relevance {s.score})")

(out / "retrieved_context.md").write_text("\n".join(context_md) + "\n", encoding="utf-8")
(out / "qa_examples.md").write_text("\n".join(qa_md) + "\n", encoding="utf-8")
print("\nSaved sample_outputs/retrieved_context.md and sample_outputs/qa_examples.md")
