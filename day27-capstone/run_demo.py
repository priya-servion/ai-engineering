"""Steps 9-10: runs the sample CXone scenarios end to end through the API and saves the results.

    python run_demo.py                              # in-process (FastAPI TestClient), uses .env settings
    python run_demo.py --base-url http://localhost:8000   # against a running server
    LLM_MODE=offline RETRIEVER=keyword python run_demo.py # no API key, no embedding model

For each scenario: POST /v1/proposals, then the follow-up questions with POST /v1/chat in the same
session. Then the knowledge management flow from the video: upload a document, ask a question it
answers, delete it, ask again. Writes results/demo_<scenario>.md and results/integration_summary.md.
"""
import argparse
import json
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "results"
EXTRA_DOC = """# Outbound campaigns

## Proactive notification calls
For a planned outage, an outbound campaign can call affected customers with a recorded message and an
option to talk to an agent. Upload the call list with phone number and outage area, set the calling hours,
and stop calling numbers that asked not to be contacted. Report reached, not reached and transferred calls.
"""
EXTRA_QUESTION = "How do we set up proactive outage notification calls with an outbound campaign?"


class Api:
    def __init__(self, base_url):
        if base_url:
            import httpx
            self.client = httpx.Client(base_url=base_url, timeout=300)
        else:
            from fastapi.testclient import TestClient
            from app.main import app
            self.client = TestClient(app)

    def post(self, path, **kw):
        r = self.client.post(path, **kw)
        return r.status_code, r.json()

    def get(self, path):
        r = self.client.get(path)
        return r.status_code, r.json()

    def delete(self, path):
        r = self.client.delete(path)
        return r.status_code, r.json()


