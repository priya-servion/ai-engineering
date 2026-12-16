# Day 15 - MCP fundamentals

## 1. What MCP is

MCP (Model Context Protocol) is an open standard for connecting AI applications to
external tools and data. The crash course compares it to USB-C: before it, every
device had its own port; now one port fits everything. Before MCP, every AI app
needed its own integration for GitHub, a database, a file system and so on. With
MCP someone writes a **server** for a system once, and any MCP-compatible app can
use it.

In my day 12 and 13 agents, the tools (`parse_requirements`, `search_documents`)
were Python functions wired straight into one agent. With MCP the same tools
would live in a server, and the agent, the Inspector or a desktop assistant could
all use them without changing anything.

## 2. Architecture: host, client, server

| Part | What it is | In this folder |
|---|---|---|
| **Host** | The AI application the user works in. It owns the LLM, decides which servers to connect to and what the model is allowed to do | `client.py` (or the MCP Inspector, or a desktop AI app) |
| **Client** | A connector inside the host. One client per server, it keeps that one connection and speaks the protocol | `mcp.Client(...)` inside `client.py` |
| **Server** | A program that exposes tools, resources and prompts for one system | `server.py`, `main.py`, `notes_server.py` |

The three things a server can offer:

| Primitive | Who decides to use it | Example here |
|---|---|---|
| **Tool** | the model (it is an action, like an API call or a DB write) | `add`, `greet`, `search_notes` |
| **Resource** | the application (it is data to read, addressed by a URI) | `greeting://{name}`, `notes://sections` |
| **Prompt** | the user (a ready-made message template) | `summarize`, `explain_topic` |

Under the hood the messages are JSON-RPC 2.0. The transport is either **stdio**
(the host starts the server as a subprocess and talks over stdin/stdout, used
for local servers) or **Streamable HTTP** (for remote servers).

### Diagram

```mermaid
flowchart LR
    U([User]) --> H
    subgraph H[MCP Host - AI application]
        LLM[LLM]
        C1[MCP Client 1]
        C2[MCP Client 2]
        C3[MCP Client 3]
        LLM <--> C1
        LLM <--> C2
        LLM <--> C3
    end
    C1 <-->|stdio, JSON-RPC| S1[server.py<br/>tools: add, get_current_date, greet]
    C2 <-->|stdio, JSON-RPC| S2[notes_server.py<br/>tools + resources + prompt]
    C3 <-->|Streamable HTTP| S3[Remote server<br/>e.g. GitHub, Drive]
    S2 --> F[(knowledge/playbook.md)]
    S3 --> API[(External API)]
```

What happens in one session (this is what `client.py` does step by step):

```mermaid
sequenceDiagram
    participant Host as Host (client.py)
    participant Client as MCP Client
    participant Server as MCP Server (subprocess)
    Host->>Client: connect(server params)
    Client->>Server: start process, initialize (protocol version, capabilities)
    Server-->>Client: server info + capabilities (tools / resources / prompts)
    Client->>Server: tools/list, resources/list, resources/templates/list, prompts/list
    Server-->>Client: names, descriptions, JSON schemas
    Note over Host: in a real host the LLM now sees the tool list<br/>and picks a tool based on its description
    Client->>Server: tools/call {name: "add", arguments: {a: 45, b: 17}}
    Server-->>Client: result content (+ structured_content, is_error)
    Client->>Server: resources/read {uri: "greeting://Sam"}
    Server-->>Client: resource contents
    Client->>Server: prompts/get {name: "summarize", arguments: {...}}
    Server-->>Client: prompt messages
    Host->>Client: close
    Client->>Server: end process
```

## 3. Local setup

SDK: official MCP Python SDK, **v2** (`mcp[cli]`, 2.3.0 when I set this up). The video
also uses v2. The main change from v1 is the import:

