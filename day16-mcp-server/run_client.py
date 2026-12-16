"""Connect to server.py over stdio (like a real host does), discover the tools and run the test cases.

    python run_client.py

Writes sample_outputs/execution_results.md with the discovered schemas, every call and
its result, a pass/fail table and the read-only check.
"""
import asyncio
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

from mcp import Client, MCPError, StdioServerParameters

HERE = Path(__file__).resolve().parent
KNOWLEDGE = HERE / "knowledge"

# (id, description, tool, arguments, expect_error)
CASES = [
    ("S1", "normal search", "search_documents", {"query": "how should I choose chunk size"}, False),
    ("S2", "search with top_k and document filter", "search_documents",
     {"query": "rollback pilot production", "top_k": 2, "document": "deployment_runbook"}, False),
    ("S3", "search with no matches (empty result, not an error)", "search_documents",
     {"query": "kubernetes helm chart"}, False),
    ("S4", "missing query", "search_documents", {}, True),
    ("S5", "whitespace-only query", "search_documents", {"query": "     "}, True),
    ("S6", "query with only stopwords", "search_documents", {"query": "how do i do it"}, True),
    ("S7", "top_k out of range", "search_documents", {"query": "chunking", "top_k": 50}, True),
    ("S8", "wrong type for top_k", "search_documents", {"query": "chunking", "top_k": "five"}, True),
    ("S9", "unknown document / path traversal attempt", "search_documents",
     {"query": "passwords", "document": "../../secrets"}, True),
    ("S10", "query over 200 characters", "search_documents", {"query": "chunk " * 50}, True),
    ("C1", "checklist with base items only", "get_checklist", {"project_type": "mcp_server"}, False),
    ("C2", "checklist extended from requirements", "get_checklist",
     {"project_type": "rag", "requirements": "HR assistant over 200 PDFs, on-prem only, documents contain salaries, "
                                             "pilot in 6 weeks"}, False),
    ("C3", "missing project_type", "get_checklist", {"requirements": "on-prem"}, True),
    ("C4", "project_type not in the allowed list", "get_checklist", {"project_type": "website"}, True),
    ("C5", "requirements over 1000 characters", "get_checklist", {"project_type": "agent", "requirements": "x" * 1001},
     True),
    ("X1", "tool that does not exist", "delete_document", {"name": "security_guidelines"}, True),
]

lines = []


def out(text=""):
    print(text)
    lines.append(text)


def fingerprint():
    return {str(p.relative_to(HERE)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(KNOWLEDGE.rglob("*")) if p.is_file()}


def short(text, limit=600):
    return text if len(text) <= limit else text[:limit] + " ..."


async def main():
    params = StdioServerParameters(command=sys.executable, args=[str(HERE / "server.py")], cwd=str(HERE))
    before = fingerprint()
    rows = []

    async with Client(params) as client:
        out("# Day 16 - MCP server execution results")
        out()
        out(f"Run at {datetime.now():%Y-%m-%d %H:%M}, server started over stdio by `run_client.py`.")
        out(f"Server: {client.server_info.name if client.server_info else '?'}, "
            f"protocol {client.protocol_version}")
        out()
        out("## Discovered tools")
        for tool in (await client.list_tools()).tools:
            ann = tool.annotations
            out()
            out(f"### `{tool.name}`: {tool.title or ''}")
            out()
            out(f"read_only_hint={ann.read_only_hint if ann else None}, "
                f"destructive_hint={ann.destructive_hint if ann else None}")
            out()
            out(tool.description or "")
            out()
            out("Input schema:")
            out("```json")
            out(json.dumps(tool.input_schema, indent=2))
            out("```")

        out()
        out("## Calls")
        for case_id, desc, tool, args, expect_error in CASES:
            try:
                result = await client.call_tool(tool, args)
                got_error = result.is_error
                if result.structured_content is not None and not got_error:
                    body = json.dumps(result.structured_content, indent=2)
                else:
                    body = "\n".join(getattr(b, "text", f"<{b.type}>") for b in result.content)
            except MCPError as e:  # protocol-level error, e.g. unknown tool
                got_error, body = True, f"protocol error: {e}"
            passed = got_error == expect_error
            rows.append((case_id, desc, "error" if expect_error else "result", "error" if got_error else "result",
                         "PASS" if passed else "FAIL"))
            out()
            out(f"### {case_id}: {desc}")
            out(f"`{tool}({json.dumps(args)[:120]})` -> {'is_error' if got_error else 'ok'}")
            out("```")
            out(short(body))
            out("```")

    after = fingerprint()

    out()
    out("## Summary")
    out()
    out("| Case | What | Expected | Got | |")
    out("|---|---|---|---|---|")
    for row in rows:
        out("| " + " | ".join(row) + " |")
    passed = sum(r[-1] == "PASS" for r in rows)
    out()
    out(f"{passed}/{len(rows)} cases behaved as expected.")
    out()
    out("## Read-only check")
    out()
    out(f"SHA-256 of {len(before)} files under knowledge/ before and after all calls: "
        f"{'unchanged' if before == after else 'CHANGED'}")

    out_dir = HERE / "sample_outputs"
    out_dir.mkdir(exist_ok=True)
    (out_dir / "execution_results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\nsaved to sample_outputs/execution_results.md")


if __name__ == "__main__":
    asyncio.run(main())
