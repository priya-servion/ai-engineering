# Individual technical contribution (Step 6)

Everything below is in the `ai-engineer-program` repository, one folder and one commit per day. The capstone
(days 26-29) is built on these pieces, imported from their folders rather than copied.

If this is presented as a team, each person keeps the rows they built and adds their own evidence.

## Components in the capstone

| Component | What I built | Integrated in the capstone as | Evidence |
|---|---|---|---|
| API and contract | FastAPI service, pydantic request / response models, request ids, one error format | `day27-capstone/app/main.py`, `schemas.py`, `API.md` | days 3, 24, 27 |
| RAG pipeline | Ingestion and chunking by section, Chroma + MiniLM embeddings, keyword fallback, relevance threshold, "not covered" answers, document upload / list / delete | `day27-capstone/app/knowledge.py` | days 7-11, 20, 27 |
| Agent workflow | LangGraph graph: analyze -> gather (parallel) -> draft -> validate -> finalize, with conditional routing and one revision | `day27-capstone/app/workflow.py` | days 12-14, 17, 18, 27 |
| MCP integration | MCP server with two read-only tools and input validation; stdio client with allowlist and read-only check | `day16-mcp-server` (unchanged), `day27-capstone/app/mcp_tools.py` | days 15, 16, 27, 28 |
| Sessions and follow-ups | History in SQLite, follow-up questions rewritten into standalone questions before retrieval | `day27-capstone/app/db.py`, `chat.py` | days 6, 27 |
| Security | Prompt injection screening, personal data masking, output guard, tool permissions | `day21-ai-security`, `day27-capstone/app/guard.py` | days 21, 22, 28 |
| Reliability | Timeouts, retries with backoff, error classification, rule-based fallbacks for every LLM step | `day23-reliability`, used by `llm.py` and `mcp_tools.py` | days 23, 27 |
| Delivery | Docker images (dev / prod), GitHub Actions CI with lint, tests, dependency audit, image smoke test | `day24-docker`, `.github/workflows/ci.yml` | days 24, 25 |
| Design | Requirements, HLD, LLD, sequence diagram, threat model, cost and latency estimate | `day26-system-design` | day 26 |
| Validation | Golden datasets, programmatic checks, calibrated LLM judge, regression runner, defect log, validation report | `day28-validation` | day 28 |
| Demo | Deck, script, architecture walkthrough, preflight check, business value | `day29-demo` | day 29 |

## Issues found and resolved

| Issue | Where | Resolution |
|---|---|---|
| Personal data from the requirements reached the LLM and the history (DEF-01, critical) | day 28 | Masking with the day 21 PII code before the workflow and storage |
| Chat answers were shown without any check (DEF-04, critical) | day 28 | Day 21 output guard on every LLM answer |
| An off-topic request came back "completed" (DEF-02) | day 28 | Workflow stops with questions when nothing matches the knowledge base |
| Any tool name was passed to the MCP server (DEF-11) | day 28 | Allowlist plus read-only check per tool |
| Keyword search answered off-topic questions through common words | day 27 | Light stemming and a rule on how many query words must match |
| A gunicorn worker exiting on a missing API key was restarted forever | day 25 | Config check before the server starts; CI checks exit code 1 |
| MCP Python SDK v2 renamed server / client classes | day 16 | Server and client written against the installed version |
| Retry inside the Groq SDK and our own retry multiplied attempts | days 23, 27 | `max_retries=0` on the client, retries only in the reliability layer |

Full defect list with steps, expected and actual results: `day28-validation/DEFECT_LOG.md`.
