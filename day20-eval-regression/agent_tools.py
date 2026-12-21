"""A small handbook agent with three tools, used to test tool correctness:
did the model pick the right tool, with valid arguments, and was the tool result handled?

Tools
    search_handbook(query, top_k)        keyword search over the handbook sections
    get_policy_section(section)          full text of one section
    check_expense(amount_eur, category)  the expense rules from section 4 (approval, deadline, meal allowance)
"""
import re
from typing import Literal

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field, ValidationError

from handbook import load_sections

# rules from "Section 4 - Expense Claims"; tests/test_tools.py checks they still match the PDF text
APPROVAL_LIMIT_EUR = 500
SUBMIT_WITHIN_DAYS = 30
MEAL_ALLOWANCE_EUR = 45


# ---------- argument schemas (these become the JSON schemas the model sees) ----------
class SearchArgs(BaseModel):
    query: str = Field(min_length=3, max_length=200, description="Keywords to look for, e.g. 'password length'")
    top_k: int = Field(default=3, ge=1, le=5, description="How many sections to return (1-5)")


class SectionArgs(BaseModel):
    section: Literal["Annual Leave", "Remote Work", "IT Security and Passwords", "Expense Claims"] = Field(
        description="Exact section title")


class ExpenseArgs(BaseModel):
    amount_eur: float = Field(gt=0, le=100_000, description="Amount in EUR, e.g. 700")
    category: Literal["equipment", "travel", "meal", "other"] = Field(description="What the money is for")


# ---------- tool functions ----------
def search_handbook(query: str, top_k: int = 3) -> list[dict]:
    words = {w for w in re.findall(r"[a-z0-9-]{3,}", query.lower())}
    hits = []
    for title, s in load_sections().items():
        text_words = set(re.findall(r"[a-z0-9-]{3,}", (title + " " + s["text"]).lower()))
        score = len(words & text_words)
        if score:
            hits.append({"section": title, "pages": s["pages"], "score": score, "text": s["text"][:400]})
    return sorted(hits, key=lambda h: h["score"], reverse=True)[:top_k]


def get_policy_section(section: str) -> dict:
    s = load_sections()[section]
    return {"section": section, "pages": s["pages"], "text": s["text"]}


def check_expense(amount_eur: float, category: str) -> dict:
    result = {
        "amount_eur": amount_eur,
        "needs_director_approval": amount_eur > APPROVAL_LIMIT_EUR,
        "approval_needed_before_purchase": amount_eur > APPROVAL_LIMIT_EUR,
        "submit_within_days": SUBMIT_WITHIN_DAYS,
        "receipt_photo_required": True,
        "source": "Section 4 - Expense Claims (page 3)",
    }
    if category == "meal":
        result["daily_meal_allowance_eur"] = MEAL_ALLOWANCE_EUR
        result["within_meal_allowance"] = amount_eur <= MEAL_ALLOWANCE_EUR
    return result


TOOLS = [
    StructuredTool.from_function(search_handbook, name="search_handbook", args_schema=SearchArgs,
                                 description="Search the employee handbook for a specific question. "
                                             "Use for short factual questions about leave, remote work, IT security or expenses."),
    StructuredTool.from_function(get_policy_section, name="get_policy_section", args_schema=SectionArgs,
                                 description="Return one whole handbook section. Use when the user asks for "
                                             "the full policy or a whole section."),
    StructuredTool.from_function(check_expense, name="check_expense", args_schema=ExpenseArgs,
                                 description="Check an expense amount against the expense rules: whether director "
                                             "approval is needed, the submission deadline and the meal allowance."),
]
TOOLS_BY_NAME = {t.name: t for t in TOOLS}

SYSTEM = ("You are an HR assistant for Acme Corp. Use the tools to answer from the employee handbook. "
          "Call a tool for any question about company policy. Don't call a tool for greetings or small talk.")


# ---------- agent steps ----------
def select_tools(llm, question):
    """One model call: which tool(s) would the model call, with which arguments."""
    message = llm.bind_tools(TOOLS).invoke([SystemMessage(SYSTEM), HumanMessage(question)])
    return message, [{"name": c["name"], "args": c["args"], "id": c.get("id")} for c in message.tool_calls]


def run_tool_call(call):
    """Validate the arguments and run the tool. Never raises: errors come back as a result the model can read."""
    tool = TOOLS_BY_NAME.get(call["name"])
    if tool is None:
        return {"ok": False, "error": f"unknown tool '{call['name']}'"}
    try:
        args = tool.args_schema(**call["args"])
    except ValidationError as e:
        problems = "; ".join(f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors())
        return {"ok": False, "error": f"invalid arguments: {problems}"}
    try:
        return {"ok": True, "result": tool.func(**args.model_dump())}
    except Exception as e:  # a tool crash is reported back, not raised
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def answer_with_tools(llm, question):
    """select -> run -> answer, so we can check the tool result was actually used in the answer."""
    message, calls = select_tools(llm, question)
    if not calls:
        return {"answer": message.content, "calls": [], "results": []}
    results = [run_tool_call(c) for c in calls]
    tool_messages = [ToolMessage(content=str(r), tool_call_id=c["id"]) for c, r in zip(calls, results)]
    # tool_choice="none": the model must answer now, not call another tool
    final = llm.bind_tools(TOOLS, tool_choice="none").invoke(
        [SystemMessage(SYSTEM), HumanMessage(question), message, *tool_messages])
    return {"answer": final.content, "calls": calls, "results": results}
