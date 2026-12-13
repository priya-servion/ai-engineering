"""Runs the sample queries through the LangChain agent and saves the deliverable.

Writes sample_outputs/sample_runs.md: for each query the tool calls the agent chose,
the number of model requests, tokens, and the final answer.
"""
from pathlib import Path

from agent_langchain import ask, summarize

SAMPLES = [
    ("Single question, one search", "How many days of annual leave do I get?"),
    ("Two needs in one request -> parse first, then search each",
     "I'm planning to work from Spain for two weeks in May, and I need to buy a 700 EUR monitor "
     "for my home office. What do I need to do?"),
    ("Security incident", "My laptop was stolen at the airport and I think someone saw my password. What should I do?"),
    ("No tool needed", "Hi! What can you help me with?"),
    ("One part not in the handbook", "What is the parental leave policy, and how do I claim my train ticket for a client visit?"),
]

out = ["# Day 12 - sample queries and responses\n",
       "Agent: LangChain `create_agent` with two tools, `parse_requirements` and `search_documents`.\n"]

for title, question in SAMPLES:
    print(f"\n=== {title}\nQ: {question}")
    info = summarize(ask(question))
    print(f"A: {info['answer']}")
    out += [f"\n## {title}\n", f"**Q:** {question}\n",
            f"**Tools the agent chose:** " + (", ".join(f"`{t}`" for t in info["tool_calls"]) or "none"),
            f"\n**Model requests:** {info['model_requests']} | **Tokens:** {info['tokens_in']} in / {info['tokens_out']} out\n",
            f"**Answer:**\n\n{info['answer']}\n"]

Path("sample_outputs").mkdir(exist_ok=True)
Path("sample_outputs/sample_runs.md").write_text("\n".join(out), encoding="utf-8")
print("\nSaved sample_outputs/sample_runs.md")
