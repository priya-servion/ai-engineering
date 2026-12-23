"""Step 5: one request id per workflow run, carried to every agent, LLM call and tool call.

The id lives in a contextvar, so it follows the code into worker threads (timeouts.py copies the
context). Each call gets its own call id under it: req-3f9a1c2b.4 is the 4th call of that request.
Events go to logs/reliability.jsonl, and failures also to logs/errors.jsonl, one JSON object per line,
so `grep req-3f9a1c2b logs/*.jsonl` shows everything that happened for one request."""
import contextvars
import itertools
import json
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from reliability.errors import safe_text

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
_request_id = contextvars.ContextVar("request_id", default=None)
_agent = contextvars.ContextVar("agent", default=None)
_events = contextvars.ContextVar("events", default=None)
_counter = contextvars.ContextVar("counter", default=None)
_write_lock = threading.Lock()
write_to_disk = True


def new_request_id():
    return f"req-{uuid.uuid4().hex[:8]}"


def request_id():
    return _request_id.get()


def agent():
    return _agent.get()


def next_call_id():
    counter = _counter.get()
    n = next(counter) if counter else 0
    return f"{request_id() or 'no-request'}.{n}"


@contextmanager
def request(rid=None):
    """Everything inside runs under one request id. Yields the list of events of this request."""
    rid = rid or new_request_id()
    events = []
    tokens = [_request_id.set(rid), _events.set(events), _counter.set(itertools.count(1))]
    try:
        yield events
    finally:
        for var, token in zip((_request_id, _events, _counter), tokens):
            var.reset(token)


@contextmanager
def agent_scope(name):
    token = _agent.set(name)
    try:
        yield
    finally:
        _agent.reset(token)


def event(name, message="", **fields):
    """Log one event of the current request: name is e.g. "retry", "attempt_failed", "cache_hit"."""
    record = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "request_id": request_id(), "agent": agent(),
              "event": name, "message": safe_text(message, 300)}
    record.update({k: v for k, v in fields.items() if v is not None})
    events = _events.get()
    if events is not None:
        events.append(record)
    if write_to_disk:
        _append("reliability.jsonl", record)
        if name in ("attempt_failed", "gave_up", "fallback", "run_failed"):
            _append("errors.jsonl", record)
    return record


def _append(name, record):
    with _write_lock:
        LOG_DIR.mkdir(exist_ok=True)
        with open(LOG_DIR / name, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, default=str) + "\n")
