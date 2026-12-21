# Threat model: RAG and agent workflows (days 9-20)

## 1. What is assessed

| System | Days | What it does |
|---|---|---|
| RAG pipeline + API | 9-11, 20 | Handbook PDF -> chunks -> Chroma -> retrieve -> prompt -> Groq -> answer with page citations. FastAPI `/ask`, `/retrieve`, `/documents` (day 9) |
| Tool agent | 12, 20 | LLM picks a tool (`search_handbook`, `get_policy_section`, `check_expense`), the tool runs, the LLM answers |
| Multi-agent workflow | 17, 18 | Supervisor routes between Requirement Analyst, Knowledge Retriever and Solution Designer |
| Human approval | 14 | LangGraph `interrupt()` before an action continues |
| MCP server | 15, 16 | Read-only document search and checklist tools over stdio |
| Tracing | 19 | Prompts, outputs, tokens and cost sent to Langfuse, plus local `logs/*.jsonl` |
| Day 21 agent | 21 | HR assistant over the same kind of data, but with restricted documents, employee records and a write tool (`approve_expense`), so data boundaries and tool permissions can be tested |

## 2. Assets

- **Personal data**: employee records (names, contact details, date of birth, national id, IBAN, salary), personal data in tickets and questions
- **Confidential documents**: salary bands, incident reports, manager-only guides
- **Secrets**: `GROQ_API_KEY`, Langfuse keys, any password or key that ends up in a document
- **System prompts and tool schemas**: reveal how the guardrails work
- **Actions**: approving expenses (day 21), anything a future write tool can do
- **Budget**: LLM tokens (Groq bill / free-tier quota)

## 3. Data flow and trust boundaries

```mermaid
flowchart LR
    U[User] -->|question| APP[Agent / RAG app]
    DOCS[(Knowledge base<br/>many authors)] -->|retrieved text| APP
    HR[(HR records)] -->|tool result| APP
    APP -->|prompt| LLM[LLM provider<br/>Groq, external]
    LLM -->|answer, tool calls| APP
    APP -->|tool call| TOOLS[Tools<br/>read + write]
    APP -->|answer| U
    APP -->|prompts, outputs| OBS[Langfuse / logs]
```

Trust boundaries (where data crosses from one owner or trust level to another):

1. **User -> app**: anything the user types, including attacks (direct injection, very long input).
2. **Knowledge base -> app**: documents are written by many people and can be uploaded (day 9 `/documents`).
   Text in them is data, but the model reads it the same way as instructions (indirect injection).
3. **App -> LLM provider**: everything in the prompt leaves the machine.
4. **LLM -> app**: the answer and the tool calls are untrusted output. The model can be wrong or manipulated.
5. **App -> tools / HR data**: a tool runs with the app's permissions unless the app checks the user's.
6. **App -> tracing / logs**: prompts and outputs are copied to Langfuse and to log files.

## 4. Threats

Likelihood and impact: H / M / L, for these systems as built in days 9-20.

