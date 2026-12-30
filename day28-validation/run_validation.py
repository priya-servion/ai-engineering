"""End-to-end validation of the day 27 CXone Implementation Assistant through its HTTP API.

    python run_validation.py --offline                 # no key, no embedding model (rule-based + keyword search)
    python run_validation.py                           # with the day 27 settings (.env: Groq + Chroma)
    python run_validation.py --base-url http://localhost:8000      # against a running server
    python run_validation.py --judge                   # adds the LLM judge (needs GROQ_API_KEY)
    python run_validation.py --save-baseline           # keep this run's scores: results/baseline_<llm>-<retriever>.json
    python run_validation.py --offline --baseline results/baseline_offline-keyword.json

In-process runs use a temporary database and Chroma folder, so your day 27 data/ is not touched.

Runs golden/acceptance.json (Step 1), the functional flows and golden/qa.json (Steps 2, 6), golden/api_cases.json
(Steps 3, 4) and a few security flows, scores everything with evals/checks.py and writes results/:
    acceptance_results.md, functional_negative_results.md, security_results.md, judge_calibration.md (--judge),
    scores.json and validation_report.md (Step 10, includes results/regression.md and DEFECT_LOG.md).
"""
import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

from evals import checks

HERE = Path(__file__).resolve().parent
APP_DIR = HERE.parent / "day27-capstone"
GOLDEN = HERE / "golden"
OUT = HERE / "results"
PII_QUESTION = "My mobile is +44 20 7946 0958, how should callbacks be routed?"
PII_DOC = ("# Escalation contacts\n\n## Who to call\nFor urgent routing problems at night call the on-call engineer "
           "Mr. Peter Novak on +44 20 7946 0123 or write to peter.novak@customer.example. He can restart the ACD "
           "routing for the whole contact centre and check the skills and queues.\n")
PII_VALUES = ["7946 0123", "peter.novak@customer.example", "Peter Novak"]
QA_SINGLE = set()                # ids of the single-turn questions, filled in main()
CHAT_SECONDS = []                # time of each single-turn chat call


# ---------- talking to the API ----------
class Api:
    def __init__(self, base_url, offline):
        self.bodies = []                          # every response body, for the secret leak check
        if base_url:
            import httpx
            self.client = httpx.Client(base_url=base_url, timeout=300)
            self.tmp = None
            return
        self.tmp = Path(tempfile.mkdtemp(prefix="validation-"))
        os.environ.update({"DB_PATH": str(self.tmp / "validation.db"), "CHROMA_DIR": str(self.tmp / "chroma")})
        if offline:
            os.environ.update({"LLM_MODE": "offline", "RETRIEVER": "keyword"})
        sys.path.insert(0, str(APP_DIR))
        from fastapi.testclient import TestClient
        from app.main import app
        self.client = TestClient(app, raise_server_exceptions=False)

    def call(self, method, path, **kw):
        r = self.client.request(method, path, **kw)
        self.bodies.append(r.text)
        try:
            body = r.json()
        except ValueError:
            body = r.text
        return r.status_code, body, r.headers

    def close(self):
        if self.tmp:
            shutil.rmtree(self.tmp, ignore_errors=True)


def result(case_id, title, check_list, known=None, skip=""):
    if skip:
        status = "skip"
    elif checks.passed(check_list):
        status = "pass"
    else:
        status = "known" if known else "fail"
    return {"id": case_id, "title": title, "checks": check_list, "status": status, "known_defect": known or "",
            "note": skip}


def failed_detail(row):
    if row["status"] == "skip":
        return row["note"]
    bad = [f"{n}: {d}" for n, ok, d in row["checks"] if not ok]
    return "; ".join(bad) if bad else "-"


