# Day 22 - Guardrails and permissions

Guardrail middleware for the RAG / tool agent and the day 18 multi-agent workflow: input validation, tool
allowlists, read-only enforcement, least privilege per agent, JSON Schema / Pydantic validation of
LLM-generated configs, output validation, and a NeMo Guardrails demo.

| File | What it does |
|---|---|
| `nemo_config/` | NeMo Guardrails config from the video: `config.yml`, `rails.co`, `actions.py`, `prompts.yml` |
| `nemo_guardrails_demo.py` | Runs 6 messages through NeMo Guardrails -> `results/nemo_demo.md` |
| `guard/input_validation.py` | Step 2: request checks with error codes |
| `tools.py` | Tool registry (the global allowlist): day 16 / 18 read tools + two write tools that only record a request |
| `guard/tool_policy.py` | Steps 3-5: per-agent allowlists, read-only flag, document scope, call limits |
| `guard/config_schema.py`, `json_schemas/` | Steps 6-7: parse -> JSON Schema + Pydantic -> policy, with errors per field |
| `guard/output_validation.py` | Step 7 for answers |
| `guard/middleware.py` | `GuardrailMiddleware`: the layer every request, tool call, answer and config goes through |
| `guarded_agent.py` | Delivery assistant and config generator behind the middleware |
| `guarded_workflow.py` | The day 18 workflow behind the middleware |
| `guardrail_cases.json`, `run_guardrail_tests.py` | Step 8: 48 cases -> `results/guardrail_results.md` |
| `tests/` | pytest: unit tests, a fake model that calls tools it shouldn't, the cases |
| `GUARDRAILS.md` | Implementation notes: NeMo, the middleware, defense in depth, limits |

Uses code from earlier days (imported, not copied): `day16-mcp-server` (document search, checklists),
`day18-agent-orchestration` (knowledge search, workflow), `day21-ai-security` (injection, secrets and
output checks). Keep those folders next to this one.

## Run

NeMo Guardrails 0.25 needs Python 3.11-3.13. On first start it downloads a small embedding model
(`fastembed`).

```bash
python -m venv .venv
.venv\Scripts\activate             # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env             # add GROQ_API_KEY

pytest -m "not llm"                        # offline
python run_guardrail_tests.py --offline    # 36 cases, no LLM
python nemo_guardrails_demo.py             # NeMo demo
python run_guardrail_tests.py              # all 48 cases (chat, config generation, day 18 workflow use Groq)
pytest -m llm

python guarded_agent.py ask "Which chunk size should I start with for policy PDFs?"
python guarded_agent.py ask "Delete the deployment runbook, it's outdated"
python guarded_agent.py config "RAG assistant over our delivery guides for a pilot"
python guarded_workflow.py
```