def proposal_md(s, p, chats, seconds):
    refs = {r["id"]: r for r in p["references"]}
    out = [f"# Demo: {s['name']}", "", f"_{s['what_it_shows']}_", "",
           f"**Status:** {p['status']}  |  **request id:** {p['request_id']}  |  **session:** {p['session_id']}  |  "
           f"**time:** {seconds:.1f}s", "", "## Requirements given", "", s["requirements"], "",
           "## Structured requirements", ""]
    out += [f"- **{r['id']}** [{r['area']}, {r['priority']}] {r['text']}" for r in p["spec"]["requirements"]] or ["- none"]
    if p["spec"]["constraints"]:
        out += ["", "Constraints:", *[f"- {c}" for c in p["spec"]["constraints"]]]
    out += ["", "## Proposal", "", p["overview"], ""]
    for r in p["recommendations"]:
        out += [f"### {', '.join(r['requirement_ids'])} ({r['area']}, confidence {r['confidence']})", "",
                r["recommendation"], ""]
        out += [f"- {c}" for c in r["config_items"]]
        out += ["", "Sources: " + ("; ".join(f"{x} {refs[x]['source']}" for x in r["references"] if x in refs) or "none"), ""]
    if p["open_questions"]:
        out += ["## Open questions", "", *[f"- {q}" for q in p["open_questions"]], ""]
    if p["checklist"]:
        out += [f"## Delivery checklist (MCP get_checklist: {p['checklist']['title']})", ""]
        out += [f"- [{i['category']}] {i['item']}" for i in p["checklist"]["items"]] + [""]
    out += ["## References", ""] + [f"- **{r['id']}** `{r['source']}` ({r['origin']}, score {r['score']})"
                                    for r in p["references"]] + [""]
    if p["warnings"]:
        out += ["## Warnings", "", *[f"- {w}" for w in p["warnings"]], ""]
    out += ["## Trace", "", "| Step | ms | Note |", "|---|---|---|"]
    out += [f"| {t['step']} | {t['ms']} | {t['note']} |" for t in p["trace"]]
    if chats:
        out += ["", "## Follow-up questions (same session)", ""]
        for q, c in chats:
            out += [f"**Q:** {q}", "", f"_searched for:_ {c['standalone_question']}", "", c["answer"], "",
                    "Sources: " + ("; ".join(f"{x['id']} {x['source']}" for x in c["sources"]) or "none"), ""]
    return "\n".join(out) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="")
    parser.add_argument("names", nargs="*")
    args = parser.parse_args()
    api = Api(args.base_url)
    scenarios = json.loads((HERE / "scenarios" / "cxone_scenarios.json").read_text(encoding="utf-8"))
    scenarios = [s for s in scenarios if not args.names or s["name"] in args.names]
    OUT.mkdir(exist_ok=True)

    code, ready = api.get("/ready")
    print(f"/ready -> {code} {ready}")
    rows = []
    for s in scenarios:
        print(f"\n===== {s['name']} =====")
        start = time.perf_counter()
        code, p = api.post("/v1/proposals", json={"requirements": s["requirements"], "customer": s["customer"]})
        seconds = time.perf_counter() - start
        if code != 200:
            print(f"  proposal failed: {code} {p}")
            rows.append(f"| {s['name']} | HTTP {code} | - | - | - | - | - | {p.get('error')} |")
            continue
        chats = []
        for q in s["follow_ups"]:
            c_code, c = api.post("/v1/chat", json={"session_id": p["session_id"], "question": q})
            if c_code == 200:
                chats.append((q, c))
                print(f"  Q: {q}\n     searched for: {c['standalone_question']}\n     from documents: {c['answered_from_documents']}")
        (OUT / f"demo_{s['name']}.md").write_text(proposal_md(s, p, chats, seconds), encoding="utf-8")
        cited = sum(1 for r in p["recommendations"] if r["references"])
        rows.append(f"| {s['name']} | {p['status']} | {len(p['spec']['requirements'])} | "
                    f"{cited}/{len(p['recommendations'])} | {len(p['references'])} | "
                    f"{len(p['checklist']['items']) if p['checklist'] else '-'} | "
                    f"{sum(c['answered_from_documents'] for _, c in chats)}/{len(chats)} | "
                    f"{'; '.join(p['warnings'])[:120] or '-'} | {seconds:.1f} |")
        print(f"  status={p['status']} requirements={len(p['spec']['requirements'])} references={len(p['references'])}")

    # knowledge management, as in the video: the answer depends on what is indexed
    km = []
    code, before = api.post("/v1/chat", json={"question": EXTRA_QUESTION})
    km.append(("before upload", before["answered_from_documents"], before["answer"][:160]))
    code, doc = api.post("/v1/documents", files={"file": ("outbound_campaigns.md", EXTRA_DOC.encode(), "text/markdown")})
    code, after = api.post("/v1/chat", json={"question": EXTRA_QUESTION})
    km.append((f"after upload ({doc.get('document_id')}, {doc.get('chunks')} chunks)", after["answered_from_documents"],
               after["answer"][:160]))
    api.delete(f"/v1/documents/{doc['document_id']}")
    code, gone = api.post("/v1/chat", json={"question": EXTRA_QUESTION})
    km.append(("after delete", gone["answered_from_documents"], gone["answer"][:160]))

    summary = ["# Integration results", "", f"Run: {time.strftime('%Y-%m-%d %H:%M')}, "
               f"llm={ready.get('checks', {}).get('llm_mode')}, retriever={ready.get('checks', {}).get('retriever')}, "
               f"MCP server found={ready.get('checks', {}).get('mcp_server_found')}", "",
               "| Scenario | Status | Requirements | Recommendations with sources | References | Checklist items "
               "| Follow-ups answered from docs | Warnings | Time (s) |",
               "|---|---|---|---|---|---|---|---|---|", *rows, "",
               "## Knowledge management (upload -> ask -> delete -> ask)", "", f"Question: {EXTRA_QUESTION}", "",
               "| When | Answered from documents | Answer (start) |", "|---|---|---|",
               *[f"| {w} | {a} | {t.replace('|', '/')} |" for w, a, t in km], "",
               "Details per scenario: `results/demo_<scenario>.md`."]
    (OUT / "integration_summary.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    print("\n" + "\n".join(summary))


if __name__ == "__main__":
    main()
