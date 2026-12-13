"""Runs sample questions through the workflow and saves the execution results.

Writes sample_outputs/sample_runs.md: for each question the path through the graph,
the number of draft attempts, the validation result and the final answer.
"""
from pathlib import Path

from workflow import graph

SAMPLES = [
    ("Simple question", "How many days of annual leave do I get?", False),
    ("Two requirements", "I want to work from Spain for two weeks and buy a 700 EUR monitor. What do I need to do?", False),
    ("Validation fails once (demo) -> routed back to draft",
     "My laptop was stolen and someone may have seen my password. What should I do?", True),
    ("Not in the handbook", "What is the parental leave policy?", False),
]

out = ["# Day 13 - sample execution results\n",
       "Graph: intake -> retrieve -> draft -> validate, with conditional routing (see WORKFLOW.md).\n"]

for title, question, demo in SAMPLES:
    print(f"\n=== {title}\nQ: {question}")
    state = {"question": question, "demo_bad_first_draft": demo}
    steps, final = [], {}
    for mode, chunk in graph.stream(state, stream_mode=["updates", "values"]):
        if mode == "updates":
            for node, change in chunk.items():
                if node == "validate":
                    v = change["validation"]
                    steps.append(f"validate -> {'passed' if v['passed'] else 'failed: ' + '; '.join(v['issues'])}")
                else:
                    steps.append(node)
                print("  ->", steps[-1])
        else:
            final = chunk

    print(f"Status: {final['status']}\n{final['final_answer']}")
    out += [f"\n## {title}\n", f"**Q:** {question}\n",
            f"**Path:** {' → '.join(final['path'])}\n",
            "**Steps:**\n", *[f"1. {s}" for s in steps],
            f"\n**Draft attempts:** {final.get('attempts', 0)} | **Retrieve rounds:** {final.get('retrieve_rounds', 0)} "
            f"| **Status:** `{final['status']}`\n",
            f"**Final answer:**\n\n{final['final_answer']}\n"]

Path("sample_outputs").mkdir(exist_ok=True)
Path("sample_outputs/sample_runs.md").write_text("\n".join(out), encoding="utf-8")
print("\nSaved sample_outputs/sample_runs.md")
