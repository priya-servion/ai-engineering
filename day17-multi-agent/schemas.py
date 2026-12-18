"""What each agent hands to the next one. Both the LangGraph and the CrewAI version use these."""
from typing import Literal

from pydantic import BaseModel, Field


# Agent 1 -> Agent 2
class RequirementSpec(BaseModel):
    project_summary: str = Field(description="One or two sentences: what is being built and for whom")
    users: list[str] = Field(description="Who will use it")
    functional_requirements: list[str] = Field(description="What the system must do, one item per requirement")
    constraints: list[str] = Field(description="Limits: hosting, data privacy, deadline, budget, languages ...")
    open_questions: list[str] = Field(description="Things the request does not say but we need to know")
    search_topics: list[str] = Field(description="3-5 short keyword queries for the researcher, e.g. 'mask PII external LLM'")


# Agent 2 -> Agent 3
class Finding(BaseModel):
    requirement: str = Field(description="The requirement or constraint this finding is for")
    recommendation: str = Field(description="What to do, in one or two concrete sentences")
    source: str = Field(description="Where it comes from, as 'document#section', or 'none found'")


class ResearchNotes(BaseModel):
    findings: list[Finding]
    gaps: list[str] = Field(description="Requirements the documents do not cover")


# Agent 3 -> final output
class CoverageItem(BaseModel):
    requirement: str
    covered: bool
    comment: str


class ReviewReport(BaseModel):
    verdict: Literal["approved", "needs_changes"]
    score: int = Field(ge=1, le=10, description="Overall quality from 1 to 10")
    coverage: list[CoverageItem] = Field(description="One entry per functional requirement and constraint")
    issues: list[str] = Field(description="Problems: missing requirements, unsupported claims, wrong sources")
    feedback_for_researcher: str = Field(description="What to fix if verdict is needs_changes, else empty")
