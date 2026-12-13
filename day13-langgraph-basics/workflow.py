"""Day 13 task: Intake -> Retrieve -> Draft -> Validate, with conditional routing.

Deterministic steps (intake, retrieve, the rule checks in validate) and LLM steps
(draft, the grader in validate) in the same graph, like the lecture describes.

Routing after validate:
    passed                          -> finalize
    too many attempts               -> needs_review   (stop, a person should look)
    information missing, 1st time   -> retrieve       (search again, wider)
    anything else                   -> draft          (rewrite using the feedback)
Routing after retrieve:
    nothing found                   -> no_answer
    otherwise                       -> draft
"""
import operator
import os
import re
from typing import Annotated, TypedDict

from dotenv import load_dotenv
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from document_search import search_documents
from requirements_parser import parse_requirements

load_dotenv()

MAX_ATTEMPTS = 3
CITATION = re.compile(r"\[([^\],]+),\s*page\s*(\d+)\]", re.IGNORECASE)


class State(TypedDict, total=False):
    question: str
    requirements: list[dict]
    documents: list[dict]
    retrieve_rounds: int
    draft: str
    attempts: int
    feedback: list[str]
    validation: dict
    status: str
    final_answer: str
    demo_bad_first_draft: bool             # only for the demo: forces one failed validation
    path: Annotated[list[str], operator.add]  # reducer: every node *adds* its name, nothing is overwritten


