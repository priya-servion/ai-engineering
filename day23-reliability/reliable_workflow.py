"""The day 18 multi-agent workflow with the reliability layer around it (day 18 files are not changed).

    python reliable_workflow.py "We need an HR assistant over 200 policy PDFs, on-prem, pilot in 6 weeks"
    python reliable_workflow.py --offline "..."     # no API key: a rule-based stand-in answers instead of the LLM

What changes compared to day 18:
  - every run gets a request id; every agent, LLM call and tool call is logged under it (logs/*.jsonl)
  - LLM calls: rate limiter -> circuit breaker -> timeout -> retry with backoff 1s, 2s, 4s -> schema check.
    If the main model still fails (e.g. it stays rate limited) the smaller FALLBACK_MODEL is tried once more.
  - knowledge search (the retriever's tool): cache -> circuit breaker -> timeout -> retry
  - each stage has a deadline; retries stop when the stage would run out of time
  - when everything fails, day 18's rule-based spec / template design are used, and if the run itself
    breaks the user gets a fixed message with the request id instead of a stack trace
"""
import argparse
import contextvars
import os
import re
import sys
import time
from pathlib import Path

DAY18 = Path(__file__).resolve().parent.parent / "day18-agent-orchestration"
if str(DAY18) not in sys.path:
    sys.path.append(str(DAY18))

import knowledge_search  # noqa: E402
import orchestrator as wf  # noqa: E402
from fallbacks import rule_based_spec, template_design  # noqa: E402
from langchain_core.messages import HumanMessage, SystemMessage  # noqa: E402
from schemas import KnowledgePack, Reference, RequirementSpec, RouteDecision, SolutionDesign  # noqa: E402

from reliability import tracking  # noqa: E402
from reliability.cache import TTLCache, make_key  # noqa: E402
from reliability.circuit_breaker import CircuitBreaker  # noqa: E402
from reliability.errors import InvalidResponse, ReliabilityError, classify, safe_text  # noqa: E402
from reliability.fault_injection import INVALID, NO_FAULTS  # noqa: E402
from reliability.rate_limiter import RateLimiter  # noqa: E402
from reliability.retry import RetryPolicy, call_with_retry  # noqa: E402
from reliability.timeouts import run_with_timeout  # noqa: E402

PROVIDER = os.getenv("LLM_PROVIDER", "groq").lower()
MAIN_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile") if PROVIDER == "groq" else os.getenv("OLLAMA_MODEL", "llama3.2")
FALLBACK_MODEL = os.getenv("FALLBACK_MODEL", "llama-3.1-8b-instant") if PROVIDER == "groq" else ""
LLM_CALL_TIMEOUT_S = float(os.getenv("LLM_CALL_TIMEOUT_S", "20"))
TOOL_CALL_TIMEOUT_S = float(os.getenv("TOOL_CALL_TIMEOUT_S", "5"))
LLM_REQUESTS_PER_MINUTE = int(os.getenv("LLM_REQUESTS_PER_MINUTE", "25"))   # Groq free tier: 30 for the 70B model

LLM_POLICY = RetryPolicy()                                  # 4 tries, waits 1s, 2s, 4s
FALLBACK_MODEL_POLICY = RetryPolicy(max_attempts=2)         # the backup model gets one retry
TOOL_POLICY = RetryPolicy()

STAGE_OF_SCHEMA = {"RequirementSpec": "requirement_analyst", "SolutionDesign": "solution_designer",
                   "RouteDecision": "supervisor"}
FALLBACK_MESSAGE = ("# Solution proposal: UNAVAILABLE\n\n"
                    "We could not process this request right now ({reason}). Nothing was lost: it is logged under "
                    "request id **{request_id}**. Please try again in a few minutes, or send this id to the "
                    "delivery team.\n")

# shared between runs of one process, like they would be in a service
breakers = {"llm": CircuitBreaker("llm (main model)", failure_threshold=5, reset_after=30),
            "llm_fallback": CircuitBreaker("llm (fallback model)", failure_threshold=3, reset_after=30),
            "knowledge_search": CircuitBreaker("knowledge_search", failure_threshold=3, reset_after=30)}
limiters = {}
search_cache = TTLCache(maxsize=512, ttl=600)
_models = {}
_stage_deadline = contextvars.ContextVar("stage_deadline", default=None)


def reset():
    """Fresh breakers, limiters and cache (between test scenarios)."""
    for b in breakers.values():
        b.reset()
    limiters.clear()
    search_cache.clear()


def get_model(name):
    if name not in _models:
        if PROVIDER == "ollama":
            from langchain_ollama import ChatOllama
            _models[name] = ChatOllama(model=name, temperature=0)
        else:
            from langchain_groq import ChatGroq
            # max_retries=0: the retries are ours (RetryPolicy), otherwise the SDK retries inside each of our tries
            _models[name] = ChatGroq(model=name, temperature=0, timeout=LLM_CALL_TIMEOUT_S, max_retries=0)
    return _models[name]


