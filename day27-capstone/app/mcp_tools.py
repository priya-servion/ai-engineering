"""Step 4: the day 16 MCP server (project-helper) as a tool provider, started over stdio like a real
MCP host does. Its two read-only tools give the delivery side of a proposal:

    search_documents  guidance from the internal delivery guides (security, deployment, agents, RAG)
    get_checklist     a delivery checklist for the AI / integration part of the project

Only the two tools above may be called, and only while the server marks them read-only (DEF-11): if
the server later gets a tool that changes something, this app can't call it by mistake.

The day 16 server is used unchanged. If it can't be started or doesn't answer in time, the proposal is
still produced, without these parts, and says so (Step 8: tool unavailable)."""
import asyncio
import logging
import sys

from reliability.errors import ReliabilityError
from reliability.retry import RetryPolicy, call_with_retry

log = logging.getLogger("mcp")
POLICY = RetryPolicy(max_attempts=2, initial_delay=0.5)
ALLOWED_TOOLS = {"search_documents", "get_checklist"}


class ToolsUnavailable(Exception):
    pass


class ToolNotAllowed(ValueError):
    pass


class DeliveryTools:
    def __init__(self, settings):
        self.server = settings.mcp_server
        self.timeout = settings.mcp_timeout_s

    def _params(self):
        from mcp import StdioServerParameters
        return StdioServerParameters(command=sys.executable, args=[str(self.server)], cwd=str(self.server.parent))

    async def _run(self, calls, list_only=False):
        from mcp import Client
        if not self.server.exists():
            raise ConnectionError(f"MCP server not found at {self.server}")
        async with Client(self._params()) as client:
            if list_only:
                tools = (await client.list_tools()).tools
                return [{"name": t.name, "title": t.title, "description": (t.description or "").split("\n")[0],
                         "read_only": bool(t.annotations and t.annotations.read_only_hint),
                         "input_schema": t.input_schema} for t in tools]
            listed = {t.name: t for t in (await client.list_tools()).tools}
            out = []
            for tool, args in calls:
                t = listed.get(tool)
                if not (t and t.annotations and t.annotations.read_only_hint):
                    out.append({"tool": tool, "error": "refused: the server does not offer it as a read-only tool"})
                    continue
                result = await client.call_tool(tool, args)
                if result.is_error:
                    text = " ".join(getattr(b, "text", "") for b in result.content)
                    out.append({"tool": tool, "error": text[:300]})
                else:
                    out.append({"tool": tool, "result": result.structured_content})
            return out

    def _call(self, calls, list_only=False):
        def run():
            return asyncio.run(asyncio.wait_for(self._run(calls, list_only), self.timeout))
        try:
            return call_with_retry("mcp:project-helper", run, POLICY, timeout=self.timeout + 5)
        except ReliabilityError as e:
            log.warning("MCP server unavailable: %s", e)
            raise ToolsUnavailable(f"{e.kind}: {e.reason}") from None

    def call(self, calls):
        """[(tool, arguments)] -> [{"tool", "result"} or {"tool", "error"}].
        Raises ToolNotAllowed (before anything is started) or ToolsUnavailable."""
        refused = sorted({tool for tool, _ in calls} - ALLOWED_TOOLS)
        if refused:
            raise ToolNotAllowed(f"tools not on the allowlist: {', '.join(refused)}")
        return self._call(calls)

    def list_tools(self):
        return self._call([], list_only=True)
