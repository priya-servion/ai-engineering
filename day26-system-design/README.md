# Day 26 - System design: CXone Implementation Assistant

Design of an AI assistant that reads a customer's CXone requirements, retrieves technical knowledge,
checks the customer's tenant configuration, and drafts implementation recommendations for a consultant
to review and approve. It puts together the pieces built on days 5-25: LLM calls with structured
output, RAG, LangGraph agents with a supervisor, human approval, MCP tools, guardrails and security,
reliability, observability, Docker and CI.

A training design, not an official NICE product architecture.

| Step | Document |
|---|---|
| 1. Requirement analysis | [REQUIREMENTS.md](REQUIREMENTS.md) |
| 2. High-level design (architecture diagram, components, data flow) | [HLD.md](HLD.md) |
| 3. Low-level design (APIs, agents, data structures, MCP tools, workflow logic) | [LLD.md](LLD.md) |
| 4. Sequence diagram | [SEQUENCE.md](SEQUENCE.md) |
| 5. Threat model | [THREAT_MODEL.md](THREAT_MODEL.md) |
| 6-7. Cost and latency | [COST_LATENCY.md](COST_LATENCY.md), calculated by [estimate.py](estimate.py) |
| 8. Architecture trade-offs | [TRADEOFFS.md](TRADEOFFS.md) |

Diagrams are Mermaid, so GitHub shows them as pictures; elsewhere paste them into https://mermaid.live.

## In short

- **Flow:** requirements -> Requirement Analyst -> (Knowledge Retriever || Tenant Inspector) ->
  Solution Designer -> Validator -> human approval -> export. A LangGraph supervisor runs it with
  fixed limits; the run pauses for approval and resumes from a checkpoint.
- **Shared platform:** every model call goes through one LLM gateway (guardrails, PII redaction,
  model routing, retries, fallback, cost accounting), as in the video's centralised inference service,
  with sessions and a logging queue for analytics.
- **Safety:** read-only tools to the customer's tenant, writes only as drafts after approval, project-
  scoped retrieval, untrusted documents handled as data.
- **Numbers (estimated):** about $0.01 per design and $32 per month of LLM cost for 40 consultants;
  about 16 s per design, 10.5 s after the optimisations. Tokens are cheap at this scale, so the design
  favours accuracy and reviewer time over token savings.

## Where the earlier days fit

| Part of the design | Day |
|---|---|
| Structured LLM output, provider-independent client | 5 |
| RAG ingestion, vector search, source-aware answers, evaluation, chunking | 7-11 |
| Agents, LangGraph, human approval | 12-14 |
| MCP servers and tools | 15-16 |
| Multi-agent supervisor | 17-18 |
| Tracing | 19 |
| Evals and regression tests | 20 |
| Security, guardrails | 21-22 |
| Retries, timeouts, fallbacks, cache | 23 |
| Docker, CI | 24-25 |