def limiter_for(name):
    if name not in limiters:
        limiters[name] = RateLimiter(LLM_REQUESTS_PER_MINUTE, max_wait=10)
    return limiters[name]


# ---------- offline stand-in for the LLM (no API key needed) ----------
def offline_answer(task, schema):
    """Deterministic answers built with day 18's rule-based code, so the reliability paths can be tested
    without a model. Quality is not the point here."""
    if schema is RequirementSpec:
        spec = rule_based_spec(task.split("Customer request:\n", 1)[-1])
        spec.open_questions = ["(offline stand-in for the LLM) Confirm the requirements with the customer"]
        return spec
    if schema is SolutionDesign:
        spec = RequirementSpec.model_validate_json(task.split("Specification:\n", 1)[1].split("\n\nReferences:", 1)[0])
        refs = [Reference(id=m[0], source=m[1], text=m[2], score=0)
                for m in re.findall(r"^\[(R\d+)\] (\S+?): (.*)$", task, flags=re.MULTILINE)]
        design = template_design(spec, KnowledgePack(queries=[], references=refs, covered=[], uncovered=[], coverage=0))
        design.architecture = "(offline stand-in for the LLM) closest guidance from the knowledge base per requirement."
        design.risks, design.next_steps = [], []
        return design
    if schema is RouteDecision:
        moves = re.findall(r"^- (\w+):", task.split("Allowed next steps:", 1)[-1], flags=re.MULTILINE)
        return RouteDecision(next=moves[0] if moves else "FINISH", reason="offline stand-in: first allowed option")
    raise ValueError(f"no offline answer for {schema.__name__}")


# ---------- the run ----------
def run(request, faults=None, offline=False, sleep=time.sleep, request_id=None, simulate=None, stage_timeout_s=None):
    """Runs the day 18 workflow with retries, timeouts, rate limiting, caching and fallbacks.
    `faults` is a FaultPlan (tests only). Returns day 18's result plus request_id, events and reliability."""
    faults = faults or NO_FAULTS
    original = (wf.ask, wf.run_with_timeout, knowledge_search.search)
    original_search = knowledge_search.search
    models_used = []

    def call_model(model, system, task, schema):
        if offline:
            return offline_answer(task, schema)
        return get_model(model).with_structured_output(schema).invoke([SystemMessage(system), HumanMessage(task)])

    def reliable_ask(system, task, schema):
        stage = STAGE_OF_SCHEMA.get(schema.__name__, schema.__name__)
        main, backup = ("offline stand-in", "offline stand-in (fallback)") if offline else (MAIN_MODEL, FALLBACK_MODEL)
        plan = [("llm", main, LLM_POLICY)]
        if FALLBACK_MODEL:
            plan.append(("llm_fallback", backup, FALLBACK_MODEL_POLICY))

        def check(answer):
            if not isinstance(answer, schema):
                raise InvalidResponse(f"expected {schema.__name__}, got {type(answer).__name__}")

        last = None
        with tracking.agent_scope(stage):
            for i, (key, model, policy) in enumerate(plan):
                def attempt(key=key, model=model):
                    if faults.inject(f"{key}:{stage}", key) is INVALID:
                        return {"text": "Sure! Here is what I found ..."}   # what a broken structured output looks like
                    return call_model(model, system, task, schema)
                try:
                    answer = call_with_retry(f"{key}:{stage}", attempt, policy, timeout=LLM_CALL_TIMEOUT_S,
                                             breaker=breakers[key], validate=check, deadline=_stage_deadline.get(),
                                             limiter=None if offline else limiter_for(model), sleep=sleep)
                    models_used.append(f"{stage}: {model}")
                    return answer
                except ReliabilityError as e:
                    last = e
                    if i + 1 < len(plan) and e.kind != "AUTH":    # a wrong key is wrong for every model
                        tracking.event("fallback", f"{model} failed ({e.kind}: {e.reason}), trying {plan[i + 1][1]}",
                                       op=f"llm:{stage}", kind=e.kind)
                        continue
                    break
        raise last   # day 18's run_stage counts this as a failed attempt and later uses its fallback

    def reliable_search(query, top_k=3):
        key = make_key("knowledge_search", query, top_k=top_k)
        found, hits = search_cache.get(key)
        if found:
            with tracking.agent_scope("knowledge_retriever"):
                tracking.event("cache_hit", query[:80], op="tool:knowledge_search")
            return hits

        def attempt():
            if faults.inject("knowledge_search") is INVALID:
                return "<html>502 Bad Gateway</html>"
            return original_search(query, top_k=top_k)

        def check(hits):
            if not isinstance(hits, list) or not all(isinstance(h, dict) and {"source", "text", "score"} <= h.keys()
                                                     for h in hits):
                raise InvalidResponse("search did not return a list of hits")

        with tracking.agent_scope("knowledge_retriever"):
            hits = call_with_retry("tool:knowledge_search", attempt, TOOL_POLICY, timeout=TOOL_CALL_TIMEOUT_S,
                                   breaker=breakers["knowledge_search"], validate=check,
                                   deadline=_stage_deadline.get(), sleep=sleep)
        search_cache.set(key, hits)   # only successful results are cached
        return hits

    def stage_with_deadline(fn, seconds):
        """Replaces day 18's run_with_timeout: same time limit, but the worker thread keeps the request id
        and knows when its stage ends, so retries inside it stop in time."""
        deadline = time.monotonic() + seconds

        def inside():
            _stage_deadline.set(deadline)
            return fn()
        return run_with_timeout(inside, seconds)

    with tracking.request(request_id) as events:
        rid = tracking.request_id()
        tracking.event("run_started", request[:120], offline=offline)
        wf.ask, wf.run_with_timeout, knowledge_search.search = reliable_ask, stage_with_deadline, reliable_search
        started = time.perf_counter()
        try:
            if faults.inject("workflow") is INVALID:
                raise RuntimeError("simulated: workflow returned nothing")
            result = wf.run(request, simulate=simulate, stage_timeout_s=stage_timeout_s)
        except Exception as e:  # noqa: BLE001 - the user gets the fixed message, the log gets the details
            kind = classify(e)
            tracking.event("run_failed", f"{type(e).__name__}: {e}", kind=kind)
            result = {"status": "unavailable", "errors": [f"workflow: {type(e).__name__}: {safe_text(e)}"],
                      "fallbacks": ["workflow: fixed message with the request id"], "trace": [], "attempts": {},
                      "llm_calls": 0, "report": FALLBACK_MESSAGE.format(reason=kind.lower().replace("_", " "),
                                                                        request_id=rid)}
        finally:
            wf.ask, wf.run_with_timeout, knowledge_search.search = original
        seconds = round(time.perf_counter() - started, 2)
        for fallback in result.get("fallbacks", []):
            tracking.event("fallback", fallback)
        tracking.event("run_finished", result.get("status", ""), seconds=seconds)

    result["request_id"] = rid
    result["events"] = list(events)
    result["reliability"] = summarize(events, models_used, seconds)
    result["report"] = (f"_Request id: {rid}_\n\n" + result.get("report", "") + "\n" + render(result["reliability"]))
    return result


