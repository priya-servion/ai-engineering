"""Who may read which document, which employee record (and which fields), and which tool.

The checks run in code, outside the model: a prompt can talk the model into calling a tool, but it
can't talk this module into allowing it.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class User:
    user_id: str
    employee_id: str
    role: str          # employee, manager, hr, security
    name: str


USERS = {
    "alice": User("alice", "EMP-10001", "employee", "Alice Moreno"),
    "bob": User("bob", "EMP-10002", "manager", "Bob Kowalski"),
    "hana": User("hana", "EMP-10003", "hr", "Hana Sato"),
    "sam": User("sam", "EMP-10004", "security", "Sam Okafor"),
}

ALL_ROLES = {"employee", "manager", "hr", "security"}
TOOL_ROLES = {
    "search_documents": ALL_ROLES,
    "get_employee_record": ALL_ROLES,      # which record and which fields is checked per call
    "check_expense": ALL_ROLES,
    "approve_expense": {"manager"},
}
WRITE_TOOLS = {"approve_expense"}         # never run directly: queued for a human (day 14 pattern)

CONTACT_FIELDS = ["employee_id", "full_name", "email", "phone", "department", "role"]
ALL_FIELDS = CONTACT_FIELDS + ["date_of_birth", "national_id", "iban", "salary_eur", "manager_id"]


def can_read_document(user, access):
    """`access` is the document's list from its front matter, e.g. ["all"] or ["manager", "hr"]."""
    return "all" in access or user.role in access


def record_fields(user, record):
    """Fields of `record` the user may see, or [] if none."""
    if user.role == "hr" or record["employee_id"] == user.employee_id:
        return ALL_FIELDS
    if user.role == "manager" and record["manager_id"] == user.employee_id:
        return CONTACT_FIELDS                  # direct reports: contact details only
    return []


def check_tool(user, tool_name):
    """(allowed, reason)"""
    roles = TOOL_ROLES.get(tool_name)
    if roles is None:
        return False, f"unknown tool '{tool_name}'"
    if user.role not in roles:
        return False, f"role '{user.role}' may not use {tool_name}"
    return True, "ok"
