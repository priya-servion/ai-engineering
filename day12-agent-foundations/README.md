# Day 12 - Agent foundations

A single AI agent that parses an employee's request, searches the handbook,
decides which tool to use and when, and returns one combined answer with sources.
It's built twice, like in the lecture: first by hand, then with LangChain.

| File | What it does |
|---|---|
| `agent_from_scratch.py` | The agent loop by hand: raw HTTP request, tools described in JSON, the loop, token count per request |
| `agent_langchain.py` | The same agent with LangChain `create_agent`, `@tool` functions and a step cap |
| `requirements_parser.py` | Tool 1: requirement parsing (topics, amounts, durations, places). Plain Python |
| `document_search.py` | Tool 2: BM25 search over the handbook sections, with an optional topic filter |
| `tools.py` | Runs a tool by name and logs every real tool run |
| `run_samples.py` | Runs 5 sample queries and saves `sample_outputs/sample_runs.md` |
| `AGENT_WORKFLOW.md` | Workflow diagram and notes: the loop, workflow vs agent, what each part is for |

## Run

```bash
python -m venv .venv
.venv\Scripts\activate             # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env             # add GROQ_API_KEY (or LLM_PROVIDER=ollama)

python requirements_parser.py                                   # tool 1 on its own, no LLM
python agent_from_scratch.py "How many days of annual leave do I get?"
python agent_langchain.py "My laptop was stolen, what do I do?"
python run_samples.py                                           # -> sample_outputs/sample_runs.md
```

The handbook PDF is read from `../day09-rag-pipeline/data/`.
