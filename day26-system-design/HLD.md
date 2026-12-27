# 2. High-level design

## Architecture

```mermaid
flowchart LR
    subgraph Users
        C[Consultant / architect<br/>web app or Teams]
    end

    subgraph Edge
        GW[API gateway<br/>SSO, rate limits, request ids]
    end

    subgraph App["Assistant service (containers)"]
        API[Assistant API<br/>FastAPI: sessions, designs, approvals, chat]
        ORC[Orchestrator<br/>LangGraph supervisor]
        RA[Requirement Analyst]
        KR[Knowledge Retriever]
        TI[Tenant Inspector]
        SD[Solution Designer]
        VA[Validator]
        HA[Human approval<br/>interrupt + resume]
    end

    subgraph AI["Shared AI platform"]
        LG[LLM gateway<br/>guardrails, PII redaction, model routing,<br/>retries, fallback, token accounting]
        LLM[(Hosted LLMs<br/>large + small model)]
        RAG[Retrieval service<br/>hybrid search + rerank]
        VDB[(Vector index<br/>pgvector)]
        ING[Ingestion pipeline<br/>parse, chunk, embed, tag]
    end

    subgraph Tools["MCP servers"]
        MCX[cxone-config<br/>read-only tools]
        MKB[knowledge tools]
        MTR[tracker tools<br/>draft tasks]
    end

    subgraph Data
        PG[(Postgres<br/>sessions, designs, approvals,<br/>graph checkpoints, audit)]
        RD[(Redis<br/>cache, rate limit counters)]
        OBJ[(Object storage<br/>uploads, exports)]
        Q[[Event queue]]
    end

    subgraph External
        CX[NICE CXone tenant APIs<br/>OAuth 2]
        DOCS[CXone docs, playbooks,<br/>templates, past designs]
        JIRA[Project tracker]
    end

    subgraph Ops
        OBS[Langfuse traces,<br/>metrics, alerts]
        AN[Analytics + evals<br/>quality dashboards]
    end

    C --> GW --> API
    API --> ORC
    ORC --> RA & KR & TI & SD & VA & HA
    RA & SD & VA --> LG --> LLM
    KR --> MKB --> RAG --> VDB
    TI --> MCX --> CX
    HA -->|approved| MTR --> JIRA
    DOCS --> ING --> VDB
    API --> PG & RD & OBJ
    ORC --> PG
    LG --> RD
    API & LG & ORC --> Q --> AN
    API & ORC & LG --> OBS
```

GitHub renders the diagram; elsewhere paste it into https://mermaid.live.

## Components

| Component | Responsibility | Built on |
|---|---|---|
| Web app / Teams bot | Upload requirements, follow progress, review and approve, chat | - |
| API gateway | SSO (OIDC), per-user rate limits, request id, TLS | - |
| Assistant API | Sessions, async design runs, approvals, chat, export; validates input | day 3, 24 |
| Orchestrator | LangGraph supervisor: which agent runs next, bounded loops, timeouts, checkpoints, human-in-the-loop interrupt | day 13, 14, 18 |
| Agents | Requirement Analyst, Knowledge Retriever, Tenant Inspector, Solution Designer, Validator (see LLD) | day 12, 17, 18 |
| LLM gateway | The one way to call a model: guardrails, PII redaction, model routing (large / small), retries, timeouts, fallback model, rate limits, token and cost accounting | day 5, 21-23 |
| Retrieval service | Hybrid search (vector + keyword), metadata filters (product area, release, access), rerank | day 8-11 |
| Ingestion pipeline | Parse docs, chunk by section, embed, tag with source, release, product area, access level | day 7, 11 |
| MCP servers | Tools with schemas and allowlists: CXone config (read-only), knowledge search, tracker drafts | day 15, 16, 22 |
| Postgres | Sessions, specs, designs (versioned), approvals, LangGraph checkpoints, audit log; pgvector for embeddings | - |
| Redis | Retrieval and tenant-config cache, rate-limit counters | day 23 |
| Event queue | Request / response / tool events for analytics and evals (as in the video) | - |
| Observability | Traces per request id, latency, tokens, cost, errors | day 19 |
| CI / deployment | Lint, tests, evals, pip-audit, image build per pull request; containers per environment | day 20, 24, 25 |

## Data flow: requirements to approved design

1. The consultant opens a **session** for a customer project and uploads the requirements. The API checks
   size and type, stores the file, and starts a **design run** (async, returns a run id).
2. The **Requirement Analyst** turns the text into a structured specification (after PII redaction in
   the LLM gateway). Unclear points become open questions.
3. In parallel: the **Knowledge Retriever** searches the knowledge base per requirement (only documents
   this user may see), and the **Tenant Inspector** reads the current tenant configuration through the
   read-only MCP tools.
4. The **Solution Designer** drafts one recommendation per requirement, citing references and noting
   gaps against the tenant.
5. The **Validator** checks it: every requirement addressed, citations exist and support the text,
   config names exist, no unsafe content. Problems send it back to the designer (at most twice).
6. The run **pauses for human approval**. The reviewer approves, rejects or requests changes; changes
   resume the run at the designer with the comments.
7. After approval the design can be **exported** and tracker tasks drafted. Every step is traced and
   audited under the run's request id.

## Cross-cutting

- **Security:** SSO + roles, project-level access on every query and retrieval filter, guardrails on
  input / output / tools, read-only tenant access, approval before export, secrets in a vault.
  Details: THREAT_MODEL.md.
- **Reliability:** timeouts per call / stage / run, retries with backoff, fallback model, rule-based
  fallbacks, circuit breakers, checkpoints so a run resumes after a restart (day 18, 23).
- **Observability:** request id end to end, Langfuse trace per run, metrics for latency, tokens, cost,
  fallbacks, approval rate.
- **Multi-tenancy:** every record carries customer and project ids; retrieval filters and tool calls are
  scoped to the session's project.

## Deployment

Containers (day 24) on the company's Kubernetes or container platform, in the region agreed for
customer data: API and orchestrator workers scale horizontally; ingestion runs as a job; Postgres and
Redis managed services. Dev / test / prod with their own config and secrets; CI (day 25) on every pull
request, evals before release.
