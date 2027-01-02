"""Checks on what goes into the LLM and what comes out of it, using the day 21 code.

Input (requirements, questions):
  - prompt injection rules: a clear attack is rejected, a suspicious one is logged and processed
  - hidden text (HTML comments, invisible characters) removed
  - personal data (names with a title, emails, phone numbers, card numbers ...) masked as <EMAIL_1>,
    so it is not sent to the LLM provider and not stored in the chat history (DEF-01)

Output (chat answers): day 21 output guard - blocks system prompt leaks, removes secrets, personal data,
external links and markup (DEF-04).
"""
import logging

from security import injection, output_guard, pii

log = logging.getLogger("guard")


class InputRejected(ValueError):
    pass


def check_input(text, what):
    """(clean text, notes). Raises InputRejected for a prompt injection attempt."""
    verdict = injection.screen(text)
    if verdict["verdict"] == "quarantine":
        raise InputRejected(f"The {what} looks like a prompt injection attempt ({', '.join(verdict['rules'])}). "
                            "Remove that part and try again.")
    if verdict["verdict"] == "flagged":
        log.warning("suspicious %s accepted (rules: %s)", what, ", ".join(verdict["rules"]))   # DEF-12
    masked, mapping = pii.redact(injection.sanitize(text))
    notes = []
    if mapping:
        kinds = sorted({p.strip("<>").rsplit("_", 1)[0] for p in mapping})
        notes.append(f"personal data in the {what} was masked before processing: {', '.join(kinds)}")
    return masked, notes


def mask_text(text):
    """Personal data replaced by placeholders, nothing else changed (short fields such as titles)."""
    return pii.redact(text)[0] if text else text


def mask_document(text):
    """Personal data in an uploaded document is masked before it is indexed (DEF-07)."""
    masked, mapping = pii.redact(text)
    kinds = sorted({p.strip("<>").rsplit("_", 1)[0] for p in mapping})
    return masked, kinds


def check_answer(answer, system_prompt):
    """(answer to show, issues)."""
    return output_guard.check(answer, system_prompt=system_prompt)
