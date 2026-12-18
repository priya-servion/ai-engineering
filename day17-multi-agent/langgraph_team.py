"""3-agent team as a LangGraph graph.

    START -> requirement_analyst -> researcher -> reviewer --approved--> finalize -> END
                                       ^              |
                                       +--needs_changes (max 1 revision)

Handoffs are explicit: every agent writes its result into the shared state, and the
next node reads it from there. The researcher's search is a plain Python call here
(the graph decides when to search), unlike the CrewAI version where the agent decides.

    python langgraph_team.py                 # first sample request
    python langgraph_team.py support_agent   # another sample
"""
import operator
import os
import sys
import time
from typing import Annotated, TypedDict

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

import knowledge_search
from report import render_report
from roles import (ANALYSIS_TASK, ANALYST, MAX_REVISIONS, RESEARCH_TASK, RESEARCHER, REVIEW_TASK, REVIEWER,
                   feedback_text)
from samples import SAMPLES
from schemas import RequirementSpec, ResearchNotes, ReviewReport

load_dotenv()


class TeamState(TypedDict, total=False):
    request: str
    spec: RequirementSpec
    research: ResearchNotes
    review: ReviewReport
    revisions: int
    handoffs: Annotated[list[str], operator.add]   # who passed work to whom, in order
    llm_calls: Annotated[int, operator.add]
    tokens: Annotated[int, operator.add]


_llm = None


def get_llm():
    global _llm
    if _llm is None:
        if os.getenv("LLM_PROVIDER", "groq").lower() == "ollama":
            from langchain_ollama import ChatOllama
            _llm = ChatOllama(model=os.getenv("OLLAMA_MODEL", "llama3.2"), temperature=0)
        else:
            from langchain_groq import ChatGroq
            _llm = ChatGroq(model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"), temperature=0)
    return _llm


def system_prompt(agent):
    return f"You are the {agent['role']}. Your goal: {agent['goal']}\n{agent['backstory']}"


def ask(agent, task_text, schema):
    """One structured LLM call for one agent. Returns (parsed result, tokens used)."""
    llm = get_llm().with_structured_output(schema, include_raw=True)
    out = llm.invoke([SystemMessage(system_prompt(agent)), HumanMessage(task_text)])
    if out["parsed"] is None:
        raise RuntimeError(f"{agent['role']} returned something that doesn't match {schema.__name__}: "
                           f"{out['parsing_error']}")
    usage = getattr(out["raw"], "usage_metadata", None) or {}
    return out["parsed"], usage.get("total_tokens", 0)


# ---------- agents as nodes ----------

def requirement_analyst(state: TeamState):
    print("[Requirement Analyst] reading the request")
    spec, tokens = ask(ANALYST, ANALYSIS_TASK["description"].format(request=state["request"]), RequirementSpec)
    print(f"  -> {len(spec.functional_requirements)} requirements, {len(spec.constraints)} constraints, "
          f"topics: {spec.search_topics}")
    return {"spec": spec, "revisions": 0, "handoffs": ["Requirement Analyst -> Researcher"],
            "llm_calls": 1, "tokens": tokens}


def researcher(state: TeamState):
    spec = state["spec"]
    feedback = state["review"].feedback_for_researcher if state.get("review") else ""
    print(f"[Researcher] searching {len(spec.search_topics)} topics" + (" (revision)" if feedback else ""))

    # the graph does the searching, the LLM only reads the results
    excerpts = {}
    for topic in spec.search_topics:
        for hit in knowledge_search.search(topic, top_k=2):
            excerpts.setdefault(hit["source"], hit["text"])
    docs_text = "\n\n".join(f"[{src}]\n{text}" for src, text in excerpts.items()) or "No documents found."

    task = (RESEARCH_TASK["description"].format(feedback=feedback_text(feedback))
            + "\n\nSpecification:\n" + spec.model_dump_json(indent=2)
            + "\n\nSearch results from the delivery documents:\n" + docs_text)
    if state.get("research") and feedback:
        task += "\n\nYour previous findings:\n" + state["research"].model_dump_json(indent=2)

    research, tokens = ask(RESEARCHER, task, ResearchNotes)
    print(f"  -> {len(research.findings)} findings from {len(excerpts)} sections, {len(research.gaps)} gaps")
    return {"research": research, "handoffs": ["Researcher -> Reviewer"], "llm_calls": 1, "tokens": tokens}


def reviewer(state: TeamState):
    print("[Reviewer] checking the findings")
    task = (REVIEW_TASK["description"].format(request=state["request"])
            + "\n\nSpecification:\n" + state["spec"].model_dump_json(indent=2)
            + "\n\nResearch findings:\n" + state["research"].model_dump_json(indent=2))
    review, tokens = ask(REVIEWER, task, ReviewReport)
    print(f"  -> {review.verdict}, score {review.score}/10, {len(review.issues)} issues")

    update = {"review": review, "llm_calls": 1, "tokens": tokens}
    if review.verdict == "needs_changes" and state["revisions"] < MAX_REVISIONS:
        update["revisions"] = state["revisions"] + 1
        update["handoffs"] = ["Reviewer -> Researcher (changes requested)"]
    else:
        update["handoffs"] = ["Reviewer -> final report"]
    return update


def route_after_review(state: TeamState):
    last = state["handoffs"][-1]
    return "researcher" if last.startswith("Reviewer -> Researcher") else "finalize"


def finalize(state: TeamState):
    # no LLM here, just marks the end; the report is built from the state afterwards
    return {}


def build_graph():
    graph = StateGraph(TeamState)
    graph.add_node("requirement_analyst", requirement_analyst)
    graph.add_node("researcher", researcher)
    graph.add_node("reviewer", reviewer)
    graph.add_node("finalize", finalize)

    graph.add_edge(START, "requirement_analyst")
    graph.add_edge("requirement_analyst", "researcher")
    graph.add_edge("researcher", "reviewer")
    graph.add_conditional_edges("reviewer", route_after_review, {"researcher": "researcher", "finalize": "finalize"})
    graph.add_edge("finalize", END)
    return graph.compile()


def run_langgraph(request):
    start = time.perf_counter()
    state = build_graph().invoke({"request": request})
    meta = {
        "seconds": time.perf_counter() - start,
        "llm_calls": state.get("llm_calls", 0),
        "tokens": state.get("tokens", 0),
        "revisions": state.get("revisions", 0),
        "handoffs": ["Request -> Requirement Analyst"] + state.get("handoffs", []),
    }
    report = render_report("LangGraph", request, state["spec"], state["research"], state["review"], meta)
    return {"spec": state["spec"], "research": state["research"], "review": state["review"],
            "meta": meta, "report": report}


if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else "hr_assistant"
    result = run_langgraph(SAMPLES[name])
    print()
    print(result["report"])
