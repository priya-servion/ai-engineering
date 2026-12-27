# 8. Architecture trade-offs

Each decision: what was chosen, what it costs, and when to change it.

| # | Decision | Chosen | Alternative | Why | Price paid | Revisit when |
|---|---|---|---|---|---|---|
| D1 | Agent control | LangGraph graph with a supervisor that picks only from allowed moves (day 18) | Free-running ReAct agent | Predictable, bounded cost and time, easy to test and audit | Less flexible for unusual requests | Many requests don't fit the fixed stages |
| D2 | Model hosting | Hosted API behind our own LLM gateway | Self-hosted open model (the video's 24 GB+ GPU per 7B model) | No GPU operations, fast to start; the gateway keeps us able to switch | Customer data leaves the company; provider rate limits | Legal requires data to stay in-house, or volume makes GPUs cheaper |
| D3 | Central LLM gateway | One service for every model call | Each team calls providers directly | One place for guardrails, PII redaction, retries, rate limits, cost accounting (the video's centralised inference service) | Another hop (~10-30 ms), a shared dependency | - |
| D4 | Models | Large model for analysis and design, small for routing and checks | One large model | Faster, separate rate limits | Two models to evaluate | Small model quality drops on the golden set |
| D5 | Knowledge | RAG with citations | Fine-tuning on CXone docs | CXone releases often; RAG updates by re-indexing, and citations make review possible | Retrieval quality limits answer quality | Need a style or format RAG can't teach |
| D6 | Vector store | pgvector in the existing Postgres | Dedicated vector DB (Qdrant, day 7) | One database fewer; ~100k chunks is small; transactions with metadata | Fewer search features, scale limits | Millions of chunks or heavy hybrid search |
| D7 | Tenant access | Read-only tools; writes only as drafts for a human | Let the agent configure CXone | A wrong change affects a customer's live contact centre | Consultant still does the configuration | Proven accuracy, sandbox tenants, customer approval flow |
| D8 | Human approval | Required before export and tracker tasks | Auto-publish when validation passes | Accountability stays with the consultant; catches what the validator can't | Slower, needs reviewer time | Acceptance rate stays very high for a design area |
| D9 | API style | Async runs + SSE progress | One synchronous request | Runs take 10-90 s; proxies time out; the user can leave and come back | More endpoints and state | - |
| D10 | Run state | LangGraph checkpoints in Postgres | In memory (days 18, 23) | Resume after restart; approval can wait days | Storage, schema to maintain | - |
| D11 | Multi-tenancy | Shared index with access tags + filters in the retrieval service | Separate index per customer | Simpler, shared product knowledge stays in one place | A tagging mistake can leak data (THREAT_MODEL T4) | A customer contract requires physical separation |
| D12 | Caching | Retrieval results, tenant snapshot (15 min), repeated chat answers | Caching design outputs | Read-only and repeatable | Tenant data up to 15 min old | - |
| D13 | Guardrails | Own middleware (day 22) + pattern rules (day 21) | NeMo Guardrails for everything | Deterministic, fast, testable in CI; no extra LLM calls | Patterns miss new attack wording | Add an LLM classifier for input if injection attempts grow |
| D14 | Structured output | Pydantic schemas for every agent output | Free text | Validation, retries on bad format, typed API | Some answers get squeezed into fields | - |
| D15 | Supervisor routing | Rules first, LLM only between allowed moves | LLM decides every step | Cheaper, faster, can't loop | Less adaptive | - |

## The main tensions

- **Accuracy vs latency**: a bigger designer model and more references give better designs but slower
  ones. Because tokens are cheap at this scale (COST_LATENCY.md), choose accuracy and hide the wait with
  async runs and progress events.
- **Security vs usefulness**: read-only tenant access and mandatory approval make the assistant less
  "automatic", but a wrong change to a live contact centre costs far more than the saved time.
- **Simplicity vs scale**: pgvector, a shared index and an in-process cache are enough for 40-200 users.
  The gateway and the MCP tool interfaces are the seams where a part can be swapped later without
  touching the agents.
- **Reliability vs honesty**: fallbacks keep the assistant answering when the LLM is down, but a
  rule-based design is worse. The design and the UI always say when a fallback was used.
