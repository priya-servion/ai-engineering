"""Day 14: the Day 13 workflow with a human approval checkpoint.

intake -> retrieve -> recommend -> validate -> human_review --approve--> finalize
                         ^             |            |
                         |-- auto retry-|            |--request changes--> recommend (revise)
                         |                           |--reject----------> recommend (new approach) / rejected
               handle_error (human: retry / cancel) <- recommend fails 3 times

- human_review and handle_error pause the run with interrupt() and wait for a person
- the run is resumed with Command(resume={...}) on the same thread_id
- the checkpointer keeps the paused state (InMemorySaver for the demo, SQLite in review_cli.py)
"""
import operator
import os
import time
from typing import Annotated, Literal, TypedDict

from dotenv import load_dotenv
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import BaseModel, Field

from playbook_search import load_sections, search_playbook

load_dotenv()

MAX_REVISIONS = 3      # human "changes" / "reject" rounds before we give up
MAX_AUTO_RETRIES = 2   # validator retries before showing the draft to the human anyway
LLM_ATTEMPTS = 3       # tries per LLM call, with backoff


# ---------------------------------------------------------------- state and schemas

class State(TypedDict, total=False):
    request: str
    requirements: dict
    sections: list[dict]
    recommendations: dict
    validation_issues: list[str]
    auto_retries: int
    revision: int
    decision: dict
    feedback: Annotated[list[str], operator.add]   # every reviewer / validator comment, kept in order
    error: str
    simulate_llm_failures: int                     # demo only: make the next N LLM calls fail
    status: str
    final: str
    log: Annotated[list[str], operator.add]


class Requirements(BaseModel):
    goal: str = Field(description="What the user wants to build, in one sentence")
    users: str = Field(description="Who will use it")
    data_sources: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list, description="Limits: privacy, budget, deadlines, tech")
    must_haves: list[str] = Field(default_factory=list, description="Features that are required")


class Recommendation(BaseModel):
    area: str = Field(description="e.g. Chunking, Vector database, Evaluation")
    recommendation: str = Field(description="What to do, concrete")
    reason: str = Field(description="Why, linked to the user's requirements")
    playbook_section: str = Field(description="Title of the playbook section this is based on")


class RecommendationSet(BaseModel):
    summary: str
    recommendations: list[Recommendation]


# ---------------------------------------------------------------- LLM with retry + backoff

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


def call_structured(schema, prompt, state, simulate=False):
    """Calls the LLM with structured output, LLM_ATTEMPTS times with backoff.
    Returns (result, error, failures_left_to_simulate)."""
    to_simulate = state.get("simulate_llm_failures", 0) if simulate else 0
    error = ""
    for attempt in range(1, LLM_ATTEMPTS + 1):
        try:
            if to_simulate > 0:
                to_simulate -= 1
                raise ConnectionError("simulated LLM outage")
            return get_llm().with_structured_output(schema).invoke(prompt), "", to_simulate
        except Exception as e:  # rate limit, timeout, bad JSON from the model...
            error = f"{type(e).__name__}: {e}"
            print(f"   LLM attempt {attempt} failed: {error}")
            time.sleep(0.5 * attempt)
    return None, error, to_simulate


# ---------------------------------------------------------------- nodes

def intake(state: State) -> dict:
    """LLM extracts structured requirements. If the LLM fails, fall back to the raw text."""
    result, error, _ = call_structured(
        Requirements, f"Extract the requirements from this request:\n\n{state['request']}", state)
    if result is None:
        reqs = {"goal": state["request"], "users": "unknown", "data_sources": [], "constraints": [],
                "must_haves": [], "note": f"LLM failed ({error}), using the raw request"}
        return {"requirements": reqs, "revision": 0, "auto_retries": 0, "log": ["intake (fallback: raw text)"]}
    return {"requirements": result.model_dump(), "revision": 0, "auto_retries": 0, "log": ["intake"]}


