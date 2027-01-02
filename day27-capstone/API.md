# API and UI contract

Base URL when running locally: `http://localhost:8000`. The interactive version of this page is at
`/docs` (FastAPI builds it from `app/schemas.py`, so the two can't drift apart).

All bodies are JSON except the document upload (multipart form). Every response has an `X-Request-ID`
header. Send your own `X-Request-ID` (letters, digits, `.`, `_`, `-`, max 64) to follow a request through
the logs; otherwise one is generated.

## Endpoints

| Method | Path | What it does |
|---|---|---|
| GET | `/` | Web UI (`static/index.html`) |
| GET | `/health` | Process is up |
| GET | `/ready` | Knowledge base loaded; shows LLM mode, retriever, chunk count, whether the MCP server file exists |
| POST | `/v1/sessions` | Start a session |
| GET | `/v1/sessions/{session_id}` | Messages and proposals of a session |
| POST | `/v1/requirements/analyze` | Requirements text -> structured requirements only (Step 1) |
| POST | `/v1/proposals` | Full workflow: analyze -> retrieve + MCP tools -> draft -> validate |
| GET | `/v1/proposals/{proposal_id}` | A saved proposal |
| POST | `/v1/chat` | Follow-up question in a session, answered from the knowledge base |
| POST | `/v1/documents` | Upload `.md`, `.txt` or `.pdf` into the knowledge base |
| GET | `/v1/documents` | Indexed documents (built-in and uploaded) |
| DELETE | `/v1/documents/{document_id}` | Remove an uploaded document and its chunks |
| GET | `/v1/tools` | Tools offered by the day 16 MCP server |

## POST /v1/proposals

Request (`ProposalIn`):

```json
{
  "requirements": "We are a retail company with 120 agents ... Calls must be routed by topic ... callers should be offered a callback ...",
  "customer": "Retail company",
  "session_id": null
}
```

| Field | Rules |
|---|---|
| `requirements` | required, 30-8000 characters |
| `customer` | optional, max 120 |
| `session_id` | optional; a new session is created when empty, 404 if it doesn't exist |

Response (`ProposalOut`, shortened):

```json
{
  "proposal_id": "prp_3f1c0a9b2e7d4c18a6b05e93f2d71c4a",
  "session_id": "ses_8d02b4c71a6e4f0b9c13d5a827e6f0b3",
  "request_id": "it-retail-1",
  "status": "completed",
  "spec": {
    "summary": "We are a retail company with 120 agents ...",
    "requirements": [
      {"id": "REQ-1", "area": "routing", "text": "Calls must be routed by topic ...", "priority": "must"},
      {"id": "REQ-2", "area": "callback", "text": "When the wait is long, callers should be offered a callback ...", "priority": "must"}
    ],
    "constraints": ["Go-live is planned within 4 months"],
    "open_questions": []
  },
  "overview": "...",
  "recommendations": [
    {"requirement_ids": ["REQ-2"], "area": "callback", "recommendation": "...",
     "config_items": ["Callback offer threshold (estimated wait)", "..."], "references": ["R1"], "confidence": "medium"}
  ],
  "references": [
    {"id": "R1", "origin": "cxone_kb", "source": "queue_callback#When to offer a callback", "text": "...", "score": 7.9},
    {"id": "R6", "origin": "delivery_guides", "source": "security_guidelines#...", "text": "...", "score": 3.0}
  ],
  "checklist": {"title": "...", "project_type": "api", "items": [{"category": "scope", "item": "...", "reason": "base"}]},
  "risks": [],
  "next_steps": ["..."],
  "open_questions": [],
  "warnings": [],
  "trace": [{"step": "analyze", "ms": 3, "note": "6 requirements, rule-based (offline mode)"}, "..."],
  "created_at": "2026-12-27T10:15:02Z"
}
```

- `status`
  - `completed`: every step worked and every requirement has a supporting document.
  - `partial`: a fallback was used, validation found problems, or a requirement has no supporting document;
    `warnings` says which.
  - `needs_clarification`: the text was too vague, or nothing in it matched the CXone knowledge base (not a
    contact centre request); `recommendations` is empty and `open_questions` says what to ask.
- Personal data in `requirements` (names after a title, emails, phone numbers, card numbers ...) is replaced
  by placeholders such as `<EMAIL_1>` before the LLM sees it or anything is stored; `warnings` says what was
  masked.
- `references`: `cxone_kb` = the CXone knowledge base (RAG), `delivery_guides` = the day 16 MCP `search_documents` tool.
  Recommendations only cite ids from this list; the validate step removes any other id.
- `checklist`: from the MCP `get_checklist` tool, only when the project has a virtual agent (`agent`) or a CRM
  integration (`api`); `null` otherwise or when the MCP server is down.
- `trace`: one row per workflow step with the time it took.

## POST /v1/requirements/analyze

Same `requirements` field as above. Returns only the `spec` part (`RequirementSpec`).

The `X-Analysis` response header says which analysis answered: `llm`, or `rule-based` (offline mode, or the
LLM failed and the fallback was used; the failure is logged with the request id).

## POST /v1/chat

```json
{"session_id": "ses_8d02b4c71a6e4f0b9c13d5a827e6f0b3", "question": "What happens if the customer doesn't answer it?"}
```

`question`: 3-1000 characters after removing leading and trailing spaces. Without `session_id` a new session is
started. Personal data in the question is masked as for proposals.

```json
{
  "session_id": "ses_8d02b4c71a6e4f0b9c13d5a827e6f0b3",
  "request_id": "...",
  "answer": "... [R1]",
  "standalone_question": "What happens if the customer doesn't answer the callback?",
  "sources": [{"id": "R1", "origin": "cxone_kb", "source": "queue_callback#Routing the callback", "text": "...", "score": 0.61}],
  "answered_from_documents": true,
  "warnings": []
}
```

`standalone_question` is the follow-up rewritten with the chat history; that is what the retriever searched
for. When nothing relevant is found, `answered_from_documents` is `false` and the answer says the knowledge
base doesn't cover it (no guessing). Before an LLM answer is returned, citations of sources that were not
retrieved are removed and the day 21 output guard runs (system prompt leak -> answer blocked; secrets,
personal data, external links removed; HTML escaped); `warnings` lists what was changed.

## Sessions

`POST /v1/sessions` with `{"title": "Retail workshop"}` -> `201 {"session_id", "title", "created_at"}`.

`GET /v1/sessions/{id}` -> the same plus `messages` (`role`, `content`, `at`) and `proposals`
(`proposal_id`, `status`, `summary`, `created_at`). History is in SQLite (`data/assistant.db`), so it
survives a restart.

## Documents

```bash
curl -F "file=@outbound_campaigns.md" http://localhost:8000/v1/documents
```

-> `201 {"document_id": "doc_...", "filename": "outbound_campaigns.md", "origin": "upload", "chunks": 1, "uploaded_at": "...", "notes": []}`

`notes` says when the same content was already indexed, or which kinds of personal data were masked before
indexing.

- Uploading the same content again returns the existing document instead of indexing it twice.
- `DELETE /v1/documents/{id}` -> `{"deleted": "doc_...", "filename": "..."}` (`DeletedOut`).
- Built-in documents (`knowledge/cxone`) can't be deleted through the API (409); edit the files instead.
  They are re-indexed at the next start.

## Errors

Every error has the same body:

```json
{"error": "invalid_input", "message": "requirements: String should have at least 30 characters", "request_id": "..."}
```

| HTTP | `error` | When |
|---|---|---|
| 422 | `invalid_input` | Body doesn't match the schema (missing field, too short / long after trimming spaces, wrong type, not JSON) |
| 422 | `rejected_input` | Requirements or question look like a prompt injection (day 21 rules) |
| 422 | `upload_rejected` | Wrong file type, over 5 MB, not UTF-8, no text (scanned PDF), or the document looks like a prompt injection |
| 404 | `session_not_found`, `proposal_not_found`, `document_not_found` | Unknown id |
| 409 | `builtin_document` | Delete of a built-in document |
| 503 | `not_configured` | `GROQ_API_KEY` missing in `groq` mode |
| 503 | `tools_unavailable` | `GET /v1/tools` when the MCP server can't be started |
| 500 | `internal_error` | Anything unexpected (details only in the server log, with the request id) |

Problems that don't stop the proposal are not errors. They come back in `warnings` and set the status to
`partial`:

| Problem | What happens |
|---|---|
| LLM call fails after retries (rate limit, timeout, bad output) | Rule-based analysis / template draft from the references |
| Vector search fails | Keyword search over the same chunks |
| MCP server missing or not answering | Proposal without checklist and delivery references |
| Requirement with no matching document | Recommendation with confidence `low`, "needs input from a CXone expert" |
| Draft cites a reference that doesn't exist | Id removed; the LLM gets one chance to fix the draft |
| Draft has a recommendation for a requirement id that doesn't exist | Recommendation removed; one chance to fix the draft |
| No requirement matches the knowledge base | `needs_clarification` with the question whether this is a contact centre project |
