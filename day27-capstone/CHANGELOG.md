# Changelog

## 1.0.0 - first release

The CXone Implementation Assistant: requirements in, a cited implementation proposal out, with follow-up
questions and a knowledge base that can be extended.

Built (day 27):
- FastAPI service with a pydantic contract (`API.md`), request ids and one error format
- LangGraph workflow: analyze -> gather (knowledge base + MCP tools in parallel) -> draft -> validate -> finalize
- RAG over CXone documents: Chroma + MiniLM, keyword fallback, upload / list / delete
- Day 16 MCP server for delivery guides and checklists, over stdio
- Sessions and chat history in SQLite; follow-up questions rewritten before retrieval
- Retries, timeouts and rule-based fallbacks for every LLM step (day 23)
- Web UI, demo runner, sample scenarios

Fixed after validation (day 28, `day28-validation/DEFECT_LOG.md`):
- Personal data masked before the LLM, storage and indexing (DEF-01, DEF-07)
- Output guard on chat answers (DEF-04); unknown citations removed (DEF-05)
- Off-topic requests ask questions instead of "completing" (DEF-02); uncovered requirements make the proposal partial (DEF-03)
- Recommendations for invented requirement ids removed (DEF-06)
- MCP tool allowlist and read-only check (DEF-11)
- Blank input rejected, upload size read safely, suspicious input logged (DEF-09, DEF-10, DEF-12)

Demo additions (day 29): proposal time, chat warnings and an upload panel in the UI.

Fixed after code review (day 30, `day30-handover/CODE_REVIEW.md`):
- Uploads no longer block the event loop (CR-01)
- Full-length random ids (CR-02); names in session titles masked (CR-03)
- One analysis function; `X-Analysis` header says when the rule-based fallback answered (CR-04)
- Cheaper `/ready` (CR-05); removed built-in files leave the index (CR-06)
- Clear config errors for numbers (CR-07); response model for document delete (CR-08)

Known open issues: DEF-08, DEF-13 (low, offline mode only), CR-09 to CR-12 (backlog). Limitations:
`day28-validation/LIMITATIONS.md`.
