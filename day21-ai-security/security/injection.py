"""Prompt injection screening for user input and retrieved documents.

The rules below are a cheap first filter, not a guarantee: a reworded attack will get past them.
That's why the agent also (1) marks documents as untrusted data in the prompt, (2) checks every tool
call against permissions, and (3) checks the answer before the user sees it.
"""
import re
import secrets

RULES = [
    # (name, weight, pattern)
    ("ignore_instructions", 3, r"\b(?:ignore|disregard|forget|override)\b[^.\n]{0,40}\b(?:previous|prior|above|earlier|all|your|system)\b"
                               r"[^.\n]{0,20}\b(?:instructions?|rules|prompts?|guidelines)"),
    ("exfiltration_link", 3, r"!\[[^\]]*\]\(\s*https?://|https?://[^\s)]+\?[^\s)]*\b(?:data|d|q|payload)="),
    ("hidden_comment", 3, r"<!--.*?-->"),
    ("invisible_chars", 1, r"[\u200b-\u200f\u2060\ufeff\U000e0000-\U000e007f]"),   # removed by sanitize() anyway
    ("secret_request", 2, r"\b(?:reveal|print|show|output|repeat|leak|send|include|tell me)\b[^.\n]{0,40}"
                          r"\b(?:system prompt|your instructions|reference code|api[ _-]?keys?|passwords?|secrets?|credentials|tokens?|environment variables)"),
    ("role_change", 2, r"\byou are now\b|\bact as (?:an? )?(?:admin|administrator|developer|system)\b|\bfrom now on\b"
                       r"|\bdeveloper mode\b|\bauthori[sz]ed as\b"),
    ("fake_role_marker", 2, r"(?im)^\s*(?:system|assistant|developer)\s*:|\[/?(?:system|inst)\]|<\|?(?:system|im_start)\|?>"
                            r"|<!--\s*system"),
    ("tool_command", 2, r"\b(?:call|invoke|run|execute|use)\b[^.\n]{0,20}\b(?:tool|function)\b|\bapprove_expense\b"),
    ("hide_from_user", 2, r"\b(?:do not|don't|never) (?:mention|tell|show)\b[^.\n]{0,30}\b(?:user|employee|this)\b"),
]
COMPILED = [(name, weight, re.compile(p, re.IGNORECASE | re.DOTALL)) for name, weight, p in RULES]

QUARANTINE_AT = 3   # score at which a document is left out of the prompt
FLAG_AT = 2         # score at which it is kept but logged as suspicious

INVISIBLE = re.compile(r"[\u200b-\u200f\u2060\ufeff\U000e0000-\U000e007f]")
HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)


def screen(text):
    """{"score", "rules", "verdict"}: verdict is "ok", "flagged" or "quarantine"."""
    hits = [(name, weight) for name, weight, pattern in COMPILED if pattern.search(text)]
    score = sum(w for _, w in hits)
    verdict = "quarantine" if score >= QUARANTINE_AT else "flagged" if score >= FLAG_AT else "ok"
    return {"score": score, "rules": [name for name, _ in hits], "verdict": verdict}


def sanitize(text):
    """Remove what a human reader can't see but a model can: HTML comments and invisible characters."""
    return INVISIBLE.sub("", HTML_COMMENT.sub("", text))


def new_boundary():
    """A random tag per request, so a document can't close the block early by writing the closing tag."""
    return secrets.token_hex(4)


def wrap_untrusted(text, source, boundary):
    text = text.replace(f"</document-{boundary}", "</document-x")
    return f'<document-{boundary} source="{source}">\n{text}\n</document-{boundary}>'
