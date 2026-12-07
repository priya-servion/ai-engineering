# Day 6 - Context engineering for AI agents

A small travel planning agent that retrieves information from a knowledge
base and manages its own context: a scratchpad for preferences, summarised
chat history and token tracking, based on the "Context Engineering for AI
Agents" lesson (AI Agents for Beginners).

The design is in [WORKFLOW.md](WORKFLOW.md).

| File | What it does |
|---|---|
| `knowledge/` | The knowledge source: destination guides and booking policies |
| `retriever.py` | Splits the docs into sections and ranks them with BM25 |
| `scratchpad.py` | Agent scratchpad (preferences + completed tasks), with validation |
| `history.py` | Summarises the chat history after 15 messages, keeps about 6 |
| `agent.py` | Builds the context each turn and runs the tool loop |
| `chat.py` | Chat with the agent in the terminal |
| `run_samples.py` | Runs a sample conversation and saves it to `sample_outputs/` |
| `llm.py` | OpenAI-compatible client (Ollama by default) |

The video uses Semantic Kernel's `ChatHistorySummarizationReducer`; `history.py`
does the same thing in plain Python so every step is visible.

## Run

```bash
ollama pull llama3.2
python -m pip install -r requirements.txt

python -m pytest -v        # no model needed
python run_samples.py      # sample conversation -> sample_outputs/
python chat.py             # try your own questions
```

To use OpenAI instead of Ollama, set `LLM_BASE_URL=https://api.openai.com/v1`,
`LLM_API_KEY` and `LLM_MODEL` (for example `gpt-4o-mini`).
