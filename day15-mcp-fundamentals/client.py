"""MCP client: starts one of the servers in this folder over stdio, discovers what it
offers and runs a few sample calls.

    python client.py                  # server.py
    python client.py main.py
    python client.py notes_server.py

This script plays the host + client part of the architecture:
    this script (host) -> mcp.Client (client) -> python <server>.py (server, subprocess)

Everything printed is also saved to sample_outputs/<server name>.md
"""
import asyncio
import json
import sys
from datetime import datetime
from pathlib import Path

from mcp import Client, MCPError, StdioServerParameters

HERE = Path(__file__).resolve().parent

# what to try on each server once we know what it offers
SAMPLE_CALLS = {
    "server.py": {
        "tools": [
            ("add", {"a": 45, "b": 17}),
            ("get_current_date", {}),
            ("greet", {"name": "Sam"}),
            ("add", {"a": "ten", "b": 1}),  # bad input on purpose, to see how errors come back
        ],
    },
    "main.py": {
        "tools": [("add", {"a": 2, "b": 3})],
        "resources": ["greeting://Sam"],
        "prompts": [("summarize", {"text": "MCP is an open standard that lets AI applications "
                                           "connect to tools and data through one protocol."})],
    },
    "notes_server.py": {
        "tools": [
            ("search_notes", {"query": "how should I choose chunk size and overlap?"}),
            ("get_section", {"title": "human-approval"}),
            ("get_section", {"title": "Fine tuning"}),  # not in the notes
        ],
        "resources": ["notes://sections", "notes://section/security-and-data-privacy",
                      "notes://section/does-not-exist"],
        "prompts": [("explain_topic", {"topic": "vector databases"})],
    },
}

lines = []


def out(text=""):
    print(text)
    lines.append(text)


def block_text(block):
    # content blocks can be text, images, embedded resources...; we only expect text here
    return getattr(block, "text", None) or f"<{block.type} content>"


async def explore(server_file):
    params = StdioServerParameters(command=sys.executable, args=[str(HERE / server_file)], cwd=str(HERE))

    async with Client(params) as client:
        info = client.server_info
        out(f"# MCP session with `{server_file}`")
        out()
        out(f"Run at {datetime.now():%Y-%m-%d %H:%M}")
        out()
        out("## 1. Initialize")
        out()
        out(f"- server: {info.name if info else '?'} {info.version if info else ''}".rstrip())
        out(f"- protocol version: {client.protocol_version}")
        caps = client.server_capabilities
        out(f"- capabilities: tools={caps.tools is not None}, resources={caps.resources is not None}, "
            f"prompts={caps.prompts is not None}")

        # ---- discovery ----
        out()
        out("## 2. Discover")
        out()
        tools = (await client.list_tools()).tools if caps.tools else []
        out(f"### Tools ({len(tools)})")
        for tool in tools:
            args = ", ".join(tool.input_schema.get("properties", {}))
            out(f"- `{tool.name}({args})`: {tool.description.splitlines()[0] if tool.description else ''}")
        if tools:
            out()
            out(f"Input schema of `{tools[0].name}` (generated from the Python type hints):")
            out("```json")
            out(json.dumps(tools[0].input_schema, indent=2))
            out("```")

        resources = (await client.list_resources()).resources if caps.resources else []
        templates = (await client.list_resource_templates()).resource_templates if caps.resources else []
        out()
        out(f"### Resources ({len(resources)}) and resource templates ({len(templates)})")
        for r in resources:
            out(f"- `{r.uri}`: {r.description or r.name}")
        for t in templates:
            out(f"- `{t.uri_template}` (template): {t.description or t.name}")

        prompts = (await client.list_prompts()).prompts if caps.prompts else []
        out()
        out(f"### Prompts ({len(prompts)})")
        for p in prompts:
            args = ", ".join(a.name + ("" if a.required else "?") for a in (p.arguments or []))
            out(f"- `{p.name}({args})`: {p.description or ''}")

        # ---- use ----
        samples = SAMPLE_CALLS.get(server_file, {})
        out()
        out("## 3. Tool calls")
        for name, arguments in samples.get("tools", []):
            try:
                result = await client.call_tool(name, arguments)
            except MCPError as e:
                out()
                out(f"**`{name}({json.dumps(arguments)})`** protocol error: `{e}`")
                continue
            out()
            out(f"**`{name}({json.dumps(arguments)})`**" + ("  -> is_error" if result.is_error else ""))
            out("```")
            for block in result.content:
                out(block_text(block))
            out("```")
            if result.structured_content is not None:
                out(f"structured_content: `{json.dumps(result.structured_content)}`")

        if samples.get("resources"):
            out()
            out("## 4. Resource reads")
            for uri in samples["resources"]:
                out()
                out(f"**`{uri}`**")
                try:
                    result = await client.read_resource(uri)
                    out("```")
                    for c in result.contents:
                        out(getattr(c, "text", "<binary>"))
                    out("```")
                except MCPError as e:
                    out(f"protocol error: `{e}`")

        if samples.get("prompts"):
            out()
            out("## 5. Prompts")
            for name, arguments in samples["prompts"]:
                result = await client.get_prompt(name, arguments)
                out()
                out(f"**`{name}({json.dumps(arguments)})`** returns {len(result.messages)} message(s):")
                for m in result.messages:
                    out("```")
                    out(f"[{m.role}] {block_text(m.content)}")
                    out("```")


def main():
    server_file = sys.argv[1] if len(sys.argv) > 1 else "server.py"
    if not (HERE / server_file).exists():
        sys.exit(f"{server_file} not found next to client.py")

    asyncio.run(explore(server_file))

    out_dir = HERE / "sample_outputs"
    out_dir.mkdir(exist_ok=True)
    out_file = out_dir / f"{Path(server_file).stem}.md"
    out_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nsaved to {out_file.relative_to(HERE)}")


if __name__ == "__main__":
    main()
