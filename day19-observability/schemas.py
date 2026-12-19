"""What the three stages produce. These live in the shared state."""
from typing import Literal

from pydantic import BaseModel, Field


# Stage 1 - Requirement Analysis
class RequirementSpec(BaseModel):
    summary: str = Field(description="One or two sentences: what is being built and for whom")
    objectives: list[str] = Field(description="Business goals, e.g. 'cut HR ticket volume'")
    functional_requirements: list[str] = Field(description="What the system must do, one per item")
    constraints: list[str] = Field(description="Hosting, data privacy, deadline, budget, languages ...")
    search_queries: list[str] = Field(description="3-5 short keyword queries for the knowledge search")
    clarity: Literal["clear", "unclear"] = Field(
        description="'unclear' if the request is too vague to design anything (no concrete requirement)")
    open_questions: list[str] = Field(description="What we still need to ask the customer")


# Stage 2 - Knowledge Retrieval (built in code, no LLM)
class Reference(BaseModel):
    id: str          # R1, R2, ...
    source: str      # document#section
    text: str
    score: float


class KnowledgePack(BaseModel):
    queries: list[str]
    references: list[Reference]
    covered: list[str]     # requirements / constraints with at least one good match
    uncovered: list[str]   # requirements / constraints the documents don't cover
    coverage: float        # covered / (covered + uncovered)


# Stage 3 - Solution Design
class Recommendation(BaseModel):
    requirement: str = Field(description="The requirement or constraint this addresses")
    recommendation: str = Field(description="What to build or do, concrete")
    references: list[str] = Field(description="Reference ids that support it, e.g. ['R1', 'R3']; empty if none")


class SolutionDesign(BaseModel):
    architecture: str = Field(description="Short description of the proposed solution and its main components")
    recommendations: list[Recommendation]
    risks: list[str]
    next_steps: list[str]


# Supervisor
class RouteDecision(BaseModel):
    next: str = Field(description="One of the allowed options")
    reason: str = Field(description="One sentence why")