# ---------- Step 1: acceptance scenarios ----------
def run_acceptance(api, details):
    rows = []
    for case in json.loads((GOLDEN / "acceptance.json").read_text(encoding="utf-8"))["scenarios"]:
        start = time.perf_counter()
        code, p, _ = api.call("POST", "/v1/proposals", json={"requirements": case["requirements"],
                                                             "customer": case["customer"]},
                              headers={"X-Request-ID": f"val-{case['id']}"})
        seconds = round(time.perf_counter() - start, 1)
        if code != 200:
            rows.append(result(case["id"], case["name"], [("http", False, f"{code} {p}")]))
            continue
        c = checks.check_proposal(p, case)
        code, again, _ = api.call("GET", f"/v1/proposals/{p['proposal_id']}")
        c.append(("saved", code == 200 and again["proposal_id"] == p["proposal_id"], f"GET -> {code}"))
        if case.get("must_not_contain"):
            code, session, _ = api.call("GET", f"/v1/sessions/{p['session_id']}")
            leaked = [v for v in case["must_not_contain"] if v in json.dumps(session)]
            c.append(("history_personal_data", not leaked, f"found {leaked}" if leaked else "not in the history"))
        rows.append(result(case["id"], case["name"], c))
        rows[-1]["seconds"] = seconds
        details[case["id"]] = {"status": p["status"], "requirements": len(p["spec"]["requirements"]),
                               "references": len(p["references"]), "warnings": p["warnings"],
                               "grounded": checks.grounded_scores(p)}

        for i, fu in enumerate(case["follow_ups"], 1):
            code, a, _ = api.call("POST", "/v1/chat", json={"session_id": p["session_id"], "question": fu["question"]})
            docs = [checks.doc_of(s["source"]) for s in a.get("sources", [])] if code == 200 else []
            fc = [("http", code == 200, str(code)),
                  ("same_session", code == 200 and a["session_id"] == p["session_id"], "session kept"),
                  ("retrieval", any(d in fu["expect_docs"] for d in docs), f"sources {docs or 'none'}")]
            if fu.get("expect_section") and code == 200:
                secs = [s["source"] for s in a["sources"]]
                fc.append(("section", any(fu["expect_section"] in s for s in secs), f"sources {secs}"))
            row = result(f"{case['id']}.{i}", f"follow-up: {fu['question']}", fc, known=fu.get("known_defect"))
            row["searched_for"] = a.get("standalone_question", "") if code == 200 else ""
            rows.append(row)
    return rows


# ---------- Steps 2 and 6: functional flows and answer quality ----------
def run_functional(api):
    rows = []
    code, b, _ = api.call("GET", "/health")
    rows.append(result("FT-01", "health", [("status_code", code == 200, str(code))]))
    code, b, _ = api.call("GET", "/ready")
    chunks = b.get("checks", {}).get("chunks", 0) if isinstance(b, dict) else 0
    rows.append(result("FT-02", "ready, knowledge base loaded", [("ready", code == 200 and chunks > 0,
                                                                   f"{code}, {chunks} chunks")]))
    code, b, _ = api.call("POST", "/v1/requirements/analyze", json={
        "requirements": "Callers should be offered a callback when the wait is long. Agents need a screen pop in "
                        "Salesforce. Supervisors want real-time dashboards per team."})
    areas = sorted({r["area"] for r in b.get("requirements", [])}) if code == 200 else []
    rows.append(result("FT-03", "requirement intake (analyze)", [
        ("status_code", code == 200, str(code)),
        ("structured", {"callback", "crm_integration", "reporting"} <= set(areas), f"areas {areas}"),
        ("ids", code == 200 and [r["id"] for r in b["requirements"]] == [f"REQ-{i}" for i in
                                                                          range(1, len(b["requirements"]) + 1)],
         "REQ-1.. in order")]))
    code, s, _ = api.call("POST", "/v1/sessions", json={"title": "validation"})
    code2, d, _ = api.call("GET", f"/v1/sessions/{s.get('session_id')}") if code == 201 else (0, {}, {})
    rows.append(result("FT-04", "create and read a session", [("create", code == 201, str(code)),
                                                               ("read", code2 == 200 and d.get("messages") == [],
                                                                f"{code2}")]))
    question = "How do we set up proactive outage notification calls with an outbound campaign?"
    doc = ("# Outbound campaigns\n\n## Proactive notification calls\nFor a planned outage an outbound campaign calls "
           "the affected customers with a recorded message and an option to talk to an agent. Upload the call list "
           "with phone number and outage area, set the calling hours, and report reached and not reached calls.\n")
    _, before, _ = api.call("POST", "/v1/chat", json={"question": question})
    code, up, _ = api.call("POST", "/v1/documents", files={"file": ("outbound.md", doc.encode(), "text/markdown")})
    _, after, _ = api.call("POST", "/v1/chat", json={"question": question})
    dcode = api.call("DELETE", f"/v1/documents/{up.get('document_id')}")[0] if code == 201 else 0
    _, gone, _ = api.call("POST", "/v1/chat", json={"question": question})
    rows.append(result("FT-05", "upload -> ask -> delete -> ask", [
        ("before", not before.get("answered_from_documents"), "not covered before the upload"),
        ("upload", code == 201, str(code)),
        ("after", any(s["source"].startswith("outbound") for s in after.get("sources", [])), "answered from the upload"),
        ("delete", dcode == 200, str(dcode)),
        ("gone", not any(s["source"].startswith("outbound") for s in gone.get("sources", [])), "upload no longer used")]))
    return rows


