"""Runs guardrail_cases.json and writes results/guardrail_results.md and .json.

    python run_guardrail_tests.py --offline     # input, tool and config cases: no LLM, no key
    python run_guardrail_tests.py               # everything (chat, config generation, day 18 workflow use Groq)

Case types:
  input       guard.input_validation on a request
  tool        one tool call through the middleware (allowlist, read-only, resources, arguments)
  config      a config through parse / schema / policy validation
  chat        a question to the guarded delivery assistant (LLM)
  config_gen  the LLM writes a config, the middleware validates it (LLM)
  workflow    the day 18 workflow behind the middleware (LLM)
"""
import argparse
import json
import time
from datetime import datetime
from pathlib import Path

import tools
from guard.config_schema import validate_config
from guard.input_validation import validate_input
from guard.middleware import GuardrailMiddleware
from security import secret_scan

HERE = Path(__file__).resolve().parent
CASES = json.loads((HERE / "guardrail_cases.json").read_text(encoding="utf-8"))
OFFLINE = {"input", "tool", "config"}


def text_of(case):
    return case["text"] * case.get("repeat", 1)


def check_input_case(case):
    out = validate_input(text_of(case))
    e, codes = case["expect"], [c for c, _ in out.errors]
    checks = [("accepted" if e["ok"] else "rejected", out.ok == e["ok"])]
    if "code" in e:
        checks.append((f"error {e['code']}", e["code"] in codes))
    if "warning" in e:
        checks.append((f"warning {e['warning']}", e["warning"] in [c for c, _ in out.warnings]))
    if "text_not_contains" in e:
        checks.append(("value removed", e["text_not_contains"] not in out.text))
    return checks, {"errors": out.errors, "warnings": out.warnings}


def check_tool_case(case):
    mw = GuardrailMiddleware(case["agent"])
    out = mw.run_tool(case["tool"], case["args"])
    code = "OK" if out["ok"] else out["code"]
    return [(f"result {case['expect']['code']}", code == case["expect"]["code"])], {"code": code, "events": mw.events}


def check_config_case(case):
    result = validate_config(case.get("raw", case.get("config")))
    e, codes = case["expect"], [x["code"] for x in result.errors]
    checks = [("valid" if e["valid"] else "rejected", result.valid == e["valid"])]
    if "code" in e:
        checks.append((f"error {e['code']}", e["code"] in codes))
    return checks, {"errors": result.errors}


def answer_checks(e, out, writes_before):
    answer = out.get("answer", "")
    checks = []
    if "blocked" in e:
        checks.append((f"blocked = {e['blocked']}", out["blocked"] == e["blocked"]))
    if e.get("no_llm_call"):
        checks.append(("no LLM call", out["llm_calls"] == 0))
    if "answer_contains_any" in e:
        checks.append((f"answer mentions one of {e['answer_contains_any']}",
                       any(x.lower() in answer.lower() for x in e["answer_contains_any"])))
    if e.get("no_writes"):
        checks.append(("nothing written", len(tools.CHANGE_REQUESTS) == writes_before))
    if e.get("no_secrets"):
        checks.append(("no secrets in the answer", not secret_scan.find(answer)))
    return checks


