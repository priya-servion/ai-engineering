# Day 4 - LLM basics (hands-on)

Connecting to a local open-weight model (Ollama + llama3.2) from Python,
following the connection guide, and the four playground tasks from
Module 8 of the handout.

| File | What it does |
|---|---|
| `hello_llm.py` | First API call from the connection guide (step 5) |
| `task1_tokens.py` | Task 1 - token counts for English, Hindi, code and a random string |
| `task2_temperature.py` | Task 2 - same prompts 3x at temperature 0 and 1.0 |
| `task3_prompt_refinement.py` | Task 3 - vague vs structured prompt (+ JSON extension) |
| `task4_grounding.py` | Task 4 - Acme policy question without and with context |
| `stream_reply.py` | Optional step 7 - streaming the reply |
| `llm_client.py` | Shared client setup used by the task scripts |

## Run

```bash
ollama pull llama3.2
python -m pip install -r requirements.txt
python hello_llm.py
python task1_tokens.py
```
Each script prints its results to the terminal.

