# Day 5 - LLM Connector (structured outputs)

A small wrapper that asks an LLM for JSON, validates it with Pydantic and
retries when the output is wrong. The app code never talks to a specific
vendor, so the provider can be swapped with a flag or an env var.

## How it works

```
prompt + Pydantic schema
        |
  LLMConnector.generate()
        |  system prompt includes the JSON schema
        v
  LLMProvider.chat()  ->  Ollama / OpenAI / Groq / OpenRouter
        |
  extract JSON  ->  schema.model_validate()
        |                 |
     valid            invalid -> send the error back to the model, retry (max 3)
        v
  typed Pydantic object
```

| Concept | Where |
|---|---|
| Model abstraction | `llm_connector/providers.py` - `LLMProvider` base class, `get_provider()` |
| Prompt | `SYSTEM_PROMPT` in `llm_connector/connector.py` |
| Structured output | `schemas.py` - `TicketAnalysis`, `MeetingNotes` |
| Validation | Pydantic `model_validate` + a custom `summary` length check |
| Retries | `LLMConnector.generate()` - re-prompts with the validation error, backs off on provider errors |

## Video examples (Instructor - Structured LLM Outputs)

| File | What it shows |
|---|---|
| `video_examples/inst.py` | Extract `name` and `age` from "John Doe is 30 years old." |
| `video_examples/inst1.py` | "Create a user" with no data - returns our own `User` class |
| `video_examples/inst2.py` | `Iterable[User]` - 2 users with Mexican names, ages 30-50 |
| `instructor_demo.py` | The ticket schema from this project, done with instructor + `max_retries` |

## Run

```bash
python -m pip install -r requirements.txt
export OPENAI_API_KEY="your-key"      # PowerShell: $env:OPENAI_API_KEY="your-key"

python video_examples/inst.py
python video_examples/inst1.py
python video_examples/inst2.py
python instructor_demo.py
python run_examples.py                # my connector, writes sample_outputs/*.json
python -m pytest -v                   # uses a fake provider, no key needed
```

The video uses `gpt-3.5-turbo`. If your account uses another model, set
`LLM_MODEL` (e.g. `export LLM_MODEL=gpt-4o-mini`). Other providers:
`python run_examples.py --provider groq` with `GROQ_API_KEY` set.
Never commit `.env` or a real key.
