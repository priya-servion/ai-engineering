# Knowledge handover (Step 8)

For the person who takes over the CXone Implementation Assistant (v1.0). Read this first, then
`day27-capstone/README.md` and `API.md`.

## Repository map

| Folder | What it is | Needed at run time |
|---|---|---|
| `day27-capstone` | The application | Yes |
| `day16-mcp-server` | MCP server with `search_documents` and `get_checklist`, started by the app over stdio | Yes |
| `day21-ai-security` | Injection screening, PII masking, output guard | Yes (imported) |
| `day23-reliability` | `call_with_retry`, error kinds | Yes (imported) |
| `day26-system-design` | Requirements, HLD / LLD, threat model, cost | No, reference |
| `day28-validation` | Golden sets, end-to-end tests, judge, defect log, limitations | No, run before a release |
| `day29-demo` | Deck, script, preflight check | No |
| `day30-handover` | Review, release, scorecard, this file | No |
| other `dayNN-*` | Training exercises | No |

The four run-time folders must stay next to each other: the app finds the others by relative path.

## Set up

```powershell
cd day27-capstone
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.lock.txt     # requirements.txt if the lock file is not there
copy .env.example .env                   # add GROQ_API_KEY
uvicorn app.main:app --port 8000         # UI on /, API docs on /docs
```

Without a key: `$env:LLM_MODE="offline"; $env:RETRIEVER="keyword"` before `uvicorn`.

## Configuration and secrets

- All settings are read in `app/config.py` from the environment / `.env`; a bad number now fails at start
  with the name of the setting.
- `GROQ_API_KEY` is the only secret. It lives in `.env`, which is in `.gitignore`. Never commit it; rotate it
  if it was ever pasted somewhere shared.
- `data/` (SQLite and the Chroma index) is local state, also ignored. Delete it to start clean.

## Run, test, release

| Task | Command |
|---|---|
| Unit and API tests | `cd day27-capstone; pytest -q` |
| End-to-end validation | `cd day28-validation; python run_validation.py --offline` (add `--judge` with a key) |
| Regression over all days | `cd day28-validation; python run_regression.py` |
| Demo readiness | `cd day29-demo; python preflight.py` |
| Release gate | `python day30-handover/release_check.py` |

Keep a baseline per mode (`--save-baseline`) and compare against it after every change.

## Where to change things

| Change | File |
|---|---|
| Prompts for analysis, drafting, answers | `app/workflow.py`, `app/chat.py` |
| Workflow steps and routing | `app/workflow.py` (`Workflow._build`) |
| Retrieval settings, keyword thresholds | `app/knowledge.py`, `app/config.py` |
| Knowledge documents | `knowledge/cxone/*.md` (picked up at start) or `POST /v1/documents` |
| MCP tools the app may call | `ALLOWED_TOOLS` in `app/mcp_tools.py` |
| Input / output safety | `app/guard.py` (uses day 21) |
| API shapes | `app/schemas.py`, then update `API.md` |
| Models | `.env`: `GROQ_MODEL`, `SMALL_MODEL`; judge: `JUDGE_MODEL` |

## How it behaves when something fails

| Failure | What the user gets |
|---|---|
| LLM error or timeout | Rule-based analysis / draft; `X-Analysis: rule-based` on the analyze endpoint, a note in the proposal |
| Vector store not available | Keyword search |
| MCP server down | Proposal is `partial`, with a note |
| Off-topic or vague request | `needs_clarification` with questions |
| Injection in input | 422 `rejected_input` for clear attacks; logged warning for suspicious text |

## Open items

- DEF-08, DEF-13 (low, offline mode): `day28-validation/DEFECT_LOG.md`.
- CR-09 to CR-12: `CODE_REVIEW.md` backlog.
- No login or rate limiting: required before more than one pilot team uses it.
- Knowledge documents are training samples; replace them with approved CXone content.
- Limitations: `day28-validation/LIMITATIONS.md`.

## Contacts and decisions

Design decisions and their reasons are in `day26-system-design` (trade-offs) and `CODE_REVIEW.md` (what was
kept on purpose). Questions about behaviour changes go to the product owner before they are made.
