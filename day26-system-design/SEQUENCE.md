# 4. Sequence diagram

From submitting the requirements to an approved design. The request id created at the gateway is on
every call, trace and audit event.

```mermaid
sequenceDiagram
    autonumber
    actor C as Consultant
    participant UI as Web app
    participant GW as API gateway
    participant API as Assistant API
    participant ORC as Orchestrator (LangGraph)
    participant LG as LLM gateway
    participant LLM as Hosted LLM
    participant KB as Retrieval (MCP kb_search)
    participant CX as CXone tenant (MCP read-only)
    participant DB as Postgres
    actor R as Reviewer

    C->>UI: upload requirements, start design
    UI->>GW: POST /v1/sessions/{id}/runs (SSO token)
    GW->>GW: authenticate, rate limit, X-Request-ID
    GW->>API: forward
    API->>API: input checks (size, type, injection, secrets)
    API->>DB: create run (queued), audit event
    API-->>UI: 202 {run_id}
    UI->>API: GET /v1/runs/{run_id}/events (SSE)

    API->>ORC: start run (thread = run_id)
    ORC->>LG: Requirement Analyst prompt
    LG->>LG: redact PII, guardrails, pick large model
    LG->>LLM: structured output: RequirementSpec
    LLM-->>LG: spec
    LG-->>ORC: validated spec (schema check)
    ORC->>DB: checkpoint
    ORC-->>UI: event: requirements analysed

    par knowledge
        ORC->>KB: kb_search per requirement (project-scoped)
        KB-->>ORC: references (cached when repeated)
    and tenant
        ORC->>CX: cxone_list_skills / teams / points of contact
        CX-->>ORC: tenant snapshot (cached 15 min)
    end
    ORC->>DB: checkpoint

    loop at most 2 revisions
        ORC->>LG: Solution Designer prompt (spec, references, tenant gaps)
        LG->>LLM: structured output: SolutionDesign
        alt LLM rate limited or down
            LG->>LG: retry 1s, 2s, 4s, then fallback model
            LG-->>ORC: design (fallback model) or error
            Note over ORC: after the last attempt: template design from references
        else ok
            LLM-->>LG: design
            LG-->>ORC: design
        end
        ORC->>ORC: Validator: requirements covered, citations exist and support the text
        opt citation check
            ORC->>LG: small model: does R3 support this sentence?
            LG-->>ORC: yes / no
        end
    end

    ORC->>DB: save design v1 + validation, status awaiting_approval
    ORC-->>UI: event: ready for review
    Note over ORC,DB: graph interrupted, state in the checkpoint

    R->>UI: open design, check sources
    UI->>API: POST /v1/runs/{run_id}/approval
    API->>API: reviewer role? design version current?
    API->>DB: approval record, audit event

    alt request_changes
        API->>ORC: resume with comments
        ORC->>LG: Solution Designer (revise)
        Note over ORC: validate again, new version, new approval needed
    else reject
        API->>DB: status rejected
    else approve
        API->>DB: status approved
        API-->>UI: export available
        C->>UI: export, draft tracker tasks
        UI->>API: GET /v1/designs/{id}/export, POST /v1/designs/{id}/tasks
    end
```

GitHub renders the diagram; elsewhere paste it into https://mermaid.live.

## Notes

- Steps 1-8 take under a second; the consultant can close the page and come back, the run continues
  and its events are stored.
- The only steps that can wait a long time are the LLM calls and the human approval. The approval
  wait costs nothing: the graph is stopped and resumed from the checkpoint (day 14).
- If the orchestrator restarts during a run, it resumes from the last checkpoint instead of starting
  over.
- Chat questions take a short path: gateway -> API -> retrieval -> LLM gateway -> answer with citations,
  no orchestrator and no approval (nothing is exported or changed).
