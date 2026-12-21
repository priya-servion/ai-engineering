# Day 20 - Evaluation and regression testing

Repeatable evaluation for the RAG pipeline (days 9-10), an agent's tool use, and the day 18
multi-agent workflow: golden dataset, RAGAS, pytest, groundedness, schema and tool checks, and
regression against a saved baseline.

| File | What it does |
|---|---|
| `golden_dataset.json` | 20 questions from day 10 + category and must_refuse |
| `rag_pipeline.py` | Day 10 pipeline with versioned prompts and 3 configs (baseline + 2 candidates), structured answer mode |
| `metrics.py`, `groundedness.py` | Retrieval metrics, answer correctness, rule-based groundedness, citation and refusal checks |
| `evaluate.py` | Runs a config over the golden set (+ RAGAS with `--ragas`) -> `results/` |
| `regression.py` | Candidate vs baseline -> `results/regression_<candidate>.md`, exit code 1 on regression |
| `agent_tools.py`, `tool_cases.json`, `handbook.py` | Handbook agent with 3 tools and the tool-selection cases |
| `json_schemas/` | JSON Schemas for structured outputs |
| `tests/` | pytest suite (offline tests + `llm` / `embeddings` marked tests) |
| `EVALUATION_REPORT.md` | Method, metrics, tests, regression setup, evaluator limitations, recommendations |

## Run

```bash
python -m venv .venv
.venv\Scripts\activate             # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env             # add GROQ_API_KEY

# 1. tests
pytest -m "not llm and not embeddings"            # offline only, no key / no model download
mkdir results
pytest -v | tee results/pytest_report.txt          # everything (Windows PowerShell: pytest -v > results\pytest_report.txt)

# 2. baseline, saved for later comparisons
python evaluate.py --config baseline --ragas --save-baseline

# 3. regression: one prompt change, one retrieval change
python evaluate.py --config candidate_prompt --ragas
python regression.py candidate_prompt
python evaluate.py --config candidate_retrieval --ragas
python regression.py candidate_retrieval
```

`--ragas` makes many extra LLM calls. On the free Groq tier, leave it out first, check the rest works,
then run the RAGAS evaluations one at a time.

RAGAS uses an LLM as the judge. Set `JUDGE_MODEL` in `.env` (or pass `--judge`) so the judge is not the
same model that wrote the answers; without it the pipeline model judges itself and a note is printed.
For a second opinion, run the same config again with another judge and compare the two CSVs:

```bash
python evaluate.py --config baseline --ragas --judge openai/gpt-oss-120b
python evaluate.py --config baseline --ragas --judge llama-3.1-8b-instant
```

Each RAGAS run also writes the per-question scores to `results/<config>_ragas_<judge>.csv` (pandas),
and the report marks any RAGAS average below its target (`RAGAS_TARGETS` in `evaluate.py`) as
"needs work". Use the model names from your Groq console, the list changes over time.

The workflow tests import the day 18 code from `../day18-agent-orchestration`.