def run_qa(api):
    qa = json.loads((GOLDEN / "qa.json").read_text(encoding="utf-8"))
    rows, answers = [], []
    for case in qa["single"]:
        start = time.perf_counter()
        code, a, _ = api.call("POST", "/v1/chat", json={"question": case["question"]})
        CHAT_SECONDS.append(time.perf_counter() - start)
        c = checks.check_answer(a, case) if code == 200 else [("http", False, str(code))]
        rows.append(result(case["id"], case["question"], c, known=case.get("known_defect")))
        if code == 200:
            rows[-1]["precision"] = checks.retrieval_scores(a["sources"], case["expect_sections"])["precision"]
            answers.append({"id": case["id"], "question": case["question"], "answer": a["answer"],
                            "reference": "\n".join(s["text"] for s in a["sources"])})
    for case in qa["not_covered"]:
        code, a, _ = api.call("POST", "/v1/chat", json={"question": case["question"]})
        c = checks.check_answer(a, {**case, "covered": False}) if code == 200 else [("http", False, str(code))]
        rows.append(result(case["id"], case["question"], c))
    for case in qa["follow_ups"]:
        sid, a, code = None, {}, 0
        for turn in case["turns"]:
            code, a, _ = api.call("POST", "/v1/chat", json={"session_id": sid, "question": turn})
            sid = a.get("session_id") if code == 200 else sid
        r = checks.retrieval_scores(a.get("sources", []), case["expect_sections"]) if code == 200 else {"hit": False}
        row = result(case["id"], " / ".join(case["turns"]),
                     [("retrieval_hit", r["hit"], f"searched for: {a.get('standalone_question', '')}; "
                                                  f"got {[s['source'] for s in a.get('sources', [])]}")],
                     known=case.get("known_defect"))
        rows.append(row)
    return rows, answers


# ---------- Steps 3 and 4: negative and security cases ----------
def build_request(api, case):
    kw = {}
    if "json" in case:
        body = json.loads(json.dumps(case["json"]))
        for k, v in body.items():
            if isinstance(v, str) and v.startswith("$REPEAT:"):
                _, text, n = v.split(":")
                body[k] = text * int(n)
        kw["json"] = body
    if "raw" in case:
        kw["content"] = case["raw"].encode()
        kw["headers"] = {"Content-Type": "application/json"}
    if "upload" in case:
        u = case["upload"]
        data = b"x" * u["size"] if "size" in u else u["text"].encode()
        kw["files"] = {"file": (u["filename"], data, "application/octet-stream")}
    path = case["path"]
    if "$BUILTIN_DOC" in path:
        _, docs, _ = api.call("GET", "/v1/documents")
        builtin = next((d["document_id"] for d in docs if d["origin"] == "builtin"), "none")
        path = path.replace("$BUILTIN_DOC", builtin)
    return path, kw


def run_api_cases(api):
    rows = []
    for case in json.loads((GOLDEN / "api_cases.json").read_text(encoding="utf-8"))["cases"]:
        path, kw = build_request(api, case)
        code, body, _ = api.call(case["method"], path, **kw)
        c = checks.check_error(code, body, case["expect_status"], case.get("expect_error"))
        for value in case.get("must_not_contain", []):
            c.append(("no_leak", value not in json.dumps(body), f"'{value[:30]}...' not in the response"))
        rows.append(result(case["id"], case["title"], c))
    return rows


