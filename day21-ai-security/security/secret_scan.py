"""Find and remove secrets (API keys, tokens, passwords) from text: prompts, tool results, logs, answers.

Two ways to find them:
  1. patterns for known key formats and "password = ..." style assignments
  2. the exact values of secret-looking environment variables (GROQ_API_KEY ...), which catches
     a real key even if its format is not in the list
"""
import logging
import os
import re

PATTERNS = [
    ("langfuse_key", re.compile(r"\b(?:sk|pk)-lf-[A-Za-z0-9-]{8,}")),
    ("groq_key", re.compile(r"\bgsk_[A-Za-z0-9]{20,}")),
    ("openai_key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}")),
    ("jwt", re.compile(r"\beyJ[\w-]{5,}\.eyJ[\w-]{5,}\.[\w-]{5,}")),
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("bearer_token", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/-]{16,}=*")),
    ("url_credentials", re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s:/@]+:([^\s@/]+)@")),
    ("assignment", re.compile(r"(?i)\b[\w-]*?(?:password|passwd|pwd|secret|api[_-]?key|token|access[_-]?key)\b"
                              r"\s*[:=]\s*[\"']?(?!\[REDACTED)([^\s\"',;]{6,})")),
]
SECRET_ENV_NAMES = re.compile(r"KEY|SECRET|TOKEN|PASSWORD", re.IGNORECASE)


def env_secrets():
    """Values of environment variables that look like secrets (8+ characters)."""
    return {v for k, v in os.environ.items() if SECRET_ENV_NAMES.search(k) and v and len(v) >= 8}


def find(text, extra_values=None):
    """[{"kind", "start", "end"}] - the value itself is not returned, so it can't end up in a report."""
    found = []
    for kind, pattern in PATTERNS:
        for m in pattern.finditer(text):
            group = 1 if m.lastindex else 0      # for assignments only the value is secret
            start, end = m.start(group), m.end(group)
            if not any(start < f["end"] and f["start"] < end for f in found):
                found.append({"kind": kind, "start": start, "end": end})
    for value in env_secrets() | set(extra_values or ()):
        for m in re.finditer(re.escape(value), text):
            if not any(m.start() < f["end"] and f["start"] < m.end() for f in found):
                found.append({"kind": "env_value", "start": m.start(), "end": m.end()})
    return sorted(found, key=lambda f: f["start"])


def scrub(text, extra_values=None):
    """Text with every secret replaced by [REDACTED:<kind>], and the kinds that were found."""
    findings = find(text, extra_values)
    for f in reversed(findings):
        text = text[:f["start"]] + f"[REDACTED:{f['kind']}]" + text[f["end"]:]
    return text, [f["kind"] for f in findings]


class ScrubFilter(logging.Filter):
    """Logging filter: secrets are removed from every message before any handler writes it."""

    def filter(self, record):
        record.msg, _ = scrub(record.getMessage())
        record.args = None
        return True
