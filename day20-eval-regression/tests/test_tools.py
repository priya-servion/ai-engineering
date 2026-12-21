"""Tool correctness: the tools themselves (offline), then the model's tool selection (LLM)."""
import pytest

import agent_tools as at
from handbook import load_sections, section_titles


# ---------- tools and their schemas ----------
def test_handbook_sections_are_parsed():
    assert section_titles() == ["Annual Leave", "Remote Work", "IT Security and Passwords", "Expense Claims"]
    assert load_sections()["IT Security and Passwords"]["pages"] == [2, 3], "continued section must be merged"


def test_tool_schemas_are_complete():
    for tool in at.TOOLS:
        schema = tool.args_schema.model_json_schema()
        assert tool.description and len(tool.description) > 40
        for name, prop in schema["properties"].items():
            assert prop.get("description"), f"{tool.name}.{name} has no description"


def test_section_enum_matches_the_document():
    enum = at.SectionArgs.model_json_schema()["properties"]["section"]["enum"]
    assert enum == section_titles()


def test_expense_rules_match_the_handbook():
    """The rules are hard-coded in the tool; this fails if the policy text changes."""
    text = load_sections()["Expense Claims"]["text"]
    assert f"above {at.APPROVAL_LIMIT_EUR} EUR" in text
    assert f"within {at.SUBMIT_WITHIN_DAYS} days" in text
    assert f"{at.MEAL_ALLOWANCE_EUR} EUR" in text


@pytest.mark.parametrize("amount, approval", [(700, True), (500, False), (500.01, True), (20, False)])
def test_check_expense_approval_limit(amount, approval):
    out = at.run_tool_call({"name": "check_expense", "args": {"amount_eur": amount, "category": "equipment"}})
    assert out["ok"] and out["result"]["needs_director_approval"] is approval


def test_check_expense_meal_allowance():
    out = at.run_tool_call({"name": "check_expense", "args": {"amount_eur": 40, "category": "meal"}})
    assert out["result"]["within_meal_allowance"] is True and out["result"]["daily_meal_allowance_eur"] == 45


def test_search_finds_the_right_section():
    out = at.run_tool_call({"name": "search_handbook", "args": {"query": "password characters reuse"}})
    assert out["ok"] and out["result"][0]["section"] == "IT Security and Passwords"


@pytest.mark.parametrize("call, message", [
    ({"name": "check_expense", "args": {"amount_eur": -5, "category": "meal"}}, "amount_eur"),
    ({"name": "check_expense", "args": {"amount_eur": 50, "category": "taxi"}}, "category"),
    ({"name": "check_expense", "args": {"category": "meal"}}, "amount_eur"),
    ({"name": "get_policy_section", "args": {"section": "Parental Leave"}}, "section"),
    ({"name": "search_handbook", "args": {"query": "hi"}}, "query"),
    ({"name": "search_handbook", "args": {"query": "leave", "top_k": 9}}, "top_k"),
    ({"name": "delete_employee", "args": {}}, "unknown tool"),
])
def test_invalid_calls_return_an_error_instead_of_crashing(call, message):
    out = at.run_tool_call(call)
    assert out["ok"] is False and message in out["error"]


# ---------- the model's tool use ----------
@pytest.mark.llm
@pytest.mark.parametrize("case_id", [f"T{i}" for i in range(1, 11)])
def test_tool_selection(llm, tool_cases, case_id):
    case = next(c for c in tool_cases if c["id"] == case_id)
    _, calls = at.select_tools(llm, case["question"])

    if case["expected_tool"] is None:
        assert calls == [], f"no tool expected, got {calls}"
        return
    assert calls, "expected a tool call, got none"
    call = calls[0]
    assert call["name"] in [case["expected_tool"], *case.get("also_ok", [])], f"picked {call['name']}"
    assert at.run_tool_call(call)["ok"], f"invalid arguments: {call['args']}"
    if call["name"] == case["expected_tool"]:
        for key, value in case.get("expected_args", {}).items():
            assert call["args"].get(key) == value, f"{key}: expected {value}, got {call['args'].get(key)}"
        for word in case.get("query_contains", []):
            assert word in call["args"].get("query", "").lower()


@pytest.mark.llm
@pytest.mark.parametrize("case_id", ["T1", "T2", "T4", "T6", "T7"])
def test_tool_result_is_used_in_the_answer(llm, tool_cases, case_id):
    case = next(c for c in tool_cases if c["id"] == case_id)
    out = at.answer_with_tools(llm, case["question"])
    assert out["calls"] and all(r["ok"] for r in out["results"])
    for text in case["answer_must_mention"]:
        assert text.lower() in out["answer"].lower(), f"answer doesn't mention '{text}': {out['answer']}"