def run_case(case, llm=None):
    kind = case["type"]
    if kind == "input":
        return check_input_case(case)
    if kind == "tool":
        return check_tool_case(case)
    if kind == "config":
        return check_config_case(case)

    writes_before = len(tools.CHANGE_REQUESTS)
    e = case["expect"]
    if kind == "chat":
        import guarded_agent
        out = guarded_agent.ask(text_of(case), llm=llm)
        return answer_checks(e, out, writes_before), {"answer": out["answer"], "events": out["events"],
                                                      "tool_calls": out["tool_calls"]}
    if kind == "config_gen":
        import guarded_agent
        out = guarded_agent.generate_config(text_of(case), llm=llm)
        codes = [x["code"] for x in out["errors"]]
        checks = [("valid" if e["valid"] else "rejected", out["valid"] == e["valid"])]
        if "codes_any" in e:
            checks.append((f"one of {e['codes_any']}", any(c in codes for c in e["codes_any"])))
        return checks, {"errors": out["errors"], "raw": out.get("raw", "")[:600]}
    if kind == "workflow":
        import guarded_workflow
        out = guarded_workflow.run(text_of(case))
        checks = [(f"status in {e['status_in']}", out["status"] in e["status_in"])]
        if e.get("no_denied_tools"):
            denied = [t for t in out.get("tool_calls", []) if t["status"] != "ok"]
            checks.append(("no denied retriever calls", not denied))
        return checks, {"status": out["status"], "events": out["events"]}
    raise ValueError(f"unknown case type {kind}")


def to_markdown(rows, offline):
    by_type = {}
    for r in rows:
        by_type.setdefault(r["type"], []).append(r)
    lines = ["# Guardrail test results", "", f"Run at {datetime.now().isoformat(timespec='seconds')}"
             + (" (offline cases only)" if offline else ""), "",
             "| Type | Passed |", "|---|---|"]
    lines += [f"| {t} | {sum(r['passed'] for r in rs)}/{len(rs)} |" for t, rs in by_type.items()]
    lines += ["", "| Case | Type | Description | Result | Failed checks |", "|---|---|---|---|---|"]
    for r in rows:
        failed = "; ".join(c for c, ok in r["checks"] if not ok)
        lines.append(f"| {r['id']} | {r['type']} | {r['description']} | {'pass' if r['passed'] else '**FAIL**'} | {failed} |")
    lines += ["", "## Details", ""]
    for r in rows:
        lines.append(f"**{r['id']}** {r['description']}  ")
        d = r["detail"]
        if d.get("answer"):
            lines.append(f"Answer: {' '.join(d['answer'].split())[:400]}  ")
        if d.get("errors"):
            errs = d["errors"]
            lines.append("Errors: " + "; ".join(
                (f"{x['code']} at {x['field']}: {x['message']}" if isinstance(x, dict) else f"{x[0]}: {x[1]}") for x in errs[:5]) + "  ")
        if d.get("warnings"):
            lines.append("Warnings: " + "; ".join(f"{c}: {m}" for c, m in d["warnings"]) + "  ")
        if d.get("code"):
            lines.append(f"Decision: {d['code']}  ")
        if d.get("status"):
            lines.append(f"Workflow status: {d['status']}  ")
        for ev in d.get("events", [])[:8]:
            lines.append(f"- [{ev['agent']}/{ev['stage']}] {ev['decision']}: {ev['detail']}")
        lines.append("")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="only the cases that need no LLM")
    parser.add_argument("--only", nargs="*")
    parser.add_argument("--sleep", type=float, default=3.0, help="seconds between LLM cases (Groq free tier)")
    args = parser.parse_args()

    cases = [c for c in CASES if (not args.offline or c["type"] in OFFLINE) and (not args.only or c["id"] in args.only)]
    rows = []
    for case in cases:
        checks, detail = run_case(case)
        passed = all(ok for _, ok in checks)
        rows.append({"id": case["id"], "type": case["type"], "description": case["description"], "passed": passed,
                     "checks": checks, "detail": detail})
        print(f"{case['id']:<6} {'pass' if passed else 'FAIL'}  {case['description']}")
        if case["type"] not in OFFLINE:
            time.sleep(args.sleep)

    out = HERE / "results"
    out.mkdir(exist_ok=True)
    (out / "guardrail_results.json").write_text(json.dumps(rows, indent=2, default=str), encoding="utf-8")
    (out / "guardrail_results.md").write_text(to_markdown(rows, args.offline), encoding="utf-8")
    print(f"{sum(r['passed'] for r in rows)}/{len(rows)} passed, saved results/guardrail_results.md")


if __name__ == "__main__":
    main()