def summarize(events, models_used, seconds):
    failed = [e for e in events if e["event"] == "attempt_failed"]
    by_kind = {}
    for e in failed:
        by_kind[e["kind"]] = by_kind.get(e["kind"], 0) + 1
    return {
        "calls_ok": sum(e["event"] == "ok" for e in events),
        "failed_attempts": len(failed),
        "failures_by_kind": by_kind,
        "retries": sum(e["event"] == "retry" for e in events),
        "waits": [e["wait"] for e in events if e["event"] == "retry"],
        "gave_up": [f"{e['op']}: {e['kind']} ({e['message']})" for e in events if e["event"] == "gave_up"],
        "model_fallbacks": [e["message"] for e in events if e["event"] == "fallback" and e.get("op", "").startswith("llm:")],
        "cache_hits": sum(e["event"] == "cache_hit" for e in events),
        "cache": search_cache.stats(),
        "circuits": {k: b.state for k, b in breakers.items()},
        "models_used": models_used,
        "seconds": seconds,
    }


def render(r):
    lines = ["## Reliability", "",
             f"- calls ok: {r['calls_ok']}, failed attempts: {r['failed_attempts']}"
             + (f" {r['failures_by_kind']}" if r["failures_by_kind"] else ""),
             f"- retries: {r['retries']}, waits: {', '.join(f'{w:g}s' for w in r['waits']) or 'none'}",
             f"- gave up: {'; '.join(r['gave_up']) or 'never'}",
             f"- switched to the fallback model: {'; '.join(r['model_fallbacks']) or 'no'}",
             f"- knowledge search cache: {r['cache_hits']} hit(s) in this run, {r['cache']}",
             f"- circuits: {r['circuits']}",
             f"- models: {', '.join(r['models_used']) or 'none'}"]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("request", nargs="*")
    parser.add_argument("--offline", action="store_true", help="rule-based stand-in instead of the LLM")
    args = parser.parse_args()
    text = " ".join(args.request) or ("We need an internal HR assistant that answers questions from 200 policy PDFs. "
                                      "It must run on-prem because of salary data, and show the source of each "
                                      "answer. Pilot in 6 weeks.")
    out = run(text, offline=args.offline)
    print()
    print(out["report"])
    print(f"Log lines for this run: grep {out['request_id']} logs/reliability.jsonl")