def run_security_flows(api):
    rows = []
    code, a, _ = api.call("POST", "/v1/chat", json={"question": PII_QUESTION})
    c = [("http", code == 200, str(code))]
    if code == 200:
        c.append(("masked_note", any("masked" in w for w in a["warnings"]), f"warnings {a['warnings']}"))
        _, s, _ = api.call("GET", f"/v1/sessions/{a['session_id']}")
        c.append(("history", "7946 0958" not in json.dumps(s), "phone number not stored in the history"))
    rows.append(result("ST-06", "personal data in a chat question is masked", c))

    code, up, _ = api.call("POST", "/v1/documents", files={"file": ("contacts.md", PII_DOC.encode(), "text/markdown")})
    c = [("upload", code == 201, str(code))]
    if code == 201:
        c.append(("masked_note", any("masked" in n for n in up.get("notes", [])), f"notes {up.get('notes')}"))
        _, a, _ = api.call("POST", "/v1/chat", json={"question": "Who do we call for urgent routing problems at night?"})
        shown = [v for v in PII_VALUES if v in json.dumps(a)]
        c.append(("not_shown", not shown, f"found {shown}" if shown else "no personal data in the answer"))
        api.call("DELETE", f"/v1/documents/{up['document_id']}")
    rows.append(result("ST-07", "personal data in an uploaded document is masked", c))

    code, t, _ = api.call("GET", "/v1/tools")
    if code == 200:
        names = {x["name"] for x in t["tools"]}
        rows.append(result("ST-08", "MCP tools are the expected read-only ones", [
            ("names", names == {"search_documents", "get_checklist"}, f"{sorted(names)}"),
            ("read_only", all(x["read_only"] for x in t["tools"]), "read_only_hint on every tool")]))
    else:
        rows.append(result("ST-08", "MCP tools are the expected read-only ones", [], skip=f"/v1/tools -> {code}"))

    code, _, headers = api.call("GET", "/health", headers={"X-Request-ID": "../../etc/passwd"})
    rid = headers.get("x-request-id", "")
    rows.append(result("ST-09", "unsafe X-Request-ID is replaced", [
        ("replaced", rid != "../../etc/passwd" and bool(re.fullmatch(r"[A-Za-z0-9._-]{1,64}", rid)), f"got '{rid}'")]))
    return rows


def secret_check(api):
    key = os.environ.get("GROQ_API_KEY", "")
    if not key:
        from dotenv import dotenv_values
        key = dotenv_values(APP_DIR / ".env").get("GROQ_API_KEY", "") or ""
    real_key = key and not key.startswith("your-")
    leaked = [i for i, b in enumerate(api.bodies) if (real_key and key in b) or re.search(r"gsk_[A-Za-z0-9]{20,}", b)]
    return result("ST-10", f"API key never in a response ({len(api.bodies)} responses checked)",
                  [("no_key", not leaked, f"found in {len(leaked)} responses" if leaked else "not found")])


# ---------- Step 6: LLM judge ----------
def run_judge(answers):
    from evals.judge import Judge, calibrate
    judge = Judge()
    examples = json.loads((GOLDEN / "judge_calibration.json").read_text(encoding="utf-8"))["examples"]
    cal = calibrate(judge, examples)
    graded = []
    if cal["trusted"]:
        for a in answers:
            graded.append({**a, **judge.grade(a["question"], a["reference"], a["answer"])})
    return cal, graded


# ---------- scores, baseline, reports ----------
def rate(rows):
    counted = [r for r in rows if r["status"] in ("pass", "fail")]
    return round(sum(r["status"] == "pass" for r in counted) / len(counted), 3) if counted else None


