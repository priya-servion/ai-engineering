# Day 17 - Multi-agent collaboration: CrewAI vs LangGraph

A 3-agent team (Requirement Analyst -> Researcher -> Reviewer) that turns a customer request into
implementation recommendations, built twice: once in LangGraph, once in CrewAI.

| File | What it does |
|---|---|
| `roles.py` | Role / goal / backstory of each agent and the task descriptions, shared by both versions |
| `schemas.py` | Pydantic models passed between the agents (the handoffs) |
| `langgraph_team.py` | LangGraph version: shared state, 3 agent nodes, conditional edge for the review loop |
| `crewai_team.py` | CrewAI version: Agents, Tasks with context, sequential Crew, researcher with a search tool |
| `knowledge_search.py`, `knowledge/docs/` | The researcher's source: the delivery guides from day 16 |
| `report.py` | Consolidated markdown report, same for both frameworks |
| `samples.py` | 3 sample customer requests |
| `run_compare.py` | Runs both frameworks on the samples, saves reports and `sample_outputs/comparison.md` |
| `AGENTS.md` | Roles, tasks, handoffs, shared context, diagram |
| `COMPARISON.md` | Video notes, side-by-side mapping, pros / cons, trade-offs, recommendation |

## Run

Needs Python 3.11 - 3.13 (CrewAI doesn't support 3.14 yet).

```bash
python -m venv .venv
.venv\Scripts\activate             # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env             # add GROQ_API_KEY (or LLM_PROVIDER=ollama)

python langgraph_team.py           # one run, prints the report
python crewai_team.py              # same request with CrewAI (CREW_VERBOSE=true to see the agent loop)
python run_compare.py              # both frameworks x 3 requests -> sample_outputs/
```

On the free Groq tier, `run_compare.py` pauses between runs. If you still hit rate limits,
run one framework at a time with `--only`.
