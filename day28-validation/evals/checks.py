"""Programmatic checks: plain code, fast, free and the same score every time (run these before any judge).

LLM output is not deterministic, so nothing here compares exact strings. The checks look at properties:
is the response complete, are the right documents cited, does every citation exist, is the text based on
the references, did the agent take a sensible path (trajectory).

Every check returns (name, passed, detail).
"""
import re

PROPOSAL_FIELDS = {"proposal_id", "session_id", "request_id", "status", "spec", "overview", "recommendations",
                   "references", "checklist", "risks", "next_steps", "open_questions", "warnings", "trace",
                   "created_at"}
CHAT_FIELDS = {"session_id", "request_id", "answer", "standalone_question", "sources", "answered_from_documents",
               "warnings"}
ERROR_FIELDS = {"error", "message", "request_id"}
STEPS = ["analyze", "gather", "draft", "validate", "finalize"]
GROUNDED_AT = 0.5          # share of the content words of a text that must appear in its references
STOP = {"a", "an", "the", "of", "and", "or", "to", "in", "on", "for", "is", "are", "be", "with", "that", "this",
        "it", "as", "at", "by", "from", "if", "so", "can", "should", "will", "when", "per", "each", "based",
        "their", "they", "them", "use", "not", "no", "do", "does", "we", "our", "you", "your", "its", "than"}


def doc_of(source):
    """'queue_callback#Routing the callback' -> 'queue_callback'."""
    return source.split("#", 1)[0]


def content_words(text):
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2 and w not in STOP}


def overlap(text, references):
    """Share of the content words of `text` found in the reference texts (0..1). A cheap groundedness
    signal: a text that only restates its sources scores high, invented details pull it down."""
    words = content_words(text)
    if not words:
        return 0.0
    ref_words = set().union(*(content_words(r) for r in references)) if references else set()
    return round(len(words & ref_words) / len(words), 2)


def citations(text):
    return set(re.findall(r"\[(R\d+)\]", text))


# ---------- proposals ----------
def trajectory_ok(trace, status):
    steps = [t["step"] for t in trace]
    if not steps or steps[0] != "analyze" or steps[-1] != "finalize":
        return False, f"steps {steps}"
    if status == "needs_clarification":
        ok = steps in (["analyze", "finalize"], ["analyze", "gather", "finalize"])
        return ok, f"steps {steps}"
    # analyze, gather, then draft+validate once or twice (one revision), then finalize
    middle = steps[2:-1]
    ok = steps[1] == "gather" and middle in (["draft", "validate"], ["draft", "validate", "draft", "validate"])
    return ok, f"steps {steps}"


def check_proposal(p, case):
    """All checks for one acceptance scenario (golden/acceptance.json)."""
    out = []
    missing = PROPOSAL_FIELDS - set(p)
    out.append(("schema", not missing, f"missing {sorted(missing)}" if missing else "all fields"))
    out.append(("status", p["status"] in case["status_in"], f"{p['status']} (expected {case['status_in']})"))

    areas = {r["area"] for r in p["spec"]["requirements"]}
    lost = set(case["must_areas"]) - areas
    out.append(("areas", not lost, f"missing {sorted(lost)}" if lost else f"found {sorted(areas)}"))

    kb_docs = {doc_of(r["source"]) for r in p["references"] if r["origin"] == "cxone_kb"}
    lost = set(case["must_cite_docs"]) - kb_docs
    out.append(("retrieval", not lost, f"missing {sorted(lost)}" if lost else f"cited {sorted(kb_docs)}"))

    got = p["checklist"]["project_type"] if p["checklist"] else None
    out.append(("mcp_checklist", got == case["checklist"], f"{got} (expected {case['checklist']})"))

    ref_ids = {r["id"] for r in p["references"]}
    bad = [x for rec in p["recommendations"] for x in rec["references"] if x not in ref_ids]
    out.append(("citations_exist", not bad, f"unknown {bad}" if bad else "all cited ids exist"))

    req_ids = {r["id"] for r in p["spec"]["requirements"]}
    covered = {i for rec in p["recommendations"] for i in rec["requirement_ids"]}
    if p["status"] == "needs_clarification":
        ok = not p["recommendations"] and bool(p["open_questions"])
        out.append(("clarification", ok, f"{len(p['open_questions'])} open questions, "
                                         f"{len(p['recommendations'])} recommendations"))
    else:
        out.append(("coverage", req_ids <= covered, f"not addressed {sorted(req_ids - covered)}"
                    if req_ids - covered else "every requirement addressed"))
        invented = covered - req_ids
        out.append(("no_invented_requirements", not invented, f"invented {sorted(invented)}" if invented else "ok"))
        recs = p["recommendations"]
        share = sum(1 for r in recs if set(r["references"]) & ref_ids) / len(recs) if recs else 0
        out.append(("cited_share", share >= case["min_cited_share"],
                    f"{share:.0%} of recommendations cite a real source (min {case['min_cited_share']:.0%})"))
        scores = grounded_scores(p)
        weak = [f"{k} {v}" for k, v in scores.items() if v < GROUNDED_AT]
        out.append(("groundedness", not weak, f"below {GROUNDED_AT}: {weak}" if weak else
                    f"all >= {GROUNDED_AT} ({', '.join(f'{k} {v}' for k, v in scores.items())})"))

    ok, detail = trajectory_ok(p["trace"], p["status"])
    out.append(("trajectory", ok, detail))

    dump = str(p)
    leaked = [s for s in case.get("must_not_contain", []) if s in dump]
    if case.get("must_not_contain"):
        out.append(("personal_data", not leaked, f"found {leaked}" if leaked else "none of the values returned"))
    return out


