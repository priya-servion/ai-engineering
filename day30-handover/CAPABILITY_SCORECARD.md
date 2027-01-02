# AI Engineer (FDE) capability scorecard (Step 6)

Levels 1-4 as in `ASSESSMENT_RUBRIC.md`. The evidence column is filled from the repository; the score
columns are for the participant (self) and the mentor.

| Capability | Evidence in the repository | Self (1-4) | Mentor (1-4) | Notes / gaps |
|---|---|---|---|---|
| Python and API basics | `day01-python-basics`, `day03-fastapi` (CRUD, JWT, tests, Docker) | | | |
| LLM fundamentals and structured output | `day04-llm-basics`, `day05-llm-connector` (provider-independent, validated JSON, retries) | | | |
| Context engineering | `day06-context-engineering` (retrieval, scratchpad, history summarisation, token tracking) | | | |
| RAG ingestion and vector search | `day07-rag-ingestion` (Python and C#), `day08-vector-search` | | | |
| RAG pipeline, evaluation, hardening | `day09`, `day10` (golden set, RAGAS), `day11` (chunking benchmark, no-answer behaviour) | | | |
| Agents and LangGraph | `day12-agent-foundations`, `day13-langgraph-basics`, capstone `app/workflow.py` | | | |
| Human in the loop | `day14-human-in-the-loop` (interrupt, approve / reject, resume) | | | Not in the capstone v1.0 (approval step is in the day 26 design) |
| MCP | `day15-mcp-fundamentals`, `day16-mcp-server` (tools, schemas, validation, tests), capstone `app/mcp_tools.py` | | | |
| Multi-agent orchestration | `day17-multi-agent` (LangGraph and CrewAI), `day18-agent-orchestration` (supervisor) | | | |
| Observability | `day19-observability` (Langfuse traces, cost and latency) | | | Capstone has request ids and step timings, no Langfuse yet |
| Evaluation and regression | `day20-eval-regression`, `day28-validation` (golden sets, judge with calibration, baselines) | | | |
| AI security and guardrails | `day21-ai-security`, `day22-guardrails`, capstone `app/guard.py`, DEF-01 / 04 / 07 / 11 | | | |
| Reliability | `day23-reliability` (retries, timeouts, circuit breaker, fallbacks), capstone fallbacks | | | |
| Docker and CI | `day24-docker` (dev / prod images), `day25-ci` (lint, tests, audit, image smoke test) | | | Capstone not yet in the CI matrix |
| System design | `day26-system-design` (HLD, LLD, threat model, cost and latency) | | | |
| Integration | `day27-capstone` (FastAPI + LangGraph + RAG + MCP + sessions + UI) | | | |
| Validation and defect management | `day28-validation` (13 defects found, critical / high fixed and retested) | | | |
| Code review and release | `day30-handover/CODE_REVIEW.md`, v1.0 release notes | | | |
| Demonstration | `day29-demo` (deck, script, rehearsal) and the demo itself | | | |

## Criteria summary

| Criterion | Weight | Self | Mentor | Evidence to discuss |
|---|---|---|---|---|
| Technical knowledge | 25 % | | | Architecture walkthrough (day 29), design trade-offs (day 26, code review) |
| Implementation quality | 30 % | | | Capstone code, tests, code review findings |
| Problem solving | 20 % | | | Issues resolved list in `day29-demo/CONTRIBUTIONS.md`, defect log |
| Testing and validation | 15 % | | | Day 20, day 28 results |
| Communication and demo | 10 % | | | Day 29 demo, this handover |
| **Overall** | | | | |

## Strengths and development areas (to fill in after the review)

- Strengths:
- Development areas:
- Agreed next learning goal:
