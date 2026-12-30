"""Step 10: is the running application ready for the live demo? Run it 15-30 minutes before presenting.

    python preflight.py                         # http://localhost:8000
    python preflight.py --base-url http://localhost:8081 --clean

Checks the server, the mode (Groq + vector search, not the offline stand-ins), the knowledge base and the MCP
tools, removes uploads left over from rehearsals (--clean) so the upload moment works, and runs the demo
scenario once: that loads the embedding model, starts the MCP server and shows how long each step takes, so
the first call in front of the audience is not the slow one. Writes results/preflight.md.
"""
import argparse
import time
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
DEMO = HERE / "demo"
OUT = HERE / "results"
SLOW_PROPOSAL_S = 30


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--clean", action="store_true", help="delete uploaded documents left from rehearsals")
    args = parser.parse_args()
    api = httpx.Client(base_url=args.base_url, timeout=180)
    rows = []

    def check(name, ok, detail, blocking=True):
        level = "OK" if ok else "NO-GO" if blocking else "WARN"
        rows.append((name, level, detail))
        print(f"{level:6} {name}: {detail}")

    try:
        r = api.get("/health")
        check("server", r.status_code == 200, f"{args.base_url} -> {r.status_code}")
    except httpx.HTTPError as e:
        check("server", False, f"not reachable ({type(e).__name__}); start it: uvicorn app.main:app --port 8000")
        return write(rows)

    ready = api.get("/ready").json().get("checks", {})
    check("LLM mode", ready.get("llm_mode") == "groq", f"{ready.get('llm_mode')} (offline mode shows rule-based answers)",
          blocking=False)
    check("retriever", ready.get("retriever") == "vector", f"{ready.get('retriever')}", blocking=False)
    check("knowledge base", ready.get("chunks", 0) > 0, f"{ready.get('documents')} documents, {ready.get('chunks')} chunks")

    r = api.get("/v1/tools")
    names = sorted(t["name"] for t in r.json().get("tools", [])) if r.status_code == 200 else []
    check("MCP tools", names == ["get_checklist", "search_documents"], f"{r.status_code} {names}")

    uploads = [d for d in api.get("/v1/documents").json() if d["origin"] == "upload"]
    if uploads and args.clean:
        for d in uploads:
            api.delete(f"/v1/documents/{d['document_id']}")
        check("leftover uploads", True, f"removed {[d['filename'] for d in uploads]}")
    else:
        check("leftover uploads", not uploads, f"{[d['filename'] for d in uploads] or 'none'}"
              + (" (run with --clean)" if uploads else ""), blocking=False)

    notes = (DEMO / "workshop_notes.txt").read_text(encoding="utf-8")
    start = time.perf_counter()
    r = api.post("/v1/proposals", json={"requirements": notes, "customer": "Preflight"},
                 headers={"X-Request-ID": "preflight-1"})
    seconds = time.perf_counter() - start
    if r.status_code != 200:
        check("demo proposal", False, f"{r.status_code} {r.text[:200]}")
        return write(rows)
    p = r.json()
    steps = ", ".join(f"{t['step']} {t['ms']} ms" for t in p["trace"])
    check("demo proposal", p["status"] in ("completed", "partial"), f"{p['status']} in {seconds:.1f}s ({steps})")
    check("proposal time", seconds < SLOW_PROPOSAL_S, f"{seconds:.1f}s (warm-up call; the next one is faster)",
          blocking=False)
    check("checklist", bool(p["checklist"]), f"{p['checklist']['project_type'] if p['checklist'] else 'none'}",
          blocking=False)
    cited = sum(1 for rec in p["recommendations"] if rec["references"])
    check("sources", cited == len(p["recommendations"]), f"{cited} of {len(p['recommendations'])} recommendations cite a source",
          blocking=False)
    if p["warnings"]:
        check("warnings", False, "; ".join(p["warnings"])[:300], blocking=False)

    first, follow = (DEMO / "questions.txt").read_text(encoding="utf-8").strip().splitlines()[:2]
    api.post("/v1/chat", json={"session_id": p["session_id"], "question": first})
    b = api.post("/v1/chat", json={"session_id": p["session_id"], "question": follow}).json()
    check("follow-up", b.get("answered_from_documents", False), f"searched for: {b.get('standalone_question')}",
          blocking=False)

    upload_q = (DEMO / "questions.txt").read_text(encoding="utf-8").strip().splitlines()[2]
    c = api.post("/v1/chat", json={"question": upload_q}).json()
    check("before upload", not c.get("answered_from_documents"),
          "not covered yet, good" if not c.get("answered_from_documents") else
          f"already answered from {[s['source'] for s in c['sources']]}: the upload moment won't show a change",
          blocking=False)
    return write(rows)


def write(rows):
    OUT.mkdir(exist_ok=True)
    nogo = [r for r in rows if r[1] == "NO-GO"]
    verdict = "NO-GO" if nogo else "GO" if all(r[1] == "OK" for r in rows) else "GO with warnings"
    lines = ["# Demo preflight", "", f"Run {time.strftime('%Y-%m-%d %H:%M')}. **{verdict}**", "",
             "| Check | Result | Detail |", "|---|---|---|"]
    lines += [f"| {n} | {lvl} | {d.replace('|', '/')} |" for n, lvl, d in rows]
    (OUT / "preflight.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n{verdict} - written to {OUT / 'preflight.md'}")
    return 1 if nogo else 0


if __name__ == "__main__":
    raise SystemExit(main())
