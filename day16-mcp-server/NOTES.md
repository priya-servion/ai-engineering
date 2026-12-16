# Day 16 - Building an MCP server in Python: setup and testing notes

## What I built

`server.py` is a local MCP server called **project-helper** with two read-only tools over a
local knowledge source (`knowledge/`):

| Tool | Input | Output |
|---|---|---|
| `search_documents` | `query` (required), `top_k` 1-10, `document` (optional filter) | best matching sections: document, section, snippet, score |
| `get_checklist` | `project_type` (`rag` / `agent` / `mcp_server` / `api`), `requirements` (optional text) | checklist items grouped by category, plus which requirement keywords added extra items |

Knowledge source:
- `knowledge/docs/*.md`: 4 short delivery guides (RAG, agents, security, deployment), written from my notes of days 7-15
- `knowledge/checklists.json`: a base checklist per project type and keyword rules that add items
  (PII -> masking and audit log, on-prem -> local model, approval -> human approval step, ...)

`tutorial_weather/weather.py` is the weather server from the video / official guide, kept as the reference.

## Steps from the video, and where they are here

| Video step | Here |
|---|---|
| 1. Set up the project (`uv init`, `uv add "mcp[cli]" httpx`, empty file) | `requirements.txt`, or the uv commands below |
| 2. Create the server in one line with FastMCP | `mcp = MCPServer("project-helper")` (FastMCP was renamed `MCPServer` in SDK v2) |
| 3. `@mcp.tool()` on plain functions, schema from type hints + docstring | both tools, with `Annotated[..., Field(...)]` for descriptions and limits |
| 4. `mcp.run()` over stdio | bottom of `server.py` |
| Advertise -> discover -> call | `run_client.py` does exactly this over stdio |
| Test with the MCP Inspector first | `mcp dev server.py` |
| Register with a host (JSON config, absolute path) | `claude_desktop_config.example.json` |
| Never print to stdout, log to stderr | `logging.basicConfig(stream=sys.stderr, ...)` |

## Setup

```bash
cd day16-mcp-server
python -m venv .venv
.venv\Scripts\activate             # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt

# or with uv, like the video
uv init && uv add "mcp[cli]" httpx pytest
```

Run / inspect:

```bash
python server.py                                       # waits on stdin; Ctrl+C to stop
mcp dev server.py                                      # Inspector (needs uv + Node.js)
npx @modelcontextprotocol/inspector python server.py   # Inspector without uv (needs Node.js)
```

In the Inspector: Connect -> Tools -> List Tools, pick a tool, fill the form, Run Tool.

## Tool schemas

Nothing is written as JSON by hand. The SDK builds the schema from the function signature:

```python
def search_documents(
    query: Annotated[str, Field(description="What to look for ... Example: '...'", min_length=3, max_length=200)],
    top_k: Annotated[int, Field(description="How many sections to return (1-10)", ge=1, le=10)] = 3,
    document: Annotated[str, Field(description="Optional: only search this document ...", max_length=60)] = "",
) -> doc_tools.SearchResponse:
```

- type hints -> `"type": "string"` / `"integer"`
- `Field(min_length, max_length, ge, le)` -> `minLength`, `maxLength`, `minimum`, `maximum`
- `Literal["rag", "agent", "mcp_server", "api"]` -> `"enum"`, so the model sees the allowed values
- parameters without a default -> `"required"`
- the docstring -> the tool description, the `Field` description -> the parameter description
- the Pydantic return type -> an **output schema**, and the result comes back as `structured_content`

The video's point: the docstring is the interface. Both docstrings say what the tool does, when to
use it and what comes back, and every parameter has an example value.

## Input validation: two layers

| Layer | Catches | How the client sees it |
|---|---|---|
| Schema (Pydantic, before my code runs) | missing required args, wrong types, numbers out of range, too long, value not in the enum | `is_error: true` + "Error executing tool ...: 1 validation error ..." |
| My code (`doc_tools.validate_*`) | whitespace-only text, control characters, only stopwords ("how do i do it"), unknown document name (blocks `../../` style input), project type spelled differently ("MCP server" -> `mcp_server`) | `is_error: true` + a message that says what a valid input looks like |

The second layer is still needed because the schema can't express "at least one real word"
and because `doc_tools` can be called without MCP (tests, other code).

Errors I raise are `ToolError`, so the SDK passes my message to the client. Any other exception
is treated as a crash: the client only gets "Error executing tool X" and the details stay in the
server log, so no stack traces or file paths leak out.

A search with no matches is **not** an error: it returns an empty list and a note, so the model
can try other words.

## Read-only

- The tools only read files (`read_text`, `open(..., encoding=...)` in read mode). There is no
  write, delete, network or shell call anywhere in `server.py` / `doc_tools.py`.
- Loaded data is cached, and the checklist data is deep-copied before use, so changing a returned
  result can't change the stored checklists (test: `test_changing_a_result_does_not_change_the_source`).
- `document` is matched against the list of known documents, never used to build a path.
- Both tools carry `ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True,
  open_world_hint=False)`, so a host can see they are safe to call without confirmation.
- `run_client.py` and `tests/test_doc_tools.py` hash every file under `knowledge/` before and after
  the calls and check nothing changed.

## Test cases

`tests/` (run with `pytest -v`):

- `test_doc_tools.py`: search ranking, `top_k`, document filter, empty result, input cleaning,
  every invalid query / `top_k` / document case, checklist base items, requirement keywords,
  no duplicates, category order, project type normalisation, invalid checklist inputs, read-only checks
- `test_server.py`: through the MCP protocol (in-process client): both tools discovered, read-only
  annotations, generated schemas (`required`, `minLength`, `enum`, output schema), successful calls
  return `structured_content`, missing / wrong-type / invalid-enum arguments come back as `is_error`,
  and my own validation message reaches the client

`run_client.py`: the same idea end to end over stdio, with these cases:

| Case | Input | Expected |
|---|---|---|
| S1 | normal query | results |
| S2 | `top_k=2`, `document="deployment_runbook"` | at most 2 results, only from that document |
| S3 | no matching words | empty results + note, not an error |
| S4 | no `query` | error: required |
| S5 | `"     "` | error: empty |
| S6 | `"how do i do it"` | error: no searchable words |
| S7 | `top_k=50` | error: max 10 |
| S8 | `top_k="five"` | error: not an integer |
| S9 | `document="../../secrets"` | error: unknown document |
| S10 | 300-character query | error: max 200 |
| C1 | `mcp_server`, no requirements | base checklist |
| C2 | `rag` + "200 PDFs, on-prem, salaries, pilot" | base + PII, audit, on-prem, rollout, PDF items |
| C3 | no `project_type` | error: required |
| C4 | `project_type="website"` | error: not in enum |
| C5 | 1001-character requirements | error: max 1000 |
| X1 | tool `delete_document` | error: tool does not exist |

Results: `sample_outputs/execution_results.md` (written by `python run_client.py`) and the
`pytest -v` output.

## Observations

- FastMCP / MCPServer really is one line plus decorators. Most of my time went into the
  descriptions and the validation, not the protocol.
- Constraints in `Field(...)` show up in the schema, so the model is told the limits before it
  calls the tool, and bad calls are still rejected if it ignores them.
- Splitting the logic (`doc_tools.py`) from the MCP layer (`server.py`) made testing easy: most
  tests don't need MCP at all.
- Returning Pydantic models gives both readable JSON text and `structured_content` that matches
  an output schema, which a client can validate.
- Read-only is something you have to design for, not just a hint: the annotation tells the host,
  but the code is what actually guarantees it.
