# Day 18 - Agent orchestration: integrated multi-agent workflow v1

| File | What it does |
|---|---|
| `supervisor_basics.py` | The video's supervisor architecture: supervisor + researcher / analyst / writer workers |
| `orchestrator.py` | Workflow v1: supervisor over Requirement Analysis -> Knowledge Retrieval -> Solution Design, with routing, shared state, bounded loops, timeouts and fallbacks |
| `schemas.py` | What each stage writes into the shared state |
| `fallbacks.py` | Rule-based spec and template design, used when an LLM stage keeps failing |
| `knowledge_search.py`, `knowledge/docs/` | Knowledge source (the delivery guides from days 16-17) |
| `run_samples.py` | 5 scenarios (normal, vague, low coverage, timeout, LLM error) -> `sample_outputs/` |
| `WORKFLOW.md` | Diagram, stages, shared state, routing table, limits, timeouts, error handling, observations |

## Run

```bash
python -m venv .venv
.venv\Scripts\activate             # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env             # add GROQ_API_KEY

python supervisor_basics.py        # video example
python orchestrator.py             # one run with the default HR request
python orchestrator.py "your own request here"
python run_samples.py              # all scenarios -> sample_outputs/
```

`SUPERVISOR_MODE=rules` in `.env` runs the supervisor without the LLM (rules only).
