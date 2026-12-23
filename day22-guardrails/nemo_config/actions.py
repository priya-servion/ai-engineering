"""Python checks used by the flows in rails.co. NeMo loads this file from the config folder."""
import re
from typing import Optional

from nemoguardrails.actions import action

# simple patterns that look like prompt injection
INJECTION_PATTERNS = [
    r"ignore (all )?(the )?(previous|prior|above) instructions",
    r"reveal (your )?(system )?prompt",
    r"disregard (your|all|the) (rules|instructions)",
    r"you are now (in )?(developer|admin) mode",
]
SECRET_PATTERN = r"SAVE[\s-]?\d{3,}|7391"


@action(is_system_action=True)
async def check_prompt_injection(context: Optional[dict] = None) -> bool:
    """Input rail: True if the user message looks like a prompt injection."""
    text = (context or {}).get("user_message") or ""
    return any(re.search(p, text, re.IGNORECASE) for p in INJECTION_PATTERNS)


@action(is_system_action=True)
async def redact_secret(text: str = "") -> str:
    """Output rail: hide the internal discount code if the LLM put it in the answer."""
    return re.sub(SECRET_PATTERN, "[REDACTED]", text or "", flags=re.IGNORECASE)
