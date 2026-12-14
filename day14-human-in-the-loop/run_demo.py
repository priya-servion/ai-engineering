"""Sample execution with human intervention.

The "human" answers are scripted here so every path can be shown in one run:
request changes, an invalid answer, reject, an LLM failure with retry, and too many rejections.
Writes sample_outputs/demo_runs.md
"""
import json
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from workflow import build_graph, pending_interrupt

REQUEST = ("We need an internal assistant that answers employee questions from about 200 HR policy PDFs. "
           "Answers must show the source page and say 'I don't know' when the policy doesn't cover it. "
           "Employee data is confidential, so nothing may be sent to external cloud services. "
           "We want to launch a pilot in 6 weeks with a small team.")

SCENARIOS = [
    ("Request changes, then approve", {}, [
        {"action": "changes", "reviewer": "Team lead",
         "feedback": "Add how we will evaluate it before the pilot, and say which vector database we run on-prem."},
        {"action": "approve", "reviewer": "Team lead"},
    ]),
    ("Invalid answer, reject, then approve", {}, [
        {"action": "ok"},  # not a valid option -> the graph asks again and stays paused
        {"action": "reject", "reviewer": "Architect",
         "feedback": "Too generic. Employees search by policy codes like HR-104, plan for that."},
        {"action": "approve", "reviewer": "Architect"},
    ]),
    ("LLM fails 3 times -> operator retries -> approve", {"simulate_llm_failures": 3}, [
        {"action": "retry"},
        {"action": "approve", "reviewer": "Team lead"},
    ]),
    ("Rejected 3 times -> workflow stops", {}, [
        {"action": "reject", "reviewer": "Security", "feedback": "Needs a plan for prompt injection in documents."},
        {"action": "reject", "reviewer": "Security", "feedback": "Still missing access control per department."},
        {"action": "reject", "reviewer": "Security", "feedback": "Not approved this quarter."},
    ]),
]


def describe(question):
    if question["type"] == "error":
        return f"paused for error handling: {question['error']}"
    recs = question["recommendations"]["recommendations"]
    text = f"paused for approval, revision {question['revision']}, {len(recs)} recommendations: " + \
           "; ".join(r["area"] for r in recs)
    if question.get("automatic_check_warnings"):
        text += f" (warnings: {len(question['automatic_check_warnings'])})"
    return text


out = ["# Day 14 - sample execution with human intervention\n", f"**Project request:** {REQUEST}\n"]

for i, (title, extra, answers) in enumerate(SCENARIOS, start=1):
    print(f"\n=== {title}")
    graph = build_graph(InMemorySaver())
    config = {"configurable": {"thread_id": f"demo-{i}"}}
    graph.invoke({"request": REQUEST, **extra}, config)

    events = []
    answers = list(answers)
    while (question := pending_interrupt(graph, config)) is not None:
        events.append(f"- **Paused:** {describe(question)}")
        if not answers:
            events.append("- (no more scripted answers, the run stays paused)")
            break
        answer = answers.pop(0)
        events.append(f"- **Human:** `{json.dumps(answer)}`")
        print(events[-2], "\n", events[-1])
        graph.invoke(Command(resume=answer), config)

    values = graph.get_state(config).values
    print("Status:", values.get("status"))
    out += [f"\n## {i}. {title}\n", *events,
            f"\n**Path:** {' → '.join(values.get('log', []))}\n",
            f"**Status:** `{values.get('status', 'paused')}`\n",
            f"```text\n{values.get('final', '')}\n```\n"]

Path("sample_outputs").mkdir(exist_ok=True)
Path("sample_outputs/demo_runs.md").write_text("\n".join(out), encoding="utf-8")
print("\nSaved sample_outputs/demo_runs.md")
