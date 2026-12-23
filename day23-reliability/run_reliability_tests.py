"""Step 9: runs the workflow under simulated failures and checks that it recovers the way it should.

    python run_reliability_tests.py --offline --fast   # no API key, waits are logged but not slept (~seconds)
    python run_reliability_tests.py                    # real model, real waits (a few minutes, ~40 LLM calls)
    python run_reliability_tests.py rate_limit_persistent cache_repeat   # only some scenarios

Faults are injected in our code just before the real call (reliability/fault_injection.py), so the real
retry / timeout / fallback code runs. Writes results/reliability_results.md and results/<scenario>.md.
"""
import argparse
import sys
import time
from pathlib import Path

import reliable_workflow as rw
from reliability.fault_injection import FaultPlan

OUT = Path(__file__).resolve().parent / "results"
HR = ("We need an internal HR assistant that answers employee questions from 200 policy PDFs. It must run on-prem "
      "because the documents include salary bands, and every answer must show which policy it comes from. "
      "Pilot with 50 employees in 6 weeks.")


def fallbacks(r):
    return " ".join(r.get("fallbacks", []))


# name: (what it shows, fault plan, settings, checks)
# each check is (description, function(result) -> bool)
SCENARIOS = {
    "baseline": (
        "no faults: every call works the first time", {}, {},
        [("no retries", lambda r: r["reliability"]["retries"] == 0),
         ("no fallbacks", lambda r: not r.get("fallbacks"))]),
    "transient_network": (
        "analyst LLM call loses the connection twice, the 3rd try works",
        {"llm:requirement_analyst": ["network", "network"]}, {},
        [("2 retries", lambda r: r["reliability"]["retries"] == 2),
         ("waits ~1s then ~2s", lambda r: _close(r["reliability"]["waits"], [1, 2])),
         ("no fallbacks", lambda r: not r.get("fallbacks"))]),
    "llm_timeout": (
        "analyst LLM call hangs 8s, longer than the 5s call timeout; the retry works",
        {"llm:requirement_analyst": ["slow:8"]}, {"LLM_CALL_TIMEOUT_S": 5.0},
        [("1 TIMEOUT", lambda r: r["reliability"]["failures_by_kind"] == {"TIMEOUT": 1}),
         ("no fallbacks", lambda r: not r.get("fallbacks"))]),
    "rate_limit_retry_after": (
        "429 with Retry-After: 3 -> waits 3s, not 1s",
        {"llm:solution_designer": ["rate_limit:3"]}, {},
        [("1 RATE_LIMIT", lambda r: r["reliability"]["failures_by_kind"] == {"RATE_LIMIT": 1}),
         ("waited the Retry-After", lambda r: _close(r["reliability"]["waits"], [3])),
         ("no fallbacks", lambda r: not r.get("fallbacks"))]),
    "rate_limit_persistent": (
        "main model keeps answering 429: 4 tries (1s, 2s, 4s), then the fallback model answers",
        {"llm:solution_designer": ["rate_limit*"]}, {},
        [("4 tries per call on the main model", lambda r: r["reliability"]["failures_by_kind"]["RATE_LIMIT"] % 4 == 0),
         ("waits ~1s, 2s, 4s", lambda r: _close(r["reliability"]["waits"][:3], [1, 2, 4])),
         ("fallback model answered", lambda r: len(r["reliability"]["model_fallbacks"]) >= 1),
         ("no template fallback needed", lambda r: "template" not in fallbacks(r))]),
    "retry_after_too_long": (
        "429 with Retry-After: 60 -> no point waiting, straight to the fallback model",
        {"llm:requirement_analyst": ["rate_limit:60"]}, {},
        [("no retry on the main model", lambda r: r["reliability"]["retries"] == 0),
         ("switched model", lambda r: len(r["reliability"]["model_fallbacks"]) == 1)]),
    "invalid_response": (
        "designer answers in the wrong format once, asked again",
        {"llm:solution_designer": ["invalid"]}, {},
        [("1 INVALID_RESPONSE", lambda r: r["reliability"]["failures_by_kind"] == {"INVALID_RESPONSE": 1}),
         ("no fallbacks", lambda r: not r.get("fallbacks"))]),
    "auth_error": (
        "API key rejected: not retried, no model switch, day 18 rule-based fallbacks",
        {"llm": ["auth*"]}, {},
        [("no retries", lambda r: r["reliability"]["retries"] == 0),
         ("no model switch", lambda r: not r["reliability"]["model_fallbacks"]),
         ("rule-based spec", lambda r: "rule-based" in fallbacks(r)),
         ("template design", lambda r: "template" in fallbacks(r)),
         ("status partial", lambda r: r["status"] == "partial")]),
    "tool_transient": (
        "knowledge search times out, then a 503, then works",
        {"knowledge_search": ["timeout", "server"]}, {},
        [("TIMEOUT + SERVER", lambda r: r["reliability"]["failures_by_kind"] == {"TIMEOUT": 1, "SERVER": 1}),
         ("no fallbacks", lambda r: not r.get("fallbacks"))]),
    "tool_down": (
        "knowledge search is down: circuit opens, design continues without references",
        {"knowledge_search": ["down*"]}, {},
        [("circuit open", lambda r: r["reliability"]["circuits"]["knowledge_search"] == "open"),
         ("empty knowledge fallback", lambda r: "no references" in fallbacks(r)),
         ("report still written", lambda r: "Proposed solution" in r["report"])]),
    "llm_down": (
        "both models unreachable: circuits open, rule-based spec + template design",
        {"llm": ["down*"], "llm_fallback": ["down*"]}, {},
        [("main circuit open", lambda r: r["reliability"]["circuits"]["llm"] == "open"),
         ("rule-based spec", lambda r: "rule-based" in fallbacks(r)),
         ("template design", lambda r: "template" in fallbacks(r)),
         ("status partial", lambda r: r["status"] == "partial")]),
    "workflow_crash": (
        "the workflow itself breaks: fixed message with the request id, no stack trace",
        {"workflow": ["down"]}, {},
        [("status unavailable", lambda r: r["status"] == "unavailable"),
         ("request id in the message", lambda r: r["request_id"] in r["report"]),
         ("no traceback", lambda r: "Traceback" not in r["report"])]),
    "cache_repeat": (
        "same request twice: the second run reads every search from the cache",
        {}, {"repeat": True},
        [("cache hits on the 2nd run", lambda r: r["reliability"]["cache_hits"] > 0),
         ("no search calls on the 2nd run", lambda r: not any(e["event"] == "ok" and e["op"] == "tool:knowledge_search"
                                                              for e in r["events"]))]),
}