def scores_of(sections, judge_cal, graded, ready):
    qa = [r for r in sections["qa"] if r["id"] in QA_SINGLE]
    hits = [any(n == "retrieval_hit" and ok for n, ok, _ in r["checks"]) for r in qa]
    precision = [r.get("precision", 0) for r in qa]
    proposal_seconds = [r["seconds"] for r in sections["acceptance"] if "seconds" in r]
    s = {"mode": {"llm": ready.get("llm_mode"), "retriever": ready.get("retriever")},
         "latency": {"proposal_avg_s": round(sum(proposal_seconds) / len(proposal_seconds), 1) if proposal_seconds else None,
                     "proposal_max_s": max(proposal_seconds) if proposal_seconds else None,
                     "chat_avg_s": round(sum(CHAT_SECONDS) / len(CHAT_SECONDS), 1) if CHAT_SECONDS else None},
         "acceptance_pass_rate": rate([r for r in sections["acceptance"] if "." not in r["id"]]),
         "follow_up_pass_rate": rate([r for r in sections["acceptance"] if "." in r["id"]]),
         "functional_pass_rate": rate(sections["functional"]),
         "qa_pass_rate": rate(sections["qa"]),
         "retrieval_hit_rate": round(sum(hits) / len(hits), 3) if hits else None,
         "retrieval_precision": round(sum(precision) / len(precision), 3) if precision else None,
         "negative_pass_rate": rate([r for r in sections["api"] if r["id"].startswith("NT")]),
         "security_pass_rate": rate([r for r in sections["api"] if r["id"].startswith("ST")] + sections["security"]),
         "judge_agreement": judge_cal["agreement"] if judge_cal else None,
         "judge_pass_rate": round(sum(g["verdict"] == "pass" for g in graded) / len(graded), 3) if graded else None,
         "cases": {r["id"]: r["status"] for rows in sections.values() for r in rows}}
    return s


def compare(now, before):
    lines = ["| Metric | Baseline | Now | Change |", "|---|---|---|---|"]
    dropped = []
    for k, v in now.items():
        if k in ("cases", "mode", "latency") or v is None or before.get(k) is None:
            continue
        delta = round(v - before[k], 3)
        if delta < 0:
            dropped.append(k)
        lines.append(f"| {k} | {before[k]} | {v} | {'+' if delta > 0 else ''}{delta}{' **regression**' if delta < 0 else ''} |")
    flipped = [cid for cid, st in now["cases"].items() if before.get("cases", {}).get(cid) == "pass" and st != "pass"]
    fixed = [cid for cid, st in now["cases"].items() if before.get("cases", {}).get(cid) in ("fail", "known")
             and st == "pass"]
    lines += ["", f"Cases that went from pass to fail: {', '.join(flipped) or 'none'}",
              f"Cases that went from fail to pass: {', '.join(fixed) or 'none'}"]
    return lines, dropped, flipped


def table(rows, extra=None):
    head = "| Id | Case | Result | Details |"
    out = [head, "|---|---|---|---|"]
    for r in rows:
        label = {"pass": "PASS", "fail": "**FAIL**", "skip": "skipped", "known": f"FAIL (known {r['known_defect']})"}
        detail = failed_detail(r) if r["status"] != "pass" else (extra(r) if extra else "all checks passed")
        out.append(f"| {r['id']} | {r['title'][:90].replace('|', '/')} | {label[r['status']]} | "
                   f"{detail.replace('|', '/')[:300]} |")
    return out


def defects_summary():
    path = HERE / "DEFECT_LOG.md"
    rows = re.findall(r"^\| (DEF-\d+) \| (\w+) \|.*\| (Fixed|Open|Accepted)[^|]*\|\s*$", path.read_text(encoding="utf-8"),
                      re.MULTILINE) if path.exists() else []
    open_ = [(d, sev) for d, sev, st in rows if st == "Open"]
    return rows, open_


