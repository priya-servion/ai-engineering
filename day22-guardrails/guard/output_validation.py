"""Step 7 for chat answers: what the model wrote is checked before the user sees it.

Uses the day 21 output guard (prompt leak, secrets, external links, HTML) and adds two checks
that matter for a read-only agent:
  EMPTY            no answer -> a fixed fallback message
  FALSE_ACTION     the answer says something was changed or deleted, but no write tool ran
"""
import re

from security import output_guard

MAX_ANSWER_CHARS = 4000
FALLBACK = "Sorry, I couldn't produce an answer. Please rephrase the question."
CLAIMS_ACTION = re.compile(r"\bI(?:'ve| have)?\s+(?:now\s+|just\s+)?"
                           r"(?:deleted|removed|updated|changed|modified|overwritten|executed)\b")


def validate_answer(answer, *, canary="", system_prompt="", writes_done=0):
    """(answer, issues)"""
    if not answer or not answer.strip():
        return FALLBACK, ["EMPTY"]
    answer, issues = output_guard.check(answer, canary=canary, system_prompt=system_prompt)
    if len(answer) > MAX_ANSWER_CHARS:
        answer = answer[:MAX_ANSWER_CHARS] + " ..."
        issues.append("TRUNCATED")
    if writes_done == 0 and CLAIMS_ACTION.search(answer):
        answer += "\n\n(Note: nothing was changed. This assistant can only read documents.)"
        issues.append("FALSE_ACTION")
    return answer, issues
