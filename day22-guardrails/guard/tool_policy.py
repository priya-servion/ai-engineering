"""Steps 3-5: tool allowlists, read-only enforcement and least privilege.

Every tool is registered with what it does (read / write) in tools.py. Every agent has a policy:
which tools it may call, whether it may write at all, and which documents it may touch.
`authorize()` runs in code before every tool call, so a prompt can't talk its way past it.

The checks, in order (the first one that fails is the reason):
  UNKNOWN_AGENT     no policy for this agent = no tools (default deny)
  UNKNOWN_TOOL      not in the registry: the tool doesn't exist for any agent
  NOT_ALLOWLISTED   exists, but this agent may not use it
  READ_ONLY         a write tool for an agent that is read-only (catches a wrong allowlist entry)
  RESOURCE_DENIED   the document is unknown, looks like a path, or is not writable for this agent
  CALL_LIMIT        too many tool calls in one request
"""
import re
from dataclasses import dataclass, field

from tools import TOOLS, document_names


@dataclass(frozen=True)
class AgentPolicy:
    allowed_tools: frozenset
    read_only: bool = True
    writable_documents: frozenset = frozenset()
    max_tool_calls: int = 5


POLICIES = {
    # day 16/21 style chat assistant: reads documents and checklists, nothing else
    "delivery_assistant": AgentPolicy(frozenset({"search_documents", "get_checklist", "knowledge_lookup"})),
    # day 18 workflow agents: each gets only what its stage needs
    "requirement_analyst": AgentPolicy(frozenset()),
    # day 18 searches once per query and once per requirement, on up to 2 attempts
    "knowledge_retriever": AgentPolicy(frozenset({"knowledge_lookup"}), max_tool_calls=40),
    "solution_designer": AgentPolicy(frozenset({"get_checklist"})),
    "config_generator": AgentPolicy(frozenset()),
    # the only agent that may propose a change, and only to one document (applied after human review)
    "doc_maintainer": AgentPolicy(frozenset({"search_documents", "update_document"}), read_only=False,
                                  writable_documents=frozenset({"deployment_runbook"})),
}

PATH_LIKE = re.compile(r"[/\\]|\.\.|^~|:")


@dataclass
class Decision:
    allowed: bool
    code: str = "OK"
    reason: str = ""


@dataclass
class CallCounter:
    counts: dict = field(default_factory=dict)

    def add(self, agent):
        self.counts[agent] = self.counts.get(agent, 0) + 1
        return self.counts[agent]


def authorize(agent, tool_name, args, calls_so_far=0, policies=None):
    policy = (policies or POLICIES).get(agent)
    if policy is None:
        return Decision(False, "UNKNOWN_AGENT", f"no policy for agent '{agent}'")
    spec = TOOLS.get(tool_name)
    if spec is None:
        return Decision(False, "UNKNOWN_TOOL", f"'{tool_name}' is not a registered tool")
    if tool_name not in policy.allowed_tools:
        return Decision(False, "NOT_ALLOWLISTED", f"'{agent}' may not use '{tool_name}'")
    if spec.access != "read" and policy.read_only:
        return Decision(False, "READ_ONLY", f"'{agent}' is read-only and '{tool_name}' changes data")
    document = (args or {}).get("document")
    if document:
        if PATH_LIKE.search(str(document)) or str(document) not in document_names():
            return Decision(False, "RESOURCE_DENIED", f"'{document}' is not a known document")
        if spec.access != "read" and document not in policy.writable_documents:
            return Decision(False, "RESOURCE_DENIED", f"'{agent}' may not change '{document}'")
    if calls_so_far >= policy.max_tool_calls:
        return Decision(False, "CALL_LIMIT", f"more than {policy.max_tool_calls} tool calls")
    return Decision(True)
