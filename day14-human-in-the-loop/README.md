# Day 14 - Human-in-the-loop: approval checkpoints with LangGraph interrupt

| File | What it does |
|---|---|
| `interrupt_basics.py` | Lecture example: `interrupt()` in a node, `InMemorySaver`, `get_state()`, resume with `Command(resume=...)` |
| `workflow.py` | Day 13 workflow + human approval: generate implementation recommendations, pause for approve / reject / changes, retries and error handling |
| `review_cli.py` | Interactive review in the terminal with a SQLite checkpointer, so you can stop and resume a run later |
| `run_demo.py` | Scripted human answers for 4 scenarios, saves `sample_outputs/demo_runs.md` |
| `playbook_search.py`, `knowledge/playbook.md` | Knowledge source for the recommendations (my notes from days 7-13) |
| `WORKFLOW.md` | Diagram, approval / rejection rules, retry and error handling, resumption |

## Run

```bash
python -m venv .venv
.venv\Scripts\activate             # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env             # add GROQ_API_KEY (or LLM_PROVIDER=ollama)

python interrupt_basics.py         # no LLM needed
python run_demo.py                 # -> sample_outputs/demo_runs.md

# interactive: you are the reviewer
python review_cli.py --thread pilot-1 "We need an internal HR assistant over 200 policy PDFs, on-prem only, pilot in 6 weeks."
# close it while it waits, then later:
python review_cli.py --thread pilot-1
```
