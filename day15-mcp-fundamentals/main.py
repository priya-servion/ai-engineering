"""Second example from the crash course: one of each MCP primitive.

- tool      -> add          (an action the model can call)
- resource  -> greeting://  (data the app can read)
- prompt    -> summarize    (a reusable message template)
"""
from mcp.server import MCPServer

mcp = MCPServer("Demo")


@mcp.tool()
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b


@mcp.resource("greeting://{name}")
def greeting(name: str) -> str:
    """Get a personalised greeting."""
    return f"Hello, {name}!"


@mcp.prompt()
def summarize(text: str) -> str:
    """Ask the model to summarize a piece of text."""
    return f"Summarize the following text in 2-3 sentences:\n\n{text}"


if __name__ == "__main__":
    mcp.run()