def retrieve(state: State) -> dict:
    """Search the playbook with the goal, every constraint and every must-have."""
    r = state["requirements"]
    queries = [r["goal"], *r.get("constraints", []), *r.get("must_haves", []), *r.get("data_sources", [])]
    found = {}
    for q in queries:
        for s in search_playbook(q, k=2):
            found.setdefault(s["section"], s)
    sections = list(found.values())[:7] or load_sections()[:4]
    return {"sections": sections, "log": [f"retrieve ({len(sections)} sections)"]}


RECOMMEND_PROMPT = """You are a senior AI engineer. Give implementation recommendations for this project.

Requirements:
{requirements}

Playbook sections (base every recommendation on one of these):
{sections}
{history}
Give 4 to 7 recommendations. Each must be concrete, linked to the requirements, and name the
playbook section it comes from (exact title)."""


def recommend(state: State) -> dict:
    history = ""
    if state.get("recommendations") and state.get("decision"):
        d = state["decision"]
        previous = "\n".join(f"- {x['area']}: {x['recommendation']}" for x in state["recommendations"]["recommendations"])
        if d["action"] == "changes":
            history = f"\nPrevious recommendations:\n{previous}\n\nThe reviewer asked for changes: {d['feedback']}\nRevise them.\n"
        elif d["action"] == "reject":
            history = f"\nPrevious recommendations (REJECTED):\n{previous}\n\nReason: {d['feedback']}\nPropose a different approach.\n"
    if state.get("validation_issues"):
        history += "\nFix these problems from the automatic check:\n- " + "\n- ".join(state["validation_issues"]) + "\n"

    prompt = RECOMMEND_PROMPT.format(
        requirements="\n".join(f"{k}: {v}" for k, v in state["requirements"].items()),
        sections="\n\n".join(f"## {s['section']}\n{s['text']}" for s in state["sections"]),
        history=history,
    )
    result, error, left = call_structured(RecommendationSet, prompt, state, simulate=True)
    if result is None:
        return {"error": error, "simulate_llm_failures": left, "log": ["recommend (failed)"]}
    return {"recommendations": result.model_dump(), "error": "", "simulate_llm_failures": left,
            "log": ["recommend"]}


def validate(state: State) -> dict:
    """Deterministic checks before a person spends time on it."""
    recs = state["recommendations"]["recommendations"]
    titles = {s["section"].lower() for s in state["sections"]}
    issues = []
    if not 3 <= len(recs) <= 8:
        issues.append(f"Give 4 to 7 recommendations (got {len(recs)}).")
    for r in recs:
        if len(r["recommendation"]) < 20:
            issues.append(f"'{r['area']}' is too vague.")
        if r["playbook_section"].lower() not in titles:
            issues.append(f"'{r['area']}' cites '{r['playbook_section']}', which is not one of the retrieved sections.")
    retries = state.get("auto_retries", 0) + (1 if issues else 0)
    return {"validation_issues": issues, "auto_retries": retries, "feedback": [f"validator: {i}" for i in issues],
            "log": [f"validate ({'ok' if not issues else str(len(issues)) + ' issues'})"]}


def human_review(state: State) -> dict:
    """Approval checkpoint. The run pauses here until a person answers."""
    question = {
        "type": "approval",
        "revision": state.get("revision", 0),
        "requirements": state["requirements"],
        "recommendations": state["recommendations"],
        "automatic_check_warnings": state.get("validation_issues", []),
        "options": ["approve", "reject", "changes"],
        "message": "Approve these recommendations, reject them, or request changes (with feedback).",
    }
    while True:
        answer = interrupt(question)
        action = str(answer.get("action", "")).lower() if isinstance(answer, dict) else ""
        feedback = (answer.get("feedback") or "").strip() if isinstance(answer, dict) else ""
        if action == "approve" or (action in ("reject", "changes") and feedback):
            break
        # invalid answer -> ask again, the graph stays paused
        question = {**question, "message": "Please answer with action approve, reject or changes. "
                                           "Reject and changes need feedback."}

    reviewer = answer.get("reviewer", "reviewer")
    update = {"decision": {"action": action, "feedback": feedback, "reviewer": reviewer},
              "log": [f"human_review ({action} by {reviewer})"]}
    if action != "approve":
        update.update(revision=state.get("revision", 0) + 1, auto_retries=0, validation_issues=[],
                      feedback=[f"{reviewer} ({action}): {feedback}"])
    return update


