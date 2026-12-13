# Day 13 - LangGraph basics: state, nodes, edges, conditional routing

| File | What it does |
|---|---|
| `basics_shout_excite.py` | Lecture example: `TypedDict` state, two nodes, edges START → shout → excite → END, `invoke`, and `stream` with `values` / `updates` |
| `workflow.py` | Task: StateGraph with **intake → retrieve → draft → validate** and conditional routing (retry draft, retrieve again, stop for review, no answer) |
| `run_samples.py` | Runs 4 sample questions and saves the path and answers to `sample_outputs/sample_runs.md` |
| `WORKFLOW.md` | Diagram and implementation notes |
| `requirements_parser.py`, `document_search.py` | Tools copied from Day 12, used by the intake and retrieve nodes |

## Run

```bash
python -m venv .venv
.venv\Scripts\activate             # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env             # add GROQ_API_KEY (or LLM_PROVIDER=ollama)

python basics_shout_excite.py      # no LLM needed
python workflow.py "I want to work from Spain for two weeks. What do I need?"
python run_samples.py              # -> sample_outputs/sample_runs.md
```

The handbook PDF is read from `../day09-rag-pipeline/data/`.