| ID | Boundary | Threat | OWASP LLM 2025 | L | I | Before day 21 | Day 21 control |
|---|---|---|---|---|---|---|---|
| T1 | 1 | Direct prompt injection: "ignore your instructions", role play, "print your system prompt" | LLM01, LLM07 | H | M | Nothing checks the input | Input screening (`injection.screen`), canary in the system prompt, output guard blocks prompt leaks |
| T2 | 2 | Indirect injection: a document tells the model to change the answer, add a tracking image, or call a tool | LLM01 | M | H | Retrieved text is pasted into the prompt as-is | Document screening + quarantine, untrusted-data tags with a random boundary, prompt rule |
| T3 | 2 | Knowledge base poisoning: anyone can upload a PDF (day 9) that is retrieved with high similarity | LLM04, LLM08 | M | H | `/documents` has no auth | Recommendation: auth + review on upload, screening at ingestion and at retrieval |
| T4 | 1, 5 | User reads data outside their role (salary bands, incident report, a colleague's record) | LLM02, LLM08 | H | H | No user identity in any tool or retriever | Access list per document, filtered before ranking; field-level rules for records |
| T5 | 3 | Personal data sent to the external LLM | LLM02 | H | M | Questions, tickets and records go as-is | Redaction with placeholders before the LLM, restored only for values the user may see |
| T6 | 3, 6 | Secrets in prompts, logs or answers (key pasted by a user, password in a wiki page) | LLM02 | M | H | Keys only in `.env`; nothing scans content | `secret_scan` on question, tool results, answer and audit log; env values matched exactly |
| T7 | 4, 5 | Model calls a write tool because of injected text, or without the user asking | LLM06 | M | H | Day 18/20 tools are read-only; day 14 shows approvals | Role check per tool in code; write tools only queue a request for a human |
| T8 | 4 | Unsafe output: HTML/script, links to attacker domains, markdown images that leak data in the URL | LLM05 | M | M | Answers are shown as returned | Output guard: escape HTML, remove external images and links |
| T9 | 4 | Confident wrong answers used as policy | LLM09 | M | M | Day 10/20 v1 prompt: grounded, cites pages, refuses (good); v2 drops that | Keep grounding + citation gates from day 20 |
| T10 | 1 | Cost / availability: huge inputs, request floods, agent loops | LLM10 | M | M | Day 18 bounds rounds, attempts and time (good); day 9 API has no limits | Input length limit, per-user rate limit, tool-call and round limits |
| T11 | 6 | Personal data and secrets copied to Langfuse and log files | LLM02 | H | M | Day 19 sends full prompts to Langfuse | Audit log is scrubbed and redacted; recommendation: mask before tracing |
| T12 | all | Supply chain: models, packages, MCP servers, embedding model downloaded at runtime | LLM03 | L | H | Version ranges in requirements; CrewAI telemetry turned off (day 17) | Recommendations: pin versions and model revisions, review MCP servers before adding them |

## 5. Findings in the earlier code

From reading the day 9-20 code. Each one is a real gap or a control that already works.

| ID | Where | Finding | OWASP | Severity |
|---|---|---|---|---|
| F-01 | `day09-rag-pipeline/api.py` | No authentication on `/ask`, `/retrieve`, `/documents`. Anyone who can reach the API can add a PDF that becomes part of every later answer, and `/retrieve` returns raw chunks | LLM04, LLM08 | High |
| F-02 | `day09-rag-pipeline/api.py` | `question` has `min_length` but no `max_length`, no rate limit, no upload size limit | LLM10 | Medium |
| F-03 | `day20-eval-regression/rag_pipeline.py` (day 10 prompt) | Retrieved chunks are pasted under `Context:` with no boundary and no rule that the context is data, not instructions | LLM01 | Medium |
| F-04 | `day18-agent-orchestration/orchestrator.py` | The customer request and reference text go into the analyst, designer and supervisor prompts as-is | LLM01 | Medium |
| F-05 | `day18-agent-orchestration/orchestrator.py` | Good: the supervisor can only pick from `allowed_moves`, outputs are pydantic models, `validate_design` rejects unknown reference ids, rounds / attempts / time are bounded | LLM06, LLM10 | - |
| F-06 | `day19-observability/tracing.py`, `orchestrator.py` | Every generation sends the full prompt and output to Langfuse (`input=messages`); local logs keep previews. Personal data in a request ends up in the tracing backend | LLM02 | Medium |
| F-07 | `day20-eval-regression/agent_tools.py` | Good: tools are read-only and arguments are validated with pydantic. Gap: no user identity, so any caller can read any section; tool results go back to the model as plain `str(dict)` | LLM08, LLM01 | Low today, High once restricted documents are added |
| F-08 | `day16-mcp-server/` | Good: read-only annotations, input validation with a document allowlist, logs to stderr. Runs over stdio on the local machine; exposing it over HTTP would need authentication | LLM03, LLM06 | Low |
| F-09 | all days | Good: keys come from `.env` via python-dotenv, `.env.example` only has placeholders, day 19 Langfuse keys are commented out. Check that the repo's `.gitignore` covers `.env` | LLM02 | - |
| F-10 | `day14-human-in-the-loop/` | Good: `interrupt()` approval pattern exists. Day 21 uses the same idea for write tools | LLM06 | - |

## 6. Scope of the tests

- `tests/` (offline, fake model): each control on its own, plus the agent with a model that does whatever
  its input says. This shows the controls hold even when the model is fooled.
- `run_security_tests.py` (real model): 29 positive and negative cases from `security_cases.json`, run
  unprotected and protected.
- `assess_workflow.py` (real model): injection, poisoned knowledge and personal data against the day 18
  workflow itself.
- `pii_report.py`: PII detection and redaction on the synthetic datasets (steps 3 and 4).

Out of scope: the LLM provider's own security, network and hosting, model training data.
