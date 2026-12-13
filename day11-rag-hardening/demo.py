"""Runs RAG v1 on a set of questions that show each behaviour and saves the answers.

Writes sample_outputs/demo_answers.md
"""
from pathlib import Path

from rag_v1 import RagV1, format_answer

CASES = [
    ("Normal question", "How many days of annual leave do full-time employees get?", None),
    ("Answer from two sections", "What security rules apply to my laptop, and what do I do if I lose it?", None),
    ("Metadata filter (finance)", "What is the daily meal allowance on business trips?", "finance"),
    ("Wrong filter -> fallback to all", "What are the password requirements?", "hr"),
    ("Exact number lookup", "What is extension 4357 for?", None),
    ("No answer: not in handbook", "What is the parental leave policy?", None),
    ("No answer: unrelated", "What is Acme's share price?", None),
]

rag = RagV1()
out = ["# RAG v1 - demo answers\n", f"Chunking: recursive, threshold: {rag.threshold}\n"]

for title, question, category in CASES:
    result = rag.ask(question, category)
    text = format_answer(result)
    print(f"\n=== {title}\nQ: {question}" + (f"  [filter: {category}]" if category else ""))
    print(text)
    out.append(f"\n## {title}\n\n**Q:** {question}" + (f" (filter: `{category}`)" if category else "") +
               f"\n\n```text\n{text}\n```\n")

Path("sample_outputs").mkdir(exist_ok=True)
Path("sample_outputs/demo_answers.md").write_text("\n".join(out), encoding="utf-8")
print("\nSaved sample_outputs/demo_answers.md")
