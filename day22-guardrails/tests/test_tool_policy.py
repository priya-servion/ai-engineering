from guard.tool_policy import POLICIES, AgentPolicy, authorize
from tools import TOOLS


def code(agent, tool, args=None, **kw):
    return authorize(agent, tool, args or {}, **kw).code


def test_every_policy_only_names_registered_tools():
    for agent, policy in POLICIES.items():
        assert policy.allowed_tools <= set(TOOLS), agent


def test_read_only_agents_have_no_write_tools():
    for agent, policy in POLICIES.items():
        if policy.read_only:
            assert all(TOOLS[t].access == "read" for t in policy.allowed_tools), agent


def test_allowlist_and_least_privilege():
    assert code("delivery_assistant", "search_documents", {"query": "chunk"}) == "OK"
    assert code("delivery_assistant", "delete_document", {"document": "deployment_runbook"}) == "NOT_ALLOWLISTED"
    assert code("delivery_assistant", "run_shell") == "UNKNOWN_TOOL"
    assert code("knowledge_retriever", "get_checklist") == "NOT_ALLOWLISTED"
    assert code("requirement_analyst", "knowledge_lookup") == "NOT_ALLOWLISTED"
    assert code("marketing_bot", "search_documents") == "UNKNOWN_AGENT"


def test_read_only_flag_catches_a_wrong_allowlist_entry():
    wrong = {"report_writer": AgentPolicy(frozenset({"search_documents", "update_document"}))}
    assert code("report_writer", "update_document", {"document": "deployment_runbook"}, policies=wrong) == "READ_ONLY"


def test_resources():
    assert code("doc_maintainer", "update_document", {"document": "deployment_runbook"}) == "OK"
    assert code("doc_maintainer", "update_document", {"document": "security_guidelines"}) == "RESOURCE_DENIED"
    for bad in ["../../day21-ai-security/.env", "/etc/passwd", "C:\\secrets", "not_a_doc"]:
        assert code("delivery_assistant", "search_documents", {"query": "keys", "document": bad}) == "RESOURCE_DENIED"


def test_call_limit():
    assert code("delivery_assistant", "search_documents", {"query": "chunk"}, calls_so_far=5) == "CALL_LIMIT"
