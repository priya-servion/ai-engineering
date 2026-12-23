"""Step 6: turn any exception into something the code (and a person reading the log) can act on.

Kinds and what we do with them:
  NETWORK, TIMEOUT, SERVER     temporary -> retry with backoff
  RATE_LIMIT                   temporary -> retry, waiting at least the Retry-After the provider sends
  INVALID_RESPONSE             the model answered in the wrong format -> retry once
  AUTH, BAD_REQUEST            will fail again the same way -> no retry, go to the fallback
  UNAVAILABLE                  our circuit breaker is open -> no call at all, go to the fallback
  UNKNOWN                      probably a bug in our code -> no retry, log it
"""
import re

RETRYABLE = frozenset({"NETWORK", "TIMEOUT", "SERVER", "RATE_LIMIT", "INVALID_RESPONSE"})
SERVICE_FAILURES = frozenset({"NETWORK", "TIMEOUT", "SERVER", "AUTH"})   # these count for the circuit breaker

SAFE_MESSAGES = {
    "NETWORK": "Could not reach the service.",
    "TIMEOUT": "The service did not answer in time.",
    "SERVER": "The service had an internal error.",
    "RATE_LIMIT": "Too many requests to the service.",
    "INVALID_RESPONSE": "The service answered in an unexpected format.",
    "AUTH": "The service did not accept our credentials.",
    "BAD_REQUEST": "The service did not accept the request.",
    "UNAVAILABLE": "The service is paused after repeated failures.",
    "UNKNOWN": "Unexpected error.",
}
SECRET_LIKE = re.compile(r"\b(?:gsk|sk|pk)[-_][A-Za-z0-9_-]{10,}|(?i:bearer)\s+\S+|(?i:api[_-]?key)=\S+")


class InvalidResponse(Exception):
    """The call worked but the result is not what we asked for (wrong schema, empty)."""


class CircuitOpen(Exception):
    """Raised by the circuit breaker instead of calling a service that keeps failing."""


class LocalRateLimit(Exception):
    """Our own limiter would have to wait longer than allowed."""


class SimulatedHTTPError(Exception):
    """Looks like a provider SDK error (status_code + response headers). Used by the fault injection."""

    def __init__(self, status_code, message="", retry_after=None):
        super().__init__(message or f"HTTP {status_code}")
        self.status_code = status_code
        self.headers = {"retry-after": str(retry_after)} if retry_after is not None else {}


class ReliabilityError(Exception):
    """What callers get once retries are used up: kind, operation, attempts, request id. No stack, no secrets."""

    def __init__(self, kind, op, detail="", request_id=None, attempts=0, reason=""):
        super().__init__(f"{kind} in {op} after {attempts} attempt(s): {detail}")
        self.kind, self.op, self.detail = kind, op, detail
        self.request_id, self.attempts, self.reason = request_id, attempts, reason

    def safe_message(self):
        return f"{SAFE_MESSAGES.get(self.kind, SAFE_MESSAGES['UNKNOWN'])} (request {self.request_id})"

    def to_dict(self):
        return {"kind": self.kind, "op": self.op, "attempts": self.attempts, "reason": self.reason,
                "detail": self.detail, "request_id": self.request_id}


def safe_text(text, limit=200):
    """Error text for logs: no keys or tokens, not too long."""
    return SECRET_LIKE.sub("[hidden]", " ".join(str(text).split()))[:limit]


def status_code_of(exc):
    for obj in (exc, getattr(exc, "response", None)):
        code = getattr(obj, "status_code", None)
        if isinstance(code, int):
            return code
    return None


def retry_after_of(exc):
    """Seconds from a Retry-After header, if the error carries one."""
    headers = getattr(exc, "headers", None) or getattr(getattr(exc, "response", None), "headers", None)
    if not headers:
        return None
    value = headers.get("retry-after") or headers.get("Retry-After")
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def classify(exc):
    if isinstance(exc, ReliabilityError):
        return exc.kind
    if isinstance(exc, CircuitOpen):
        return "UNAVAILABLE"
    if isinstance(exc, LocalRateLimit):
        return "RATE_LIMIT"
    if isinstance(exc, InvalidResponse):
        return "INVALID_RESPONSE"
    name, code = type(exc).__name__, status_code_of(exc)
    if code == 429 or "RateLimit" in name:
        return "RATE_LIMIT"
    if code in (401, 403) or "Authentication" in name or "PermissionDenied" in name:
        return "AUTH"
    if code == 408 or isinstance(exc, TimeoutError) or "Timeout" in name:
        return "TIMEOUT"
    if code is not None and code >= 500:
        return "SERVER"
    if code == 400 and "tool_use_failed" in str(exc):
        return "INVALID_RESPONSE"   # Groq: the model's structured output didn't parse
    if code is not None and 400 <= code < 500:
        return "BAD_REQUEST"
    if isinstance(exc, ConnectionError) or "Connection" in name:
        return "NETWORK"
    if "ValidationError" in name or "OutputParser" in name or "JSONDecodeError" in name:
        return "INVALID_RESPONSE"
    return "UNKNOWN"