```python
# v1
from mcp.server.fastmcp import FastMCP
mcp = FastMCP("Demo")

# v2 (what this folder uses)
from mcp.server import MCPServer
mcp = MCPServer("Demo")
```

Steps:

```bash
# with uv (what the video uses)
uv init && uv add "mcp[cli]"
# or with pip
python -m venv .venv
.venv\Scripts\activate            # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
```

1. **Run a server on its own**: `python server.py`. It prints nothing and waits,
   because a stdio server just listens on stdin. Ctrl+C to stop.
2. **MCP Inspector** (needs Node.js, it runs through `npx`):
   `uv run mcp dev server.py` (or `mcp dev server.py` inside the venv). It opens a web
   page where you can connect, list tools / resources / prompts and call them by hand.
   As in the video, stop any copy of the server you already started first.
3. **Python client**: `python client.py server.py`, `python client.py main.py`,
   `python client.py notes_server.py`. Each one starts the server as a subprocess,
   lists everything and runs the sample calls. Output goes to `sample_outputs/`.
4. **Desktop AI app (optional)**: the video uses a desktop AI assistant: Settings ->
   Developer -> Edit Config, then add the server to the `mcpServers` section. See
   `claude_desktop_config.example.json` (use full paths), then restart the app.

### Why these servers count as "trusted"

- I wrote all three myself and the code is a few dozen lines that can be read in full.
- They only use the Python standard library and the official SDK.
- `notes_server.py` reads one local markdown file. No network, no writes, no shell
  commands, no secrets.
- They run over stdio, so nothing listens on a network port.

For third-party servers the video's advice applies: only install servers from
sources you trust, and check what tools they expose before connecting them.

## 4. Sample tool execution results

`client.py` writes the full session for each server into `sample_outputs/`:

- `sample_outputs/server.md`: `add(45, 17)`, `get_current_date()`, `greet("Sam")`
  and a call with bad input (`a="ten"`)
- `sample_outputs/main.md`: the tool, the `greeting://Sam` resource and the `summarize` prompt
- `sample_outputs/notes_server.md`: search, get a section, a missing section, resource reads, the prompt

Screenshots from the Inspector (tools list and a tool call) go in `screenshots/`.

## 5. Key observations and learnings

- **No schema writing.** The JSON schema the client sees comes from the Python
  type hints (`a: int, b: int`), and the docstring becomes the tool description.
  That description is what the model uses to decide when to call the tool, so it
  needs to be clear and specific (best practice 1 in the video).
- **Discovery is part of the protocol.** The client does not need to know the
  server's tools in advance. It asks (`tools/list`) after `initialize`. That is
  what makes servers reusable across hosts.
- **Resources with a parameter are templates.** `greeting://{name}` does not show
  up in `resources/list`. It shows up in `resources/templates/list`, and you read
  it with a concrete URI like `greeting://Sam`. Fixed URIs like `notes://sections`
  show up in `resources/list`.
- **Two kinds of errors.** A tool that fails (bad argument type, section not found)
  still returns a normal result with `is_error` set, so the model can read the
  message and try again. Asking for a resource that does not exist is a
  protocol-level error instead.
- **stdout belongs to the protocol** for stdio servers. A stray `print()` in the
  server would break the JSON-RPC stream, so `notes_server.py` logs to stderr.
- **One client per server.** A host that uses three servers holds three client
  connections. Each server only sees its own client, so it cannot see the other
  servers' data.
- **Keep tools focused** (one tool, one job) and **give only the permissions
  needed**. `notes_server.py` is read-only on purpose.
- **Test with the Inspector first**, then connect to a real AI app.

## 6. How this connects to the earlier days

| Before (days 12-14) | With MCP |
|---|---|
| Tools are Python functions imported into one agent | Tools live in a server, any host can use them |
| Tool schema written by hand (day 12 from scratch) or by `@tool` | Schema comes from type hints, sent over `tools/list` |
| Each new app = new integration code | Each new app = add the server to its config |