def handle_error(state: State) -> dict:
    """The LLM kept failing: ask a person whether to retry or cancel."""
    answer = interrupt({"type": "error", "error": state["error"], "options": ["retry", "cancel"],
                        "message": "Generating recommendations failed. Retry or cancel?"})
    action = answer.get("action", "cancel") if isinstance(answer, dict) else "cancel"
    return {"decision": {"action": "retry" if action == "retry" else "cancel", "feedback": "", "reviewer": "operator"},
            "error": "" if action == "retry" else state["error"], "log": [f"handle_error ({action})"]}


def finalize(state: State) -> dict:
    recs = state["recommendations"]
    d = state["decision"]
    lines = [f"APPROVED by {d['reviewer']} (revision {state.get('revision', 0)})", "", recs["summary"], ""]
    for i, r in enumerate(recs["recommendations"], start=1):
        lines += [f"{i}. {r['area']}: {r['recommendation']}", f"   Why: {r['reason']}  [playbook: {r['playbook_section']}]"]
    return {"status": "approved", "final": "\n".join(lines), "log": ["finalize"]}


def rejected(state: State) -> dict:
    return {"status": "rejected",
            "final": f"Stopped after {state.get('revision', 0)} rejected revisions. Last feedback: {state['decision']['feedback']}",
            "log": ["rejected"]}


def failed(state: State) -> dict:
    return {"status": "failed", "final": f"Cancelled after an error: {state['error']}", "log": ["failed"]}


# ---------------------------------------------------------------- routing

def after_recommend(state: State) -> Literal["validate", "handle_error"]:
    return "handle_error" if state.get("error") else "validate"


def after_validate(state: State) -> Literal["recommend", "human_review"]:
    if state["validation_issues"] and state["auto_retries"] <= MAX_AUTO_RETRIES:
        return "recommend"
    return "human_review"  # clean, or out of auto retries: let the human decide, warnings are shown


def after_review(state: State) -> Literal["finalize", "recommend", "rejected"]:
    action = state["decision"]["action"]
    if action == "approve":
        return "finalize"
    if state["revision"] >= MAX_REVISIONS:
        return "rejected"
    return "recommend"


def after_error(state: State) -> Literal["recommend", "failed"]:
    return "recommend" if state["decision"]["action"] == "retry" else "failed"


# ---------------------------------------------------------------- graph

def build_graph(checkpointer):
    builder = StateGraph(State)
    for name, fn in [("intake", intake), ("retrieve", retrieve), ("recommend", recommend),
                     ("validate", validate), ("human_review", human_review), ("handle_error", handle_error),
                     ("finalize", finalize), ("rejected", rejected), ("failed", failed)]:
        builder.add_node(name, fn)

    builder.add_edge(START, "intake")
    builder.add_edge("intake", "retrieve")
    builder.add_edge("retrieve", "recommend")
    builder.add_conditional_edges("recommend", after_recommend)
    builder.add_conditional_edges("validate", after_validate)
    builder.add_conditional_edges("human_review", after_review)
    builder.add_conditional_edges("handle_error", after_error)
    for end in ("finalize", "rejected", "failed"):
        builder.add_edge(end, END)

    return builder.compile(checkpointer=checkpointer)  # interrupt() needs a checkpointer


def pending_interrupt(graph, config):
    """The value passed to interrupt() if the run is paused, else None."""
    for task in graph.get_state(config).tasks:
        if task.interrupts:
            return task.interrupts[0].value
    return None
