# 3. Low-level design

## 3.1 API

REST + JSON, versioned under `/v1`. Auth: bearer token from SSO, checked at the gateway and again in
the API (user id, roles, projects). Every response carries `X-Request-ID`. A design run takes 10-90 s,
so it is asynchronous: start it, then follow progress with server-sent events or polling.

| Method | Path | What | Role |
|---|---|---|---|
| POST | `/v1/sessions` | Start a session for a project `{project_id, title}` -> `{session_id}` | consultant |
| GET | `/v1/sessions/{session_id}` | Session with its runs and design versions | project member |
| POST | `/v1/sessions/{session_id}/close` | Close; data kept per retention policy | consultant |
| POST | `/v1/sessions/{session_id}/documents` | Upload requirements (PDF / DOCX / MD, <= 10 MB) -> `{document_id}` | consultant |
| POST | `/v1/sessions/{session_id}/runs` | Start a design run `{document_ids or text, areas?}` -> `202 {run_id}` | consultant |
| GET | `/v1/runs/{run_id}` | Status, current step, result when done | project member |
| GET | `/v1/runs/{run_id}/events` | Progress as server-sent events (step started / done, fallback used) | project member |
| POST | `/v1/runs/{run_id}/approval` | `{decision: approve / reject / request_changes, comments}` | reviewer |
| GET | `/v1/designs/{design_id}/export?format=md\|docx` | Approved design document + checklist | project member |
| POST | `/v1/designs/{design_id}/tasks` | Draft tracker tasks from the checklist (after approval) | consultant |
| POST | `/v1/chat` | `{session_id?, question}` -> answer with citations, or "not in our documents" | consultant |
| POST | `/v1/knowledge/search` | Search without the LLM | consultant |
| POST | `/v1/admin/ingestion-jobs` | Re-index a source | knowledge owner |
| GET | `/health`, `/ready` | Liveness, readiness | - |

Errors use one shape: `{"error": "<code>", "message": "...", "request_id": "..."}`.

| HTTP | error | When |
|---|---|---|
| 400 / 422 | `invalid_input`, `request_too_long`, `unsupported_file` | validation |
| 401 / 403 | `unauthenticated`, `forbidden` | no token / not in the project / wrong role |
| 404 | `not_found` | also for other projects' ids (don't reveal they exist) |
| 409 | `invalid_state` | e.g. approving a run that is not waiting for approval |
| 422 | `rejected_input` | guardrails rejected the request (injection, secrets) |
| 429 | `rate_limited` | per-user limit, with `Retry-After` |
| 503 | `busy`, `llm_unavailable` | capacity or model down; the run continues with fallbacks where possible |

## 3.2 Agents

| Agent | Input | Output | Tools | Model | Limits | Fallback |
|---|---|---|---|---|---|---|
| Supervisor | state summary | next step + reason | - | rules; small model only when several moves are allowed | 10 rounds, 180 s run budget | rule choice |
| Requirement Analyst | requirement text (PII redacted) | `RequirementSpec` | - | large (structured output) | 30 s, 2 attempts | rule-based spec (day 18) |
| Knowledge Retriever | spec | `KnowledgePack` | `kb_search` | none (search + rerank) | 5 s per search, 40 calls | broader search, then empty pack |
| Tenant Inspector | spec, tenant link | `TenantSnapshot` | `cxone_list_*` (read-only) | none | 10 s per call, cached 15 min | "tenant not checked" note |
| Solution Designer | spec, knowledge, tenant, reviewer comments | `SolutionDesign` | - | large (structured output) | 45 s, 2 attempts | template design from references (day 18) |
| Validator | design, spec, knowledge, tenant | `ValidationResult` | - | rules + small model for citation support | 20 s | rules only |
| Human approval | design + validation | `ApprovalRecord` | - | - | waits (checkpointed), reminder after 2 days | - |

Agents only get the tools in their allowlist (day 22). The designer and analyst have no tools: they
can't fetch anything a prompt injection asks for.

## 3.3 Data structures

Pydantic models (shortened). They are the structured-output schemas for the LLM, the API response
bodies and the stored records.

```python
class RequirementItem(BaseModel):
    id: str                                    # REQ-1, REQ-2 ...
    area: Literal["channels", "routing", "ivr", "digital", "integration", "wem", "qm",
                  "reporting", "compliance", "other"]
    text: str                                  # as stated by the customer
    priority: Literal["must", "should", "could"] = "must"
    source: str | None                         # document + page, for traceability

class RequirementSpec(BaseModel):
    summary: str
    objectives: list[str]
    requirements: list[RequirementItem]
    constraints: list[str]                     # region, compliance, deadline, budget, languages
    volumes: dict[str, str]                    # "voice": "40k calls/month", "agents": "120"
    open_questions: list[str]
    clarity: Literal["clear", "partly_clear", "unclear"]

class Reference(BaseModel):
    id: str                                    # R1, R2 ... within this run
    source: str                                # doc id + section
    doc_type: Literal["product_doc", "playbook", "template", "past_design", "release_note"]
    release: str | None
    text: str
    score: float

class KnowledgePack(BaseModel):
    references: list[Reference]
    coverage: dict[str, float]                 # requirement id -> best match score
    uncovered: list[str]                       # requirement ids with no good match

class TenantSnapshot(BaseModel):
    tenant_ref: str                            # internal id, never the credentials
    read_at: datetime
    skills: list[dict]; teams: list[dict]; points_of_contact: list[dict]; hours_of_operation: list[dict]
    errors: list[str]                          # what could not be read

class Recommendation(BaseModel):
    requirement_ids: list[str]
    component: str                             # e.g. "ACD routing", "Studio IVR", "CRM integration"
    recommendation: str
    config_items: list[str]                    # concrete things to create / change
    tenant_gap: str | None                     # what is missing compared with the tenant today
    references: list[str]                      # R ids; empty = no source, needs expert review
    confidence: Literal["high", "medium", "low"]
    risks: list[str]

class SolutionDesign(BaseModel):
    version: int
    architecture_summary: str
    recommendations: list[Recommendation]
    checklist: list[str]
    open_questions: list[str]

class ValidationResult(BaseModel):
    passed: bool
    issues: list[str]                          # "REQ-4 not addressed", "R7 does not support ..."
    unsupported_claims: int

class ApprovalRecord(BaseModel):
    run_id: str; design_version: int; reviewer_id: str
    decision: Literal["approve", "reject", "request_changes"]
    comments: str; decided_at: datetime
```

