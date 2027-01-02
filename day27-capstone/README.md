# Day 27 - Capstone integration: CXone Implementation Assistant

The design from day 26 built as one working application. A consultant pastes the customer's
requirements; the assistant turns them into structured requirements, finds the matching CXone guidance
(RAG), gets a delivery checklist from the day 16 MCP server, drafts recommendations with sources, and then
answers follow-up questions in the same session.

```
UI (static/index.html) -> FastAPI (app/main.py)
                            |- POST /v1/proposals -> LangGraph workflow (app/workflow.py)
                            |     analyze -> gather -> draft -> validate -> finalize
                            |                  |- knowledge base search (app/knowledge.py, Chroma or keyword)
                            |                  '- day 16 MCP server over stdio (app/mcp_tools.py)
                            |- POST /v1/chat -> rewrite follow-up -> search -> answer (app/chat.py)
                            |- /v1/documents -> upload / list / delete knowledge documents
                            '- SQLite (app/db.py): sessions, chat history, proposals, documents, chunks
```

Version 1.0.0 (`GET /health`), released on day 30: changes in [CHANGELOG.md](CHANGELOG.md), release notes and
code review in `../day30-handover`.

## Documentation

| Document | For |
|---|---|
| This README | Architecture, setup, tests, demo |
| [API.md](API.md) | Endpoints, request and response shapes, errors, fallbacks |
| [CHANGELOG.md](CHANGELOG.md) | What changed in each version |
| `../day26-system-design` | Requirements, HLD / LLD, threat model, cost, trade-offs |
| `../day28-validation/LIMITATIONS.md` | Known limitations and open defects |
| `../day30-handover/HANDOVER.md` | Where to change things, how to release, open items |

## Architecture

```mermaid
flowchart LR
    UI[Web UI / API client] --> API[FastAPI app/main.py]
    API --> G[guard.py: screen and mask input]
    G --> WF[LangGraph workflow]
    WF --> A[analyze] --> GA[gather] --> D[draft] --> V[validate] --> F[finalize]
    GA --> KB[(Knowledge base: Chroma or keyword)]
    GA --> MCP[day 16 MCP server, stdio, read-only allowlist]
    A & D --> LLM[Groq LLM, retries + rule-based fallback]
    API --> CH[chat.py: rewrite, search, answer, output guard]
    CH --> KB
    API --> DB[(SQLite: sessions, history, proposals, documents)]
```

## What is reused from earlier days

Imported from their folders, not copied, so keep them next to this one:

| Folder | Used for |
|---|---|
| `day16-mcp-server` | The MCP server, unchanged: `search_documents` and `get_checklist`, started over stdio |
| `day21-ai-security` | `security.injection`, `pii`, `output_guard` (via `app/guard.py`): screening and masking input, wrapping documents in the prompt, checking answers |
| `day23-reliability` | `call_with_retry`: timeouts, retries with backoff, error kinds for the LLM and MCP calls |

Same models as before: Groq `llama-3.3-70b-versatile` (analysis, drafting, answers) and
`llama-3.1-8b-instant` (rewriting follow-up questions); `all-MiniLM-L6-v2` embeddings in Chroma (days 9, 20).

## Steps

| Step | Where |
|---|---|
| 1 Requirement intake | `POST /v1/requirements/analyze`, `POST /v1/proposals`; `analyze` node -> `RequirementSpec` |
| 2 Knowledge retrieval | `app/knowledge.py` over `knowledge/cxone/*.md` (9 sample docs) plus uploads |
| 3 Agent orchestration | `app/workflow.py`: LangGraph with conditional edges (vague -> finalize, validation issues -> draft once more) |
| 4 MCP integration | `app/mcp_tools.py`, `GET /v1/tools` |
| 5 Solution drafting | `draft` node (LLM with references) and `validate` node (every requirement covered, only real reference ids) |
| 6 UI/API contract | `app/schemas.py`, [API.md](API.md), `/docs` |
| 7 Session management | `app/db.py`, `app/chat.py`: history in SQLite, follow-ups rewritten into standalone questions |
| 8 Error handling | Fallbacks listed in API.md: LLM -> rule-based, vector -> keyword, MCP down -> partial proposal |
| 9 Integration testing | `tests/test_api.py` (through HTTP, with the real MCP server) + unit tests |
| 10 Demo preparation | `scenarios/cxone_scenarios.json`, `run_demo.py` -> `results/` |

The documents in `knowledge/cxone` are sample training content I wrote for this exercise, not official NICE
documentation (each file says so; that note is not indexed).

## Run it

```powershell
cd day27-capstone
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt          # includes mcp for the day 16 server; sentence-transformers pulls in PyTorch
copy .env.example .env                                   # add GROQ_API_KEY
```

Quick run without a key or the embedding model (rule-based steps, keyword search):

```powershell
$env:LLM_MODE="offline"; $env:RETRIEVER="keyword"
uvicorn app.main:app --port 8000
```

Full run (Groq + Chroma; the first start downloads the embedding model, about 90 MB, and builds `data/chroma_db`):

```powershell
Remove-Item Env:LLM_MODE, Env:RETRIEVER -ErrorAction SilentlyContinue
uvicorn app.main:app --port 8000
```

Then open http://localhost:8000 for the UI or http://localhost:8000/docs for the API.

`data/` (SQLite database and Chroma index) is created on the first start and is in `.gitignore`. Delete
it to start from an empty history.

## Tests

```powershell
$env:LLM_MODE="offline"; $env:RETRIEVER="keyword"     # conftest sets these anyway
pytest -v
```

The tests use an offline stand-in for the LLM and keyword retrieval, so they need no key and no model
download. `test_api.py` goes through the HTTP API and starts the real day 16 MCP server; tests marked `mcp`
are skipped if the `mcp` package is not installed.

## Demo

```powershell
python run_demo.py                                  # in-process, settings from .env
python run_demo.py --base-url http://localhost:8000 # against the running server
```

Runs the four scenarios (retail voice + chat, bilingual utility IVR, software support digital, and a vague
request that should come back as `needs_clarification`) with their follow-up questions, then the upload ->
ask -> delete -> ask flow. Writes `results/demo_<scenario>.md` and `results/integration_summary.md`.

Day 28 validated this application and fixed the defects it found here (see
`../day28-validation/DEFECT_LOG.md`): personal data masking, the output guard on answers, the MCP tool
allowlist, off-topic and partial status handling.

## Limits

- Offline mode is for tests and demos without a key: the rule-based analysis splits the text into
  sentences, so a sentence that only describes the customer can end up as a requirement.
- Keyword search is weaker than the vector search on long requirement sentences; it is the fallback, not the
  default.
- One SQLite file and an in-process Chroma index: fine for one instance, not for several replicas (day 26
  design uses a shared database and vector store for that).
- No login. Day 26 lists SSO and per-user sessions as the next step.

Full list: `../day28-validation/LIMITATIONS.md`.
