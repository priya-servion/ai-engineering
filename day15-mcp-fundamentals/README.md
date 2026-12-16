# Day 15 - MCP fundamentals (Model Context Protocol)

| File | What it does |
|---|---|
| `server.py` | Demo server from the crash course: tools `add`, `get_current_date`, `greet` |
| `main.py` | Second demo: one tool (`add`), one resource (`greeting://{name}`), one prompt (`summarize`) |
| `notes_server.py` | My own read-only server over my notes (`knowledge/playbook.md`): 2 tools, 2 resources, 1 prompt |
| `client.py` | MCP client: starts a server over stdio, lists tools / resources / prompts, runs sample calls, saves `sample_outputs/<server>.md` |
| `claude_desktop_config.example.json` | How to register the servers in a desktop AI app (replace the paths) |
| `MCP_NOTES.md` | Architecture note, host/client/server diagram, setup, observations |

Uses the official MCP Python SDK v2 (`from mcp.server import MCPServer`). No API keys needed.

## Run

```bash
python -m venv .venv
.venv\Scripts\activate             # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt

python client.py server.py         # -> sample_outputs/server.md
python client.py main.py           # -> sample_outputs/main.md
python client.py notes_server.py   # -> sample_outputs/notes_server.md

mcp dev server.py                  # MCP Inspector in the browser (needs Node.js / npx)
```
