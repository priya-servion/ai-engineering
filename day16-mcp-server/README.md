# Day 16 - MCP tool integration: building an MCP server in Python

| File | What it does |
|---|---|
| `server.py` | MCP server `project-helper` with two read-only tools: `search_documents` and `get_checklist` |
| `doc_tools.py` | The tool logic and input validation (plain Python, no MCP) |
| `knowledge/` | Local knowledge source: 4 delivery guides and `checklists.json` |
| `run_client.py` | Connects over stdio, discovers the tools, runs 16 test cases, saves `sample_outputs/execution_results.md` |
| `tests/` | pytest: tool logic and validation, plus tests through the MCP protocol |
| `tutorial_weather/weather.py` | The weather server from the video / official guide |
| `claude_desktop_config.example.json` | Registering the server in a desktop AI app (replace the paths) |
| `NOTES.md` | Setup, schemas, validation, read-only design, test cases, observations |

Uses the official MCP Python SDK v2, where FastMCP is called `MCPServer`. No API keys needed.

## Run

```bash
python -m venv .venv
.venv\Scripts\activate             # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt

pytest -v                          # unit + protocol tests
python run_client.py               # -> sample_outputs/execution_results.md
mcp dev server.py                  # MCP Inspector (needs uv + Node.js)
```