def get_llm():
    if os.getenv("LLM_PROVIDER", "groq").lower() == "ollama":
        from langchain_ollama import ChatOllama
        return ChatOllama(model=os.getenv("OLLAMA_MODEL", "llama3.2"), temperature=0)

    from langchain_groq import ChatGroq
    return ChatGroq(model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"), temperature=0)


llm = None


def model():
    global llm
    if llm is None:
        llm = get_llm()
    return llm


# ---------------------------------------------------------------- nodes

def intake(state: State) -> dict:
    """Deterministic: split the question into requirements (Day 12 parser)."""
    parsed = parse_requirements(state["question"])
    return {"requirements": parsed["requirements"], "attempts": 0, "retrieve_rounds": 0,
            "feedback": [], "path": ["intake"]}


def retrieve(state: State) -> dict:
    """Deterministic: search the handbook once per requirement.
    First round uses each requirement's topic; a second round searches the whole handbook, wider."""
    rounds = state.get("retrieve_rounds", 0) + 1
    found = {(d["section"], d["page"]): d for d in state.get("documents", [])}
    for req in state["requirements"]:
        topic = req["topic"] if rounds == 1 and req["topic"] != "general" else None
        k = 2 if rounds == 1 else 3
        for doc in search_documents(req["text"], topic=topic, k=k)["results"]:
            found[(doc["section"], doc["page"])] = doc
    return {"documents": list(found.values()), "retrieve_rounds": rounds, "path": ["retrieve"]}


DRAFT_PROMPT = """You are the HR helpdesk of Acme Corp. Answer the employee using ONLY the handbook extracts.

Employee question: {question}

Requirements to cover:
{requirements}

Handbook extracts:
{documents}
{feedback}
Rules:
- Cover every requirement, one short paragraph or bullet each.
- After each fact, cite the extract like [Remote Work, page 2].
- If the extracts don't cover a requirement, say the handbook doesn't cover it. Don't guess.
"""


def draft(state: State) -> dict:
    """LLM: write the answer. On a retry, the validator's feedback is added to the prompt."""
    attempts = state.get("attempts", 0) + 1
    feedback = ""
    if state.get("feedback"):
        feedback = "\nYour previous draft was rejected. Fix these problems:\n- " + "\n- ".join(state["feedback"]) + "\n"
    prompt = DRAFT_PROMPT.format(
        question=state["question"],
        requirements="\n".join(f"{r['id']}. {r['text']} (topic: {r['topic']})" for r in state["requirements"]),
        documents="\n\n".join(f"[{d['section']}, page {d['page']}]\n{d['text']}" for d in state["documents"]),
        feedback=feedback,
    )
    text = model().invoke(prompt).content.strip()

    if state.get("demo_bad_first_draft") and attempts == 1:
        text = CITATION.sub("", text)  # demo only: remove the citations so validation fails once
    return {"draft": text, "attempts": attempts, "path": ["draft"]}


class Grade(BaseModel):
    grounded: bool = Field(description="Every fact in the answer is supported by the extracts")
    complete: bool = Field(description="Every requirement is answered, or clearly said to be not covered")
    relevant: bool = Field(description="The answer addresses what the employee asked")
    missing_information: bool = Field(description="True if the extracts lack information needed for a requirement")
    issues: list[str] = Field(default_factory=list, description="Short list of problems, empty if none")


GRADER_PROMPT = """Check this helpdesk answer against the handbook extracts.
Saying "the handbook doesn't cover this" is correct when the extracts really don't cover it.

Question: {question}

Extracts:
{documents}

Answer:
{draft}
"""


def validate(state: State) -> dict:
    """Rule checks first (cheap, deterministic), then an LLM grader for accuracy/completeness/relevance."""
    issues = []
    text = state["draft"]
    if len(text) < 40:
        issues.append("The answer is too short.")

    citations = CITATION.findall(text)
    if not citations and "doesn't cover" not in text.lower() and "does not cover" not in text.lower():
        issues.append("No citations. Cite each fact like [Section, page N].")
    known = {(d["section"].lower(), d["page"]) for d in state["documents"]}
    for section, page in citations:
        if not any(section.strip().lower() in s or s in section.strip().lower()
                   for s, p in known if p == int(page)):
            issues.append(f"Citation [{section.strip()}, page {page}] is not one of the retrieved extracts.")

    missing = False
    if not issues:  # only pay for the LLM grader when the rule checks pass
        grade = model().with_structured_output(Grade).invoke(GRADER_PROMPT.format(
            question=state["question"],
            documents="\n\n".join(f"[{d['section']}, page {d['page']}]\n{d['text']}" for d in state["documents"]),
            draft=text,
        ))
        for name in ("grounded", "complete", "relevant"):
            if not getattr(grade, name):
                issues.append(f"Not {name}.")
        issues += grade.issues if issues else []
        missing = grade.missing_information and not grade.complete

    result = {"passed": not issues, "issues": issues, "missing_information": missing}
    return {"validation": result, "feedback": issues, "path": ["validate"]}


def finalize(state: State) -> dict:
    sources = sorted({(d["section"], d["page"]) for d in state["documents"]}, key=lambda s: s[1])
    answer = state["draft"] + "\n\nSources checked: " + "; ".join(f"{s} (page {p})" for s, p in sources)
    return {"final_answer": answer, "status": "answered", "path": ["finalize"]}


def needs_review(state: State) -> dict:
    issues = "; ".join(state["validation"]["issues"])
    answer = (f"I couldn't produce a verified answer after {state['attempts']} attempts, "
              f"so this needs a person to check it. Open issues: {issues}\n\nLast draft:\n{state['draft']}")
    return {"final_answer": answer, "status": "needs_review", "path": ["needs_review"]}


def no_answer(state: State) -> dict:
    return {"final_answer": "I couldn't find anything about this in the Acme handbook. "
                            "Please contact the People team at people@acme.example.",
            "status": "no_answer", "path": ["no_answer"]}


# ---------------------------------------------------------------- routing

def route_after_retrieve(state: State) -> str:
    return "draft" if state["documents"] else "no_answer"


def route_after_validate(state: State) -> str:
    v = state["validation"]
    if v["passed"]:
        return "finalize"
    if state["attempts"] >= MAX_ATTEMPTS:
        return "needs_review"
    if v["missing_information"] and state["retrieve_rounds"] < 2:
        return "retrieve"
    return "draft"


# ---------------------------------------------------------------- graph

builder = StateGraph(State)
builder.add_node("intake", intake)
builder.add_node("retrieve", retrieve)
builder.add_node("draft", draft)
builder.add_node("validate", validate)
builder.add_node("finalize", finalize)
builder.add_node("needs_review", needs_review)
builder.add_node("no_answer", no_answer)

builder.add_edge(START, "intake")
builder.add_edge("intake", "retrieve")
builder.add_conditional_edges("retrieve", route_after_retrieve, ["draft", "no_answer"])
builder.add_edge("draft", "validate")
builder.add_conditional_edges("validate", route_after_validate, ["finalize", "needs_review", "retrieve", "draft"])
builder.add_edge("finalize", END)
builder.add_edge("needs_review", END)
builder.add_edge("no_answer", END)

graph = builder.compile()


if __name__ == "__main__":
    import sys

    print(graph.get_graph().draw_mermaid())
    question = " ".join(sys.argv[1:]) or "How many days of annual leave do I get?"
    print(f"Q: {question}")
    final = {}
    for mode, chunk in graph.stream({"question": question}, stream_mode=["updates", "values"]):
        if mode == "updates":
            for node, change in chunk.items():
                print(f"-> {node}: updated {sorted(k for k in change if k != 'path')}")
        else:
            final = chunk  # the full state after the last node
    print(f"\nPath: {' -> '.join(final['path'])}\nStatus: {final['status']}\n\n{final['final_answer']}")