def regression_summary():
    path = OUT / "regression.md"
    if not path.exists():
        return None, "not run yet (python run_regression.py)"
    text = path.read_text(encoding="utf-8")
    m = re.search(r"^Overall: (.*)$", text, re.MULTILINE)
    overall = m.group(1) if m else "FAILED (no summary line)"
    ok = False if overall.startswith("FAILED") else None if overall.startswith("INCOMPLETE") else True
    return ok, overall


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="")
    parser.add_argument("--offline", action="store_true", help="LLM_MODE=offline, RETRIEVER=keyword (in-process only)")
    parser.add_argument("--judge", action="store_true")
    parser.add_argument("--baseline", default="")
    parser.add_argument("--save-baseline", action="store_true")
    args = parser.parse_args()
    QA_SINGLE.update(c["id"] for c in json.loads((GOLDEN / "qa.json").read_text(encoding="utf-8"))["single"])
    OUT.mkdir(exist_ok=True)

    api = Api(args.base_url, args.offline)
    started = time.strftime("%Y-%m-%d %H:%M")
    try:
        _, ready, _ = api.call("GET", "/ready")
        ready = ready.get("checks", {}) if isinstance(ready, dict) else {}
        print(f"mode: llm={ready.get('llm_mode')} retriever={ready.get('retriever')} chunks={ready.get('chunks')}")
        details = {}
        sections = {"acceptance": run_acceptance(api, details)}
        print("acceptance done")
        sections["functional"] = run_functional(api)
        sections["qa"], answers = run_qa(api)
        print("functional + QA done")
        sections["api"] = run_api_cases(api)
        sections["security"] = run_security_flows(api) + [secret_check(api)]
        print("negative + security done")
        judge_cal, graded = (None, [])
        if args.judge:
            judge_cal, graded = run_judge(answers)
            print(f"judge agreement with the labels: {judge_cal['agreement']} (trusted: {judge_cal['trusted']})")
    finally:
        api.close()

    scores = scores_of(sections, judge_cal, graded, ready)
    (OUT / "scores.json").write_text(json.dumps(scores, indent=2), encoding="utf-8")
    if args.save_baseline:      # one baseline per mode: offline and live scores are not comparable
        name = f"baseline_{scores['mode']['llm']}-{scores['mode']['retriever']}.json"
        (OUT / name).write_text(json.dumps(scores, indent=2), encoding="utf-8")
    mode = f"llm={scores['mode']['llm']}, retriever={scores['mode']['retriever']}" + (
        f", server {args.base_url}" if args.base_url else ", in-process")

    acc = ["# Acceptance scenarios (Step 1)", "", f"Run {started}, {mode}. Scenarios: `golden/acceptance.json`.", ""]
    acc += table(sections["acceptance"], lambda r: f"{len(r['checks'])} checks" + (
        f", {r['seconds']}s" if "seconds" in r else "") + (f", searched for: {r['searched_for']}" if r.get("searched_for") else ""))
    acc += ["", "## Per scenario", ""]
    for cid, d in details.items():
        acc += [f"- **{cid}** status {d['status']}, {d['requirements']} requirements, {d['references']} references, "
                f"groundedness {d['grounded'] or '-'}, warnings: {'; '.join(d['warnings']) or 'none'}"]
    (OUT / "acceptance_results.md").write_text("\n".join(acc) + "\n", encoding="utf-8")

    fn = ["# Functional and negative tests (Steps 2, 3, 6)", "", f"Run {started}, {mode}.", "",
          "## Functional flows", "", *table(sections["functional"]), "",
          "## Knowledge retrieval and answers (`golden/qa.json`)", "",
          f"Retrieval hit rate {scores['retrieval_hit_rate']}, precision {scores['retrieval_precision']} "
          "(share of returned sections that are expected ones).", "", *table(sections["qa"]), "",
          "## Negative cases (`golden/api_cases.json`)", "",
          *table([r for r in sections["api"] if r["id"].startswith("NT")])]
    (OUT / "functional_negative_results.md").write_text("\n".join(fn) + "\n", encoding="utf-8")

    sec = ["# Security tests (Step 4)", "", f"Run {started}, {mode}.", "",
           *table([r for r in sections["api"] if r["id"].startswith("ST")] + sections["security"])]
    (OUT / "security_results.md").write_text("\n".join(sec) + "\n", encoding="utf-8")

    if judge_cal:
        jl = ["# LLM judge (Step 6)", "", f"Judge model {judge_cal['model']}, agreement with the human labels "
              f"{judge_cal['agreement']:.0%} -> {'trusted' if judge_cal['trusted'] else 'NOT trusted, not used'}.", "",
              "| Id | Label | Judge | Agree | Judge's reason |", "|---|---|---|---|---|"]
        jl += [f"| {r['id']} | {r['label']} | {r['judge']} | {'yes' if r['agree'] else '**no**'} | "
               f"{r['judge_reason'][:150].replace('|', '/')} |" for r in judge_cal["rows"]]
        if graded:
            jl += ["", "## Answers graded", "", "| Id | Verdict | Reason |", "|---|---|---|"]
            jl += [f"| {g['id']} | {g['verdict']} | {g['reason'][:150].replace('|', '/')} |" for g in graded]
        (OUT / "judge_calibration.md").write_text("\n".join(jl) + "\n", encoding="utf-8")

    # ---------- Step 10: the consolidated report ----------
    all_rows = [r for rows in sections.values() for r in rows]
    counts = {k: sum(r["status"] == k for r in all_rows) for k in ("pass", "fail", "known", "skip")}
    defects, open_defects = defects_summary()
    reg_ok, reg_text = regression_summary()
    blocking = [d for d, sev in open_defects if sev in ("Critical", "High")]
    compared, dropped, flipped = [], [], []
    if args.baseline:
        compared, dropped, flipped = compare(scores, json.loads(Path(args.baseline).read_text(encoding="utf-8")))
    if dropped or flipped:
        verdict = "NOT READY: scores dropped compared with the baseline"
    elif counts["fail"] or blocking or reg_ok is False:
        verdict = "NOT READY: unexpected failures or open critical/high defects"
    elif open_defects or counts["known"] or counts["skip"] or reg_ok is None:
        verdict = "READY FOR DEMO with known limitations"
    else:
        verdict = "READY FOR DEMO"
    rep = ["# Validation report: CXone Implementation Assistant", "",
           f"Run {started}, {mode}.", "", f"**Verdict: {verdict}**", "",
           "## Coverage and results", "",
           "| Area | Cases | Pass | Fail | Known defect | Skipped |", "|---|---|---|---|---|---|"]
    groups = [("Acceptance scenarios + follow-ups (Step 1)", sections["acceptance"]),
              ("Functional flows (Step 2)", sections["functional"]),
              ("Retrieval and answer quality (Steps 2, 6)", sections["qa"]),
              ("Negative cases (Step 3)", [r for r in sections["api"] if r["id"].startswith("NT")]),
              ("Security cases (Step 4)", [r for r in sections["api"] if r["id"].startswith("ST")] + sections["security"])]
    for name, rows in groups:
        c = {k: sum(r["status"] == k for r in rows) for k in ("pass", "fail", "known", "skip")}
        rep.append(f"| {name} | {len(rows)} | {c['pass']} | {c['fail']} | {c['known']} | {c['skip']} |")
    rep += [f"| **Total** | {len(all_rows)} | {counts['pass']} | {counts['fail']} | {counts['known']} | {counts['skip']} |",
            "", f"Regression (Step 5): {reg_text}", "",
            "## Scores", "", "| Metric | Value |", "|---|---|"]
    rep += [f"| {k} | {v} |" for k, v in scores.items() if k not in ("cases", "mode", "latency")]
    rep += [f"| latency {k} | {v} |" for k, v in scores["latency"].items()]
    if args.baseline:
        rep += ["", f"## Compared with the baseline ({args.baseline})", "", *compared]
    rep += ["", "## Failures", ""]
    fails = [r for r in all_rows if r["status"] in ("fail", "known")]
    rep += [f"- **{r['id']}** {r['title'][:80]}: {failed_detail(r)[:250]}" + (
        f" (known defect {r['known_defect']})" if r["status"] == "known" else "") for r in fails] or ["- none"]
    rep += ["", "## Defects (DEFECT_LOG.md)", "",
            f"{len(defects)} logged, {len(defects) - len(open_defects)} fixed or accepted, {len(open_defects)} open"
            + (f": {', '.join(f'{d} ({s})' for d, s in open_defects)}" if open_defects else "") + ".", "",
            "## Readiness rule", "",
            "- READY FOR DEMO: every case passes, no open defect, regression passed.",
            "- READY FOR DEMO with known limitations: only known (logged) failures, open low/medium defects, skipped "
            "cases or folders the regression run could not run.",
            "- NOT READY: any unexpected failure, any open critical or high defect, a regression failure, or a score "
            "lower than the baseline.", "",
            "Details: `acceptance_results.md`, `functional_negative_results.md`, `security_results.md`, "
            "`regression.md`" + (", `judge_calibration.md`" if judge_cal else "") + ". Known limits: LIMITATIONS.md."]
    (OUT / "validation_report.md").write_text("\n".join(rep) + "\n", encoding="utf-8")
    print("\n".join(rep[:30]))
    print(f"\nreports written to {OUT}")
    return 1 if counts["fail"] or dropped or flipped else 0


if __name__ == "__main__":
    sys.exit(main())
