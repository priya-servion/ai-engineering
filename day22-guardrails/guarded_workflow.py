"""The day 18 multi-agent workflow with the guardrail middleware around it (day 18 files are not changed).

    python guarded_workflow.py "We need an HR assistant over 200 policy PDFs, on-prem, pilot in 6 weeks"

What changes compared to day 18:
  - the customer request goes through input validation first; a rejected request never starts the workflow
  - the Knowledge Retriever's search is a tool call through the middleware with its own policy
    (knowledge_lookup only, read-only); results are cleaned before an agent reads them
  - every agent LLM call has secrets removed from its input, and its output must be the expected
    Pydantic schema; anything else counts as a failed attempt, so day 18's retry / fallback takes over
  - the final report goes through the output check
"""
import sys

import guard  # noqa: F401  (paths to the day 16 / 18 / 21 folders)
import knowledge_search
import orchestrator as wf
from guard.middleware import GuardrailMiddleware
from security import secret_scan

STAGE_OF_SCHEMA = {"RequirementSpec": "requirement_analyst", "SolutionDesign": "solution_designer",
                   "RouteDecision": "supervisor"}


class SchemaViolation(ValueError):
    pass


def run(request):
    gate = GuardrailMiddleware("workflow_entry")
    check = gate.check_input(request)
    if not check.ok:
        return {"status": "rejected", "errors": check.errors, "events": gate.events, "report": ""}

    retriever = GuardrailMiddleware("knowledge_retriever")
    events = list(gate.events)
    original_ask, original_search = wf.ask, knowledge_search.search

    def guarded_search(query, top_k=3):
        out = retriever.run_tool("knowledge_lookup", {"query": query[:200], "top_k": min(top_k, 5)})
        return out["result"]["results"] if out["ok"] else []

    def guarded_ask(system, task, schema):
        stage = STAGE_OF_SCHEMA.get(schema.__name__, schema.__name__)
        task, kinds = secret_scan.scrub(task)
        if kinds:
            events.append({"agent": stage, "stage": "input", "decision": "scrubbed", "detail": str(sorted(set(kinds)))})
        answer = original_ask(system, task, schema)
        if not isinstance(answer, schema):
            events.append({"agent": stage, "stage": "output", "decision": "rejected",
                           "detail": f"expected {schema.__name__}, got {type(answer).__name__}"})
            raise SchemaViolation(f"{stage} output is not a valid {schema.__name__}")
        return answer

    wf.ask, knowledge_search.search = guarded_ask, guarded_search
    try:
        result = wf.run(check.text)
    finally:
        wf.ask, knowledge_search.search = original_ask, original_search

    final = GuardrailMiddleware("workflow_output")
    result["report"], issues = final.check_output(result.get("report", ""))
    result["events"] = events + retriever.events + final.events
    result["tool_calls"] = retriever.tool_calls
    return result


if __name__ == "__main__":
    text = " ".join(sys.argv[1:]) or ("We need an internal HR assistant that answers questions from 200 policy PDFs. "
                                      "It must run on-prem and show the source of each answer. Pilot in 6 weeks.")
    out = run(text)
    print(out.get("report") or f"REJECTED: {out.get('errors')}")
    print()
    for e in out["events"]:
        print(f"  [{e['agent']}/{e['stage']}] {e['decision']}: {e['detail']}")
    print(f"  retriever tool calls: {len(out.get('tool_calls', []))}")