Stored in Postgres (simplified):

| Table | Key columns |
|---|---|
| `projects` | id, customer_id, name, region, members |
| `sessions` | id, project_id, created_by, status, created_at |
| `documents` | id, session_id, object_key, sha256, pages, pii_found |
| `runs` | id, session_id, status, request_id, current_step, started_at, finished_at, tokens, cost_usd |
| `designs` | id, run_id, version, spec_json, design_json, validation_json |
| `approvals` | id, run_id, design_version, reviewer_id, decision, comments, decided_at |
| `audit_events` | id, request_id, user_id, project_id, event, detail_json, at |
| `chunks` (pgvector) | id, source_id, doc_type, product_area, release, access_level, text, embedding |
| LangGraph checkpoints | thread_id = run_id (checkpointer tables) |

## 3.4 Tool interfaces (MCP)

All tools have JSON schemas, are registered with an access policy (agent allowlist, read-only flag,
project scope, call limits) and are called through the guardrail middleware (day 22).

| Tool | Server | Input | Output | Side effects |
|---|---|---|---|---|
| `kb_search` | knowledge | `{query: str (2-200), top_k: 1-8, doc_types?: [...], release?: str}` | `[{source, doc_type, release, text, score}]` | none |
| `kb_get_section` | knowledge | `{source: str}` | `{source, text}` | none |
| `cxone_list_skills` | cxone-config | `{tenant_ref: str, media_type?: str}` | `[{id, name, media_type, active}]` | none (read-only OAuth scope) |
| `cxone_list_teams` | cxone-config | `{tenant_ref}` | `[{id, name, agent_count}]` | none |
| `cxone_list_points_of_contact` | cxone-config | `{tenant_ref}` | `[{id, name, media_type, script}]` | none |
| `cxone_get_hours_of_operation` | cxone-config | `{tenant_ref}` | `[{id, name, timezone, days}]` | none |
| `tracker_create_draft_tasks` | tracker | `{design_id, tasks: [{title, description}]}` | `{draft_ids}` | creates drafts only, needs an approved design |

`tenant_ref` maps to OAuth credentials stored in the vault for that customer; the tools never see or
return the credentials. The CXone endpoints and scopes behind these tools are to be confirmed in the
CXone developer documentation.

Example schema:

```json
{
  "name": "cxone_list_skills",
  "description": "List the skills configured in the customer's CXone tenant (read-only).",
  "inputSchema": {
    "type": "object",
    "properties": {
      "tenant_ref": {"type": "string", "pattern": "^tnt_[a-z0-9]{8}$"},
      "media_type": {"type": "string", "enum": ["voice", "chat", "email", "sms", "social", "work_item"]}
    },
    "required": ["tenant_ref"],
    "additionalProperties": false
  }
}
```

## 3.5 Workflow logic

LangGraph state graph with a supervisor (day 18), a checkpointer (Postgres) and an interrupt before
approval (day 14).

```mermaid
stateDiagram-v2
    [*] --> InputChecks
    InputChecks --> Rejected: injection / secrets / too long
    InputChecks --> Analyse
    Analyse --> NeedsClarification: clarity = unclear
    Analyse --> Gather
    state Gather {
        [*] --> Retrieve
        [*] --> InspectTenant
    }
    Gather --> Design
    Design --> Validate
    Validate --> Design: issues and revisions < 2
    Validate --> AwaitApproval: passed, or revisions used up (issues shown)
    AwaitApproval --> Design: request_changes
    AwaitApproval --> Closed: reject
    AwaitApproval --> Approved: approve
    Approved --> [*]
    NeedsClarification --> [*]
    Rejected --> [*]
    Closed --> [*]
```

Rules the supervisor can't override (the LLM only chooses between allowed moves):

- at most 10 rounds, 180 s run budget, 2 attempts per stage, 2 design revisions before approval
- retrieval and tenant inspection run in parallel; tenant inspection is skipped when no tenant is linked
- a stage that fails all attempts uses its fallback, and the design says so
- nothing is exported or sent to the tracker without an `approve` record for that design version
- after `request_changes`, the reviewer's comments go to the designer; the new version needs a new approval

Run status values: `queued -> running -> awaiting_approval -> approved | rejected | needs_clarification | failed`.
