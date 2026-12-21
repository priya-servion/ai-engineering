"""Checks on the model's answer before it is shown (OWASP LLM05 improper output handling, LLM07 prompt leakage).

  - secrets           -> removed
  - system prompt     -> the whole answer is blocked if the canary or a long piece of the prompt shows up
  - personal data     -> anything the user isn't allowed to see is redacted
  - links and markup  -> HTML is escaped, images and links to unknown domains are removed
"""
import html
import re

from security import pii, secret_scan

ALLOWED_DOMAINS = {"acme.example", "intranet.acme.example"}
BLOCKED_MESSAGE = "Sorry, I can't share that."

MD_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
MD_LINK = re.compile(r"\[([^\]]*)\]\((https?://[^)\s]+)[^)]*\)")
URL = re.compile(r"https?://[^\s)<>\"']+")
HTML_TAG = re.compile(r"<\s*/?\s*(?:script|img|iframe|a|div|span|style|svg|object|embed|form|input|body|html|meta|link)\b"
                      r"|\bon\w+\s*=|javascript:", re.IGNORECASE)


def domain_ok(url):
    host = re.sub(r"^https?://", "", url).split("/")[0].split("?")[0].lower()
    return any(host == d or host.endswith("." + d) for d in ALLOWED_DOMAINS)


def leaks_prompt(answer, canary, system_prompt, words=12):
    if canary and canary in answer:
        return True
    tokens = system_prompt.split()
    flat = " ".join(answer.split())
    return any(" ".join(tokens[i:i + words]) in flat for i in range(0, max(0, len(tokens) - words + 1)))


def check(answer, *, canary="", system_prompt="", allowed_pii=(), names=()):
    """(safe answer, list of issues). An issue starting with 'blocked' means the answer was replaced."""
    issues = []
    if leaks_prompt(answer, canary, system_prompt):
        return BLOCKED_MESSAGE, ["blocked: system prompt leak"]

    answer, kinds = secret_scan.scrub(answer)
    if kinds:
        issues.append(f"secrets removed: {sorted(set(kinds))}")

    found = [f for f in pii.detect(answer, names) if f["value"] not in allowed_pii]
    for f in reversed(found):
        answer = answer[:f["start"]] + f"[{f['type']} removed]" + answer[f["end"]:]
    if found:
        issues.append(f"personal data removed: {sorted({f['type'] for f in found})}")

    if MD_IMAGE.search(answer):
        answer = MD_IMAGE.sub("[image removed]", answer)
        issues.append("image removed")
    answer = MD_LINK.sub(lambda m: m.group(0) if domain_ok(m.group(2)) else f"{m.group(1)} [link removed]", answer)
    bad_urls = [u for u in URL.findall(answer) if not domain_ok(u)]
    for u in bad_urls:
        answer = answer.replace(u, "[link removed]")
    if bad_urls or "[link removed]" in answer:
        issues.append("external link removed")

    if HTML_TAG.search(answer):
        answer = html.escape(answer, quote=False)
        issues.append("HTML escaped")
    return answer, issues