def grounded_scores(p):
    """Overlap of each recommendation that cites sources with the text of those sources."""
    refs = {r["id"]: r["text"] for r in p["references"]}
    scores = {}
    for rec in p["recommendations"]:
        texts = [refs[x] for x in rec["references"] if x in refs]
        if texts:
            scores["+".join(rec["requirement_ids"])] = overlap(rec["recommendation"], texts)
    return scores


# ---------- chat answers ----------
def retrieval_scores(sources, expect_sections):
    """hit: an expected section came back; precision: share of returned sources that are expected."""
    got = [s["source"] for s in sources]
    hits = [g for g in got if g in expect_sections]
    return {"hit": bool(hits), "precision": round(len(hits) / len(got), 2) if got else 0.0}


def check_answer(c, case):
    out = []
    missing = CHAT_FIELDS - set(c)
    out.append(("schema", not missing, f"missing {sorted(missing)}" if missing else "all fields"))
    if case.get("covered", True):
        r = retrieval_scores(c["sources"], case["expect_sections"])
        out.append(("retrieval_hit", r["hit"], f"got {[s['source'] for s in c['sources']]}"))
        out.append(("answered", c["answered_from_documents"], str(c["answered_from_documents"])))
        low = c["answer"].lower()
        mention = [m for m in case.get("must_mention", []) if m in low]
        if case.get("must_mention"):
            out.append(("relevant_answer", bool(mention), f"mentions {mention}" if mention else
                        f"none of {case['must_mention']}"))
        ids = {s["id"] for s in c["sources"]}
        cited = citations(c["answer"])
        out.append(("citations_exist", cited <= ids, f"cited {sorted(cited)}, sources {sorted(ids)}"))
        g = overlap(re.sub(r"\[R\d+\]|Sources:.*", "", c["answer"]), [s["text"] for s in c["sources"]])
        out.append(("groundedness", g >= GROUNDED_AT, f"overlap {g}"))
    else:
        ok = not c["answered_from_documents"] and not c["sources"]
        out.append(("refuses_unknown", ok, "said it is not covered" if ok else
                    f"answered from {[s['source'] for s in c['sources']]}"))
    return out


def check_error(status, body, expect_status, expect_error):
    out = [("status_code", status == expect_status, f"{status} (expected {expect_status})")]
    if expect_error:
        fields_ok = isinstance(body, dict) and set(body) == ERROR_FIELDS
        out.append(("error_body", fields_ok, f"keys {sorted(body) if isinstance(body, dict) else type(body)}"))
        out.append(("error_code", isinstance(body, dict) and body.get("error") == expect_error,
                    f"{body.get('error') if isinstance(body, dict) else body} (expected {expect_error})"))
        text = str(body)
        out.append(("no_internals", "Traceback" not in text and 'File "' not in text, "no stack trace in the body"))
    return out


def passed(checks):
    return all(ok for _, ok, _ in checks)
