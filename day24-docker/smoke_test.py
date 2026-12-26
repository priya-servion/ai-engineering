"""Step 8: calls the running container's endpoints and checks the answers. Standard library only.

    python smoke_test.py                                   # dev container on http://localhost:8080
    python smoke_test.py http://localhost:8081 --name prod # production container
    python smoke_test.py --skip-llm                        # everything except the workflow run

Writes results/api_test_<name>.md.
"""
import argparse
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent / "results"
REQUEST = ("We need an internal HR assistant that answers employee questions from 200 policy PDFs. It must run "
           "on-prem because the documents include salary bands, and every answer must show which policy it comes "
           "from. Pilot with 50 employees in 6 weeks.")


def call(base, method, path, body=None, headers=None, timeout=240):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status, raw, hdrs = resp.status, resp.read(), resp.headers
    except urllib.error.HTTPError as e:
        status, raw, hdrs = e.code, e.read(), e.headers
    ms = (time.perf_counter() - start) * 1000
    try:
        payload = json.loads(raw)
    except ValueError:
        payload = raw.decode(errors="replace")
    return status, payload, hdrs, ms


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("base", nargs="?", default="http://localhost:8080")
    parser.add_argument("--name", default="dev")
    parser.add_argument("--skip-llm", action="store_true")
    args = parser.parse_args()
    base = args.base.rstrip("/")

    # (name, method, path, body, headers, check(status, payload, headers) -> bool)
    cases = [
        ("health", "GET", "/health", None, None, lambda s, p, h: s == 200 and p == {"status": "ok"}),
        ("ready", "GET", "/ready", None, None, lambda s, p, h: s == 200 and p["checks"]["knowledge_sections"] > 0),
        ("info shows no key", "GET", "/v1/info", None, None,
         lambda s, p, h: s == 200 and "groq_api_key_set" in p and "gsk_" not in json.dumps(p)),
        ("search", "POST", "/v1/search", {"query": "on-prem hosting", "top_k": 2}, None,
         lambda s, p, h: s == 200 and len(p["results"]) > 0),
        ("search: top_k too big -> 422", "POST", "/v1/search", {"query": "chunking", "top_k": 50}, None,
         lambda s, p, h: s == 422),
        ("request id is echoed", "GET", "/health", None, {"X-Request-ID": "smoke-test-1"},
         lambda s, p, h: h.get("X-Request-ID") == "smoke-test-1"),
        ("unknown path -> 404", "GET", "/v1/nothing-here", None, None, lambda s, p, h: s == 404),
        ("proposal: too short -> 422", "POST", "/v1/proposals", {"request": "build AI"}, None,
         lambda s, p, h: s == 422),
    ]
    if not args.skip_llm:
        cases.append(("proposal (runs the workflow)", "POST", "/v1/proposals", {"request": REQUEST}, None,
                      lambda s, p, h: s == 200 and p["status"] in ("completed", "partial")
                      and p["request_id"] in p["report"]))

    rows, details, failed = [], [], 0
    for name, method, path, body, headers, check in cases:
        try:
            status, payload, hdrs, ms = call(base, method, path, body, headers)
            ok = bool(check(status, payload, hdrs))
            rid = hdrs.get("X-Request-ID", "-")
        except Exception as e:  # noqa: BLE001 - connection refused etc. is a failed case
            status, payload, ms, ok, rid = "-", f"{type(e).__name__}: {e}", 0, False, "-"
        failed += not ok
        print(f"[{'ok' if ok else 'FAIL'}] {name}: {status} in {ms:.0f} ms")
        rows.append(f"| {name} | {method} {path} | {status} | {ms:.0f} | {rid} | {'PASS' if ok else 'FAIL'} |")
        shown = dict(payload) if isinstance(payload, dict) else payload
        if isinstance(shown, dict) and len(shown.get("report", "")) > 1500:
            shown["report"] = shown["report"][:1500] + "\n... (cut)"
        details += [f"### {name}", "", "```json", json.dumps(shown, indent=2)[:3000], "```", ""]

    OUT.mkdir(exist_ok=True)
    report = [f"# API test: {args.name} ({base})", "", f"Run: {time.strftime('%Y-%m-%d %H:%M')}", "",
              "| Case | Call | Status | ms | X-Request-ID | Result |", "|---|---|---|---|---|---|", *rows, "",
              f"{len(cases) - failed}/{len(cases)} passed", "", "## Responses", "", *details]
    (OUT / f"api_test_{args.name}.md").write_text("\n".join(report), encoding="utf-8")
    print(f"\n{len(cases) - failed}/{len(cases)} passed -> results/api_test_{args.name}.md")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
