"""Project helper MCP server: two read-only tools over a local knowledge source.

    search_documents  - keyword search over knowledge/docs/*.md
    get_checklist     - delivery checklist for a project type, extended from the user's requirements

Run:        python server.py            (stdio, a host starts it as a subprocess)
Inspector:  mcp dev server.py
"""
import logging
import sys
from typing import Annotated, Literal

from pydantic import Field

from mcp.server import MCPServer  # FastMCP in SDK v1, renamed MCPServer in v2
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

import doc_tools

# stdio server: stdout carries the JSON-RPC messages, so all logging goes to stderr
logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("project-helper")

mcp = MCPServer(
    "project-helper",
    instructions=(
        "Read-only access to internal delivery guides. Use search_documents to find guidance "
        "and get_checklist to get a checklist for a new customer project. Nothing can be changed."
    ),
)

# tells the host these tools don't change anything, so it can skip asking for confirmation
READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True,
                            open_world_hint=False)


@mcp.tool(title="Search delivery documents", annotations=READ_ONLY)
def search_documents(
    query: Annotated[str, Field(
        description="What to look for, in plain words. Example: 'how to mask PII before calling the LLM'",
        min_length=doc_tools.MIN_QUERY_CHARS, max_length=doc_tools.MAX_QUERY_CHARS)],
    top_k: Annotated[int, Field(description="How many sections to return (1-10)", ge=1, le=10)] = 3,
    document: Annotated[str, Field(
        description="Optional: only search this document, e.g. 'security_guidelines'. Leave empty to search all.",
        max_length=60)] = "",
) -> doc_tools.SearchResponse:
    """Search the internal delivery guides (RAG, agents, security, deployment) by keywords.

    Returns the best matching sections with the document name, section title, a short
    snippet and a score. Use it when the user asks how something should be done on a
    customer project. Returns an empty result list (not an error) when nothing matches.
    """
    try:
        result = doc_tools.search(query, top_k, document)
    except doc_tools.InvalidInput as e:
        log.warning("search_documents rejected input: %s", e)
        raise ToolError(str(e)) from e
    except OSError as e:
        log.error("search_documents could not read the knowledge source: %s", e)
        raise ToolError("The document store is not available right now. Try again later.") from e
    log.info("search_documents query=%r -> %d results", result.query, len(result.results))
    return result


@mcp.tool(title="Get project checklist", annotations=READ_ONLY)
def get_checklist(
    project_type: Annotated[Literal["rag", "agent", "mcp_server", "api"], Field(
        description="Kind of project: 'rag', 'agent', 'mcp_server' or 'api'")],
    requirements: Annotated[str, Field(
        description="Optional: the customer's requirements in plain text. Keywords like 'PII', 'on-prem', "
                    "'approval' or 'multilingual' add extra items. Example: 'HR bot over 200 PDFs, on-prem, has salaries'",
        max_length=doc_tools.MAX_REQUIREMENTS_CHARS)] = "",
) -> doc_tools.Checklist:
    """Build a delivery checklist for a new customer project.

    Starts from the standard checklist for the project type and adds items for what the
    requirements mention (personal data, on-prem, approvals, languages, latency, cost, rollout).
    Returns the items grouped by category: scope, data, build, security, quality, deploy.
    The stored checklists are never modified.
    """
    try:
        result = doc_tools.build_checklist(project_type, requirements)
    except doc_tools.InvalidInput as e:
        log.warning("get_checklist rejected input: %s", e)
        raise ToolError(str(e)) from e
    except (OSError, ValueError) as e:  # missing or broken checklists.json
        log.error("get_checklist could not load checklists: %s", e)
        raise ToolError("The checklist store is not available right now. Try again later.") from e
    log.info("get_checklist type=%s matched=%s -> %d items", project_type, result.matched_requirements,
             result.item_count)
    return result


if __name__ == "__main__":
    log.info("project-helper starting: %d sections in %s", len(doc_tools.load_sections()),
             ", ".join(doc_tools.document_names()))
    mcp.run()
