"""Same 3-agent team with CrewAI: Agents (role / goal / backstory) + Tasks + a sequential Crew.

Handoffs happen through task context: the research task gets the analysis task's output,
the review task gets both. The researcher has a search tool and decides itself when and
how often to call it.

CrewAI's sequential process has no "go back" step, so the revision loop (reviewer sends the
research back once) is a small Python loop around a second crew. CrewAI Flows would be the
framework's own way to do this.

    python crewai_team.py                 # first sample request
    python crewai_team.py support_agent
"""
import os
import sys
import time

from dotenv import load_dotenv

load_dotenv()
# CrewAI sends anonymous usage telemetry by default, switch it off
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")

from crewai import LLM, Agent, Crew, Process, Task  # noqa: E402
from crewai.tools import tool  # noqa: E402

import knowledge_search  # noqa: E402
from report import render_report  # noqa: E402
from roles import (ANALYSIS_TASK, ANALYST, MAX_REVISIONS, RESEARCH_TASK, RESEARCHER, REVIEW_TASK,  # noqa: E402
                   REVIEWER, feedback_text)
from samples import SAMPLES  # noqa: E402
from schemas import RequirementSpec, ResearchNotes, ReviewReport  # noqa: E402

VERBOSE = os.getenv("CREW_VERBOSE", "false").lower() == "true"


def get_llm():
    if os.getenv("LLM_PROVIDER", "groq").lower() == "ollama":
        return LLM(model=f"ollama/{os.getenv('OLLAMA_MODEL', 'llama3.2')}", temperature=0)
    # groq goes through LiteLLM, that's why requirements.txt has crewai[litellm]
    return LLM(model=f"groq/{os.getenv('GROQ_MODEL', 'llama-3.3-70b-versatile')}", temperature=0)


@tool("search_delivery_docs")
def search_delivery_docs(query: str) -> str:
    """Search the internal delivery guides (RAG, agents, security, deployment) with a few keywords.
    Returns the best matching sections, each starting with [document#section] to use as the source."""
    return knowledge_search.search_as_text(query, top_k=3)


def make_agents(llm):
    analyst = Agent(**ANALYST, llm=llm, allow_delegation=False, verbose=VERBOSE)
    researcher = Agent(**RESEARCHER, llm=llm, tools=[search_delivery_docs], allow_delegation=False,
                       max_iter=8, verbose=VERBOSE)
    reviewer = Agent(**REVIEWER, llm=llm, allow_delegation=False, verbose=VERBOSE)
    return analyst, researcher, reviewer


def research_and_review_tasks(researcher, reviewer, analysis_task=None, extra_context=""):
    """The research + review pair. On a revision there is no analysis task in the crew,
    so the spec and old findings are passed in as text instead."""
    research = Task(
        description=RESEARCH_TASK["description"] + extra_context,
        expected_output=RESEARCH_TASK["expected_output"],
        agent=researcher,
        context=[analysis_task] if analysis_task else [],
        output_pydantic=ResearchNotes,
    )
    review = Task(
        description=REVIEW_TASK["description"] + extra_context,
        expected_output=REVIEW_TASK["expected_output"],
        agent=reviewer,
        context=[analysis_task, research] if analysis_task else [research],
        output_pydantic=ReviewReport,
    )
    return research, review


def structured(crew_output, index):
    """The pydantic object of one task's output, or a clear error if the LLM's answer couldn't be parsed."""
    task_output = crew_output.tasks_output[index]
    if task_output.pydantic is None:
        raise RuntimeError(f"{task_output.agent} did not return valid structured output:\n{task_output.raw[:500]}")
    return task_output.pydantic


def run_crewai(request):
    start = time.perf_counter()
    llm = get_llm()
    analyst, researcher, reviewer = make_agents(llm)

    analysis = Task(**ANALYSIS_TASK, agent=analyst, output_pydantic=RequirementSpec)
    research, review = research_and_review_tasks(researcher, reviewer, analysis_task=analysis)

    crew = Crew(agents=[analyst, researcher, reviewer], tasks=[analysis, research, review],
                process=Process.sequential, verbose=VERBOSE)
    print("[crew] kickoff: analyst -> researcher -> reviewer")
    result = crew.kickoff(inputs={"request": request, "feedback": ""})

    spec = structured(result, 0)
    notes = structured(result, 1)
    verdict = structured(result, 2)
    llm_calls = result.token_usage.successful_requests
    tokens = result.token_usage.total_tokens
    handoffs = ["Request -> Requirement Analyst", "Requirement Analyst -> Researcher", "Researcher -> Reviewer"]
    print(f"  -> {verdict.verdict}, score {verdict.score}/10")

    revisions = 0
    while verdict.verdict == "needs_changes" and revisions < MAX_REVISIONS:
        revisions += 1
        handoffs += ["Reviewer -> Researcher (changes requested)", "Researcher -> Reviewer"]
        print("[crew] reviewer asked for changes, running research + review again")
        # placeholders filled by kickoff(inputs=...), CrewAI interpolates them into both tasks
        extra = "\n\nSpecification:\n{spec}\n\nPrevious findings:\n{previous_findings}"
        research, review = research_and_review_tasks(researcher, reviewer, extra_context=extra)
        retry = Crew(agents=[researcher, reviewer], tasks=[research, review],
                     process=Process.sequential, verbose=VERBOSE)
        result = retry.kickoff(inputs={
            "request": request,
            "feedback": feedback_text(verdict.feedback_for_researcher),
            "spec": spec.model_dump_json(indent=2),
            "previous_findings": notes.model_dump_json(indent=2),
        })
        notes = structured(result, 0)
        verdict = structured(result, 1)
        llm_calls += result.token_usage.successful_requests
        tokens += result.token_usage.total_tokens
        print(f"  -> {verdict.verdict}, score {verdict.score}/10")
    handoffs.append("Reviewer -> final report")

    meta = {"seconds": time.perf_counter() - start, "llm_calls": llm_calls, "tokens": tokens,
            "revisions": revisions, "handoffs": handoffs}
    report = render_report("CrewAI", request, spec, notes, verdict, meta)
    return {"spec": spec, "research": notes, "review": verdict, "meta": meta, "report": report}


if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else "hr_assistant"
    out = run_crewai(SAMPLES[name])
    print()
    print(out["report"])
