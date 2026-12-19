"""Langfuse setup + a local execution log.

Every step of the workflow goes through `observe_step()`, which
  1. creates a Langfuse observation (span / generation / agent / retriever ...) so it shows in the trace tree
  2. writes the same step to a local log (logs/<run>.jsonl) with duration, status, tokens and cost

The local log means the latency / token / failure numbers exist even without the dashboard,
and `analyze_logs.py` turns them into a report.

Langfuse reads LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY and LANGFUSE_BASE_URL from the environment.
Without keys the client is disabled and only the local log is written.
"""
import json
import os
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from langfuse import get_client, propagate_attributes

load_dotenv()

langfuse = get_client()
LANGFUSE_ON = bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))
LOG_DIR = Path(__file__).resolve().parent / "logs"

# USD per 1M tokens (input, output). Estimates from Groq's price list, check it before trusting the numbers.
PRICES_PER_M = {
    "llama-3.3-70b-versatile": (0.59, 0.79),
    "llama-3.1-8b-instant": (0.05, 0.08),
}

_run = {"records": None, "start": None}   # the run that is being traced right now


def estimate_cost(model, input_tokens, output_tokens):
    price_in, price_out = PRICES_PER_M.get(model, (0.0, 0.0))
    cost_in = input_tokens * price_in / 1_000_000
    cost_out = output_tokens * price_out / 1_000_000
    return {"input": round(cost_in, 8), "output": round(cost_out, 8), "total": round(cost_in + cost_out, 8)}


def _preview(value, limit=300):
    if value is None:
        return None
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    return text if len(text) <= limit else text[:limit] + " ..."


class Step:
    """Handle for one observation: update it, mark it failed. Keeps Langfuse and the local log in sync."""

    def __init__(self, observation, record):
        self.obs = observation
        self.record = record

    def update(self, output=None, metadata=None, usage=None, cost=None, model=None, **extra):
        kwargs = {k: v for k, v in {"output": output, "metadata": metadata, "usage_details": usage,
                                    "cost_details": cost, "model": model, **extra}.items() if v is not None}
        self.obs.update(**kwargs)
        if output is not None:
            self.record["output"] = _preview(output)
        if metadata:
            self.record.setdefault("metadata", {}).update(metadata)
        if usage:
            self.record["input_tokens"] = usage.get("input", 0)
            self.record["output_tokens"] = usage.get("output", 0)
        if cost:
            self.record["cost_usd"] = cost.get("total", 0.0)
        if model:
            self.record["model"] = model

    def error(self, message, kind="error"):
        self.obs.update(level="ERROR", status_message=f"{kind}: {message}")
        self.record.update(status=kind, error=str(message)[:300])

    def warning(self, message):
        self.obs.update(level="WARNING", status_message=message)
        self.record.update(status="warning", error=message)


@contextmanager
def observe_step(name, as_type="span", input=None, metadata=None, **kwargs):
    """One step in the trace. Exceptions are marked as errors and re-raised."""
    started = time.perf_counter()
    records = _run["records"]  # the run this step belongs to, even if it finishes late in another thread
    record = {"name": name, "type": as_type, "status": "ok", "input": _preview(input),
              "metadata": dict(metadata or {}),
              "offset_ms": round((started - _run["start"]) * 1000) if _run["start"] else 0}
    with langfuse.start_as_current_observation(name=name, as_type=as_type, input=input, metadata=metadata,
                                               **kwargs) as obs:
        step = Step(obs, record)
        try:
            yield step
        except Exception as e:
            step.error(e, kind="timeout" if isinstance(e, TimeoutError) else type(e).__name__)
            raise
        finally:
            record["duration_ms"] = round((time.perf_counter() - started) * 1000)
            if records is not None:
                records.append(record)


@contextmanager
def trace_run(run_name, request, tags=None, session_id=None):
    """Root of one workflow run: one Langfuse trace + one local log file."""
    _run["records"], _run["start"] = [], time.perf_counter()
    info = {"run": run_name, "trace_id": None, "trace_url": None, "log_file": None}
    try:
        with observe_step("solution_workflow", as_type="agent", input={"request": request},
                          metadata={"run": run_name}) as root:
            with propagate_attributes(trace_name="solution_workflow", session_id=session_id,
                                      tags=tags or [], metadata={"run": run_name}):
                info["trace_id"] = langfuse.get_current_trace_id()
                yield root, info
    finally:
        records = _run["records"] or []
        records.sort(key=lambda r: r["offset_ms"])
        LOG_DIR.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        log_file = LOG_DIR / f"{stamp}_{run_name}.jsonl"
        with open(log_file, "w", encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps({"run": run_name, "trace_id": info["trace_id"], **r}, default=str) + "\n")
        info["log_file"] = str(log_file)
        if LANGFUSE_ON:
            info["trace_url"] = langfuse.get_trace_url(trace_id=info["trace_id"])
        _run["records"], _run["start"] = None, None


def score_trace(name, value, comment=None):
    """Score on the whole trace (shows in the trace list, can be filtered and charted)."""
    langfuse.score_current_trace(name=name, value=value, comment=comment)
    if _run["records"] is not None:
        _run["records"].append({"name": f"score:{name}", "type": "score", "status": "ok", "value": value,
                                "comment": comment, "duration_ms": 0,
                                "offset_ms": round((time.perf_counter() - _run["start"]) * 1000)})


def flush():
    """Langfuse sends in the background; call this before the script exits."""
    langfuse.flush()
