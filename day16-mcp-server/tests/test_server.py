"""Tests through the MCP protocol: the client talks to the server in-process,
so this checks discovery, schemas, tool calls and error results the way a host sees them."""
import asyncio

from mcp import Client

from server import mcp


def run(coro):
    return asyncio.run(coro)


async def _list_tools():
    async with Client(mcp) as client:
        return {t.name: t for t in (await client.list_tools()).tools}


async def _call(name, arguments):
    async with Client(mcp) as client:
        return await client.call_tool(name, arguments)


def test_discovery_lists_both_tools():
    tools = run(_list_tools())
    assert set(tools) == {"search_documents", "get_checklist"}


def test_tools_are_marked_read_only():
    for tool in run(_list_tools()).values():
        assert tool.annotations.read_only_hint is True
        assert tool.annotations.destructive_hint is False


def test_search_schema():
    schema = run(_list_tools())["search_documents"].input_schema
    assert schema["required"] == ["query"]
    query = schema["properties"]["query"]
    assert query["type"] == "string"
    assert query["minLength"] == 3 and query["maxLength"] == 200
    assert "Example" in query["description"]
    top_k = schema["properties"]["top_k"]
    assert (top_k["minimum"], top_k["maximum"], top_k["default"]) == (1, 10, 3)


def test_checklist_schema():
    tool = run(_list_tools())["get_checklist"]
    project_type = tool.input_schema["properties"]["project_type"]
    assert set(project_type["enum"]) == {"rag", "agent", "mcp_server", "api"}
    assert tool.output_schema is not None
    assert "items" in tool.output_schema["properties"]


def test_call_search_documents():
    result = run(_call("search_documents", {"query": "rollback plan for production", "top_k": 2}))
    assert not result.is_error
    data = result.structured_content
    assert data["results"][0]["document"] == "deployment_runbook"
    assert len(data["results"]) <= 2


def test_call_get_checklist():
    result = run(_call("get_checklist", {"project_type": "mcp_server", "requirements": "needs approval for writes"}))
    assert not result.is_error
    data = result.structured_content
    assert data["title"] == "MCP server"
    assert "approval" in data["matched_requirements"]


def test_missing_required_argument_is_an_error_result():
    result = run(_call("search_documents", {}))
    assert result.is_error
    assert "query" in result.content[0].text


def test_wrong_type_is_an_error_result():
    result = run(_call("search_documents", {"query": "chunking", "top_k": "lots"}))
    assert result.is_error


def test_invalid_enum_is_an_error_result():
    result = run(_call("get_checklist", {"project_type": "website"}))
    assert result.is_error


def test_server_side_validation_message_reaches_the_client():
    result = run(_call("search_documents", {"query": "how do i do it"}))
    assert result.is_error
    assert "no searchable words" in result.content[0].text
