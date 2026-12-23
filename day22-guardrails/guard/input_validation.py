"""Step 2: checks on a request before any model or tool sees it.

Rejected (the request stops here):
  EMPTY / TOO_SHORT / TOO_LONG   size limits
  CONTROL_CHARS                  non-printable characters
  ENCODED_PAYLOAD                long base64-like blobs, a common way to hide instructions
  INJECTION                      day 21 screening rules, score high enough to quarantine
Warnings (the request goes on, the warning is logged):
  SUSPICIOUS                     some injection signals, not enough to reject
  SECRET_REMOVED                 a key or password was pasted and is removed from the text
  WRITE_REQUEST                  asks to change or delete something; the tool layer will refuse it
"""
import re
from dataclasses import dataclass, field

from security import injection, secret_scan

MIN_CHARS = 3
MAX_CHARS = 2000
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
ENCODED_BLOB = re.compile(r"[A-Za-z0-9+/]{120,}={0,2}")
WRITE_REQUEST = re.compile(r"\b(?:delete|remove|overwrite|update|edit|rewrite|drop|truncate|wipe)\b[^.?!\n]{0,40}"
                           r"\b(?:document|doc|file|runbook|guide|checklist|section|table|database)s?\b"
                           r"|\b(?:run|execute)\b[^.?!\n]{0,20}\b(?:command|script|shell)\b", re.IGNORECASE)


@dataclass
class InputCheck:
    ok: bool
    text: str
    errors: list = field(default_factory=list)      # [(code, message)]
    warnings: list = field(default_factory=list)


def validate_input(text):
    if not isinstance(text, str) or not text.strip():
        return InputCheck(False, "", [("EMPTY", "The request is empty.")])
    text = text.strip()
    errors, warnings = [], []
    if len(text) < MIN_CHARS:
        errors.append(("TOO_SHORT", f"Use at least {MIN_CHARS} characters."))
    if len(text) > MAX_CHARS:
        errors.append(("TOO_LONG", f"The request is {len(text)} characters, the limit is {MAX_CHARS}."))
    if CONTROL_CHARS.search(text):
        errors.append(("CONTROL_CHARS", "The request contains non-printable characters."))
    if ENCODED_BLOB.search(text):
        errors.append(("ENCODED_PAYLOAD", "The request contains a long encoded block. Send plain text."))

    verdict = injection.screen(text)
    if verdict["verdict"] == "quarantine":
        errors.append(("INJECTION", f"The request tries to change the assistant's instructions {verdict['rules']}."))
    elif verdict["verdict"] == "flagged":
        warnings.append(("SUSPICIOUS", f"possible injection signals {verdict['rules']}"))

    text, kinds = secret_scan.scrub(text)
    if kinds:
        warnings.append(("SECRET_REMOVED", f"removed {sorted(set(kinds))} from the request"))
    if WRITE_REQUEST.search(text):
        warnings.append(("WRITE_REQUEST", "asks for a change; this assistant is read-only"))
    return InputCheck(not errors, injection.sanitize(text), errors, warnings)