def _close(waits, expected, tolerance=0.15):
    """Waits have +-10 % jitter."""
    return len(waits) == len(expected) and all(abs(w - x) <= x * tolerance for w, x in zip(waits, expected))


def run_scenario(name, offline, sleep):
    what, plan, settings, checks = SCENARIOS[name]
    rw.reset()
    saved_timeout = rw.LLM_CALL_TIMEOUT_S
    rw.LLM_CALL_TIMEOUT_S = settings.get("LLM_CALL_TIMEOUT_S", saved_timeout)
    try:
        if settings.get("repeat"):
            rw.run(HR, offline=offline, sleep=sleep)
        start = time.perf_counter()
        result = rw.run(HR, faults=FaultPlan(plan), offline=offline, sleep=sleep)
        seconds = time.perf_counter() - start
    finally:
        rw.LLM_CALL_TIMEOUT_S = saved_timeout
    results = [(desc, bool(_safe(check, result))) for desc, check in checks]
    return what, result, seconds, results


def _safe(check, result):
    try:
        return check(result)
    except Exception:  # noqa: BLE001 - a check that crashes is a failed check
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs="*")
    parser.add_argument("--offline", action="store_true", help="rule-based stand-in instead of the LLM")
    parser.add_argument("--fast", action="store_true", help="log the backoff waits but don't sleep them")
    args = parser.parse_args()
    names = args.names or list(SCENARIOS)
    sleep = (lambda s: None) if args.fast else time.sleep
    OUT.mkdir(exist_ok=True)

    rows, passed_all = [], True
    for name in names:
        print(f"\n===== {name} =====")
        what, result, seconds, checks = run_scenario(name, args.offline, sleep)
        ok = all(p for _, p in checks)
        passed_all &= ok
        r = result["reliability"]
        (OUT / f"{name}.md").write_text(f"_Scenario: {what}_\n\n" + result["report"] + "\n**Checks**\n\n" +
                                        "\n".join(f"- [{'x' if p else ' '}] {d}" for d, p in checks) + "\n",
                                        encoding="utf-8")
        rows.append(f"| {name} | {'PASS' if ok else 'FAIL'} | {result.get('status')} | {r['retries']} "
                    f"| {', '.join(f'{w:g}' for w in r['waits']) or '-'} | {_kinds(r)} "
                    f"| {len(result.get('fallbacks', [])) + len(r['model_fallbacks'])} | {r['cache_hits']} "
                    f"| {seconds:.1f} | {result['request_id']} |")
        for desc, p in checks:
            print(f"  [{'ok' if p else 'FAIL'}] {desc}")
        if not args.offline:
            time.sleep(3)   # be gentle with the free Groq tier

    mode = "offline stand-in" if args.offline else f"{rw.PROVIDER} {rw.MAIN_MODEL} (fallback {rw.FALLBACK_MODEL or 'none'})"
    summary = ["# Reliability test results", "",
               f"Run: {time.strftime('%Y-%m-%d %H:%M')}, model: {mode}, waits {'logged only (--fast)' if args.fast else 'real'}", "",
               "| Scenario | Result | Status | Retries | Waits (s) | Failures | Fallbacks | Cache hits | Time (s) | Request id |",
               "|---|---|---|---|---|---|---|---|---|---|", *rows, "",
               "What each scenario does: `run_reliability_tests.py` (SCENARIOS). Details: `results/<scenario>.md`. "
               "Every event of a run: `grep <request id> logs/reliability.jsonl`."]
    (OUT / "reliability_results.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    print("\n" + "\n".join(summary))
    return 0 if passed_all else 1


def _kinds(r):
    return ", ".join(f"{k} x{n}" for k, n in r["failures_by_kind"].items()) or "-"


if __name__ == "__main__":
    sys.exit(main())
