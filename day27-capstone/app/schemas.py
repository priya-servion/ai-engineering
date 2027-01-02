"""Step 6: the UI/API contract. Every request and response body is one of these models, so the
OpenAPI page (/docs) and API.md describe exactly what the UI sends and gets back.
RequirementSpec and SolutionDraft are also the structured-output schemas for the LLM."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Area = Literal["routing", "ivr", "callback", "digital", "virtual_agent", "crm_integration", "wem", "quality",
               "reporting", "security_compliance", "other"]


# ---------- what the LLM produces ----------
class Requirement(BaseModel):
    id: str = Field(description="REQ-1, REQ-2, ... in order")
    area: Area = Field(description="CXone area the requirement belongs to")
    text: str = Field(description="The requirement in one sentence, as the customer means it")
    priority: Literal["must", "should", "could"] = "must"


class RequirementSpec(BaseModel):
    summary: str = Field(description="One or two sentences: who the customer is and what they want")
    requirements: list[Requirement]
    constraints: list[str] = Field(default_factory=list, description="Deadlines, compliance, languages, budget")
    open_questions: list[str] = Field(default_factory=list, description="What is unclear and must be asked")


class Recommendation(BaseModel):
    requirement_ids: list[str] = Field(description="Which REQ ids this covers")
    area: Area
    recommendation: str = Field(description="What to configure and why, two or three sentences")
    config_items: list[str] = Field(default_factory=list, description="Concrete items to create or change")
    references: list[str] = Field(default_factory=list, description="Reference ids (R1, R2 ...) it is based on")
    confidence: Literal["high", "medium", "low"] = "medium"


class SolutionDraft(BaseModel):
    overview: str = Field(description="Short overview of the proposed CXone setup")
    recommendations: list[Recommendation]
    risks: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)


# ---------- shared pieces of responses ----------
class Reference(BaseModel):
    id: str                                    # R1, R2 ... within one response
    origin: Literal["cxone_kb", "delivery_guides"]
    source: str                                # file#section
    text: str
    score: float


class ChecklistItem(BaseModel):
    category: str
    item: str
    reason: str


class Checklist(BaseModel):
    title: str
    project_type: str
    items: list[ChecklistItem]


class StepTrace(BaseModel):
    step: str
    ms: int
    note: str = ""


# ---------- requests ----------
# leading/trailing spaces are removed before the length checks, so "     " is not a question (DEF-09)
class SessionCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(default="", max_length=120)


class RequirementsIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    requirements: str = Field(min_length=30, max_length=8000,
                              description="The customer's requirements in plain text (workshop notes, BRD extract)")


class ProposalIn(RequirementsIn):
    session_id: str | None = Field(default=None, description="Continue a session; a new one is created if empty")
    customer: str = Field(default="", max_length=120)


class ChatIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    session_id: str | None = None
    question: str = Field(min_length=3, max_length=1000)


# ---------- responses ----------
class SessionOut(BaseModel):
    session_id: str
    title: str
    created_at: str


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    at: str


class SessionDetail(SessionOut):
    messages: list[Message]
    proposals: list[dict]                       # [{proposal_id, status, created_at, summary}]


class ProposalOut(BaseModel):
    proposal_id: str
    session_id: str
    request_id: str
    status: Literal["completed", "partial", "needs_clarification"]
    spec: RequirementSpec
    overview: str
    recommendations: list[Recommendation]
    references: list[Reference]
    checklist: Checklist | None
    risks: list[str]
    next_steps: list[str]
    open_questions: list[str]
    warnings: list[str]                         # fallbacks used, tools unavailable, validation issues
    trace: list[StepTrace]
    created_at: str


class ChatOut(BaseModel):
    session_id: str
    request_id: str
    answer: str
    standalone_question: str                    # the follow-up rewritten for the retriever
    sources: list[Reference]
    answered_from_documents: bool
    warnings: list[str]


class DocumentOut(BaseModel):
    document_id: str
    filename: str
    origin: Literal["builtin", "upload"]
    chunks: int
    uploaded_at: str
    notes: list[str] = []                       # upload only: duplicate, personal data masked


class DeletedOut(BaseModel):
    deleted: str
    filename: str


class ErrorOut(BaseModel):
    error: str
    message: str
    request_id: str
