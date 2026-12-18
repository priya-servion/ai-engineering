"""The three agents and their tasks, written once and used by both frameworks,
so the comparison is about the orchestration and not about different prompts.

CrewAI wants role / goal / backstory per agent and description / expected_output per task.
LangGraph doesn't care, so the LangGraph nodes build their system prompt from the same text.
"""

ANALYST = {
    "role": "Requirement Analyst",
    "goal": "Turn a customer request into a clear, structured specification that the rest of the team can work from",
    "backstory": (
        "You have run discovery workshops for many AI projects. You write down only what the customer "
        "actually asked for, split it into separate requirements and constraints, and list what is still unclear "
        "instead of guessing."
    ),
}

RESEARCHER = {
    "role": "Technical Researcher",
    "goal": "Find implementation guidance in the internal delivery documents for every requirement in the specification",
    "backstory": (
        "You know the team's delivery guides (RAG, agents, security, deployment) well. You always search the "
        "documents before answering, cite the document and section for every recommendation, and say clearly "
        "when the documents do not cover something."
    ),
}

REVIEWER = {
    "role": "Solution Reviewer",
    "goal": "Check that the recommendations cover every requirement, follow the constraints and are backed by sources",
    "backstory": (
        "You are the senior engineer who signs off designs before they go to the customer. You are strict about "
        "missing requirements and recommendations without a source, but you don't ask for changes just to ask."
    ),
}

ANALYSIS_TASK = {
    "description": (
        "Customer request:\n{request}\n\n"
        "Write a requirement specification. Split the request into functional requirements and constraints "
        "(hosting, data privacy, deadline, budget, languages). List open questions for anything not stated. "
        "Add 3-5 short keyword search topics that the researcher should look up."
    ),
    "expected_output": "A RequirementSpec with summary, users, functional requirements, constraints, open questions and search topics.",
}

RESEARCH_TASK = {
    "description": (
        "Using the requirement specification from the analyst, search the internal delivery documents "
        "(use the search tool once per search topic, and more if needed). For each functional requirement and "
        "constraint write one concrete recommendation and cite the source as 'document#section'. "
        "Only use what the documents say. If nothing covers a requirement, put it under gaps with source 'none found'."
        "{feedback}"
    ),
    "expected_output": "ResearchNotes: one finding per requirement or constraint with a cited source, plus the gaps.",
}

REVIEW_TASK = {
    "description": (
        "Original customer request:\n{request}\n\n"
        "Review the specification and the research findings. For every functional requirement and constraint, "
        "say if it is covered by a finding. Flag findings whose source is missing or does not fit the recommendation, "
        "and anything that breaks a constraint. Give a score from 1 to 10. "
        "Verdict 'approved' if every requirement is covered or listed as a gap with an open question, "
        "otherwise 'needs_changes' with short feedback for the researcher."
    ),
    "expected_output": "A ReviewReport with verdict, score, coverage per requirement, issues and feedback for the researcher.",
}

MAX_REVISIONS = 1  # how many times the reviewer can send the research back


def feedback_text(review_feedback):
    """Extra text added to the research task when the reviewer sent it back."""
    if not review_feedback:
        return ""
    return f"\n\nThe reviewer sent your previous findings back with this feedback, fix it:\n{review_feedback}"
