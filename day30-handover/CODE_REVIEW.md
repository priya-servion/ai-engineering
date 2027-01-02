# Code review: CXone Implementation Assistant (Step 2)

Scope: `day27-capstone/app` (about 1,600 lines), its tests and the parts it imports from days 16, 21 and 23,
after the day 28 fixes. Reviewed for architecture, security, reliability, maintainability and readability.
Formatting is left to ruff (day 25); this review is about why the code is built the way it is.

## What works well

- **The workflow is a graph of small, testable steps.** Each node has one job, a time in the trace and a
  rule-based fallback, so a failing LLM call gives a `partial` proposal instead of an error.
- **The model's output is checked by code.** `validate` removes citations and requirement ids that don't
  exist; the chat removes unknown citations and runs the output guard. A made-up source never reaches the user.
- **One contract.** Every request and response is a pydantic model (`schemas.py`), so `/docs`, `API.md`,
  the UI and the tests describe the same thing.
- **Reuse by import.** The day 16 MCP server is unchanged; day 21 and day 23 are imported, not copied.
- **Failure modes are designed, not accidental.** Vector search failing -> keyword search with a warning;
  MCP down -> proposal without a checklist; vague or off-topic text -> questions back.
- **Tests check properties, not wording,** which is what keeps them stable with an LLM.

## Design trade-offs (kept on purpose)

| Choice | Price | Why it is still right for v1.0 |
|---|---|---|
| SQLite + Chroma in the process | One instance only | No extra services to run for a demo or a pilot; the day 26 design shows the scaled version |
| MCP server started over stdio for each proposal | About a second per proposal | Same protocol as a real MCP host, no shared state; see CR-10 |
| Rule-based offline mode | Weaker analysis and follow-ups (DEF-08) | Tests and demos without a key; it is also the fallback |
| Regex personal data masking | Misses names without a title, addresses | No external service; an NER model is on the list |

## Findings

| Id | Area | Finding | Why it matters | Decision |
|---|---|---|---|---|
| CR-01 | Reliability | `POST /v1/documents` is `async` but calls the blocking `add_document` (embedding + SQLite) directly | While a PDF is embedded, the event loop is blocked and every other request waits | **Fixed:** `run_in_threadpool` |
| CR-02 | Security | Ids are 10 hex characters (40 bits); without a login the session id is the only protection | Short ids are easier to guess | **Fixed:** full 128-bit uuid |
| CR-03 | Security | The `customer` field and session titles are stored unmasked | A name typed there ends up in the database, unlike the requirements text | **Fixed:** masked like the input |
| CR-04 | Maintainability | Analysis logic duplicated in `main.py` and the workflow node; the endpoint fell back to rules silently | Two copies drift apart; the caller can't tell a rule-based answer from the LLM's | **Fixed:** one `analyze_requirements()`; `X-Analysis` header |
| CR-05 | Performance | `/ready` loads the text of every chunk to count them | A health check that grows with the knowledge base | **Fixed:** `COUNT(*)` |
| CR-06 | Correctness | A built-in file removed from `knowledge/cxone` stays in the index | Deleted guidance keeps being cited | **Fixed:** removed at startup |
| CR-07 | Usability | `TOP_K=three` crashes with a ValueError traceback | Config errors should say what to fix | **Fixed:** `ConfigError` naming the setting |
| CR-08 | API contract | `DELETE /v1/documents/{id}` has no response model | Not in `/docs`, not checked | **Fixed:** `DeletedOut` |
| CR-09 | Maintainability | `validate` changes the draft objects in place | Surprising when reading the graph state; works because the draft is not reused | Backlog: return a new draft |
| CR-10 | Performance | MCP server process started per proposal | Adds latency and a process per request | Backlog: one long-lived session with a health check |
| CR-11 | Performance | Keyword search reads all chunks on each query | Fine for hundreds of chunks, not for tens of thousands | Backlog: SQLite FTS5 index |
| CR-12 | Release | `requirements.txt` has ranges, not pinned versions | A rebuild can pick up a new major version | Release step: `pip freeze > requirements.lock.txt` from the tested environment |

Every fixed finding has a test in `day27-capstone/tests/test_review_fixes.py`, except CR-01 and CR-08, which the
existing upload and delete API tests cover. Earlier defects from the day 28 validation are in `day28-validation/DEFECT_LOG.md`.

## Security checklist

| Check | Status |
|---|---|
| Secrets only in `.env`, never in code, image or responses | yes (ST-10, day 24 dockerignore) |
| User input screened for prompt injection | yes, rule-based (limits in LIMITATIONS.md) |
| Retrieved documents marked as untrusted in the prompt | yes, random boundary per request |
| Personal data masked before the LLM and storage | yes (DEF-01, DEF-07, CR-03) |
| LLM answers checked before display | yes, day 21 output guard (DEF-04) |
| Tools: allowlist, read-only only | yes (DEF-11) |
| Errors without internals | yes, one error body with a request id |
| Authentication / authorisation | **no**: not in v1.0, first item for a pilot |
| Rate limiting | **no**: backlog |

## Verdict

Approved for the v1.0 release as a demo / pilot version for one team, with CR-09 to CR-12 in the backlog
and authentication required before any wider use.
