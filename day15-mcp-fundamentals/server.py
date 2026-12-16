"""Simple demo MCP server from the crash course: three tools, nothing else.

Run it:          python server.py          (waits on stdin/stdout, that is the stdio transport)
Inspect it:      uv run mcp dev server.py  (opens the MCP Inspector in the browser)
"""
from datetime import datetime

from mcp.server import MCPServer  # v2 of the SDK. In v1 this was: from mcp.server.fastmcp import FastMCP

mcp = MCPServer("Simple Demo Server")


@mcp.tool()
def add(a: int, b: int) -> int:
    """Add two numbers together and return the sum."""
    return a + b


@mcp.tool()
def get_current_date() -> str:
    """Get the current date and time on the server machine."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@mcp.tool()
def greet(name: str) -> str:
    """Greet a person by name."""
    return f"Hello {name}, welcome to MCP!"


if __name__ == "__main__":
    mcp.run()  # stdio by default
