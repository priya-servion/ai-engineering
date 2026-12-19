# Day 19 - Tracing and observability with Langfuse

The day 18 multi-agent workflow with Langfuse tracing: a trace per run, spans per stage, generations
per LLM call with tokens and cost, retriever spans, errors / fallbacks and scores.

| File | What it does |
|---|---|
| `tracing.py` | Langfuse client, `observe_step()` (Langfuse observation + local log), trace root, scores, cost estimate |
| `orchestrator.py` | Day 18 workflow, instrumented (marked "Day 19" in the docstring) |
| `run_samples.py` | 7 scenarios incl. timeout, LLM error, tool error and a silent failure -> one trace each |
| `analyze_logs.py` | Latency / token / cost / failure report from `logs/` -> `sample_outputs/observability_report.md` |
| `schemas.py`, `fallbacks.py`, `knowledge_search.py`, `knowledge/` | Same as day 18 (search got an optional document filter) |
| `OBSERVABILITY.md` | Setup, trace structure, latency, tokens, failure examples, dashboard analysis, optimisation recommendations |

## Run

```bash
python -m venv .venv
.venv\Scripts\activate             # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env             # GROQ_API_KEY + Langfuse keys (see OBSERVABILITY.md, step 1)

python orchestrator.py             # one traced run, prints the trace URL
python run_samples.py              # all scenarios -> Langfuse + logs/
python analyze_logs.py             # -> sample_outputs/observability_report.md
```

Without Langfuse keys everything still runs and the local logs are written.
