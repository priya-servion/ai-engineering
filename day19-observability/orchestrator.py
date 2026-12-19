"""Integrated multi-agent workflow v1: a supervisor over three stage agents.

    Requirement Analysis -> Knowledge Retrieval -> Solution Design

Same supervisor pattern as supervisor_basics.py (the video), with what a real workflow needs on top:
  - routing:   rules decide which moves make sense right now; when there is more than one,
               the LLM supervisor picks (and can only pick from those). One option = no LLM call.
  - state:     one State dict shared by all agents (spec, knowledge, design, attempts, trace ...)
  - bounded:   max supervisor rounds, max attempts per stage, LangGraph recursion_limit as a last guard
  - timeouts:  per-stage timeout, total run budget, and a timeout on every LLM request
  - recovery:  failed stage -> supervisor sends it back (retry); after the last attempt -> fallback

Day 19: the same workflow, instrumented with Langfuse (see tracing.py):
  trace per run -> span per supervisor round and stage attempt -> generation per LLM call,
  retriever span per search, fallbacks as WARNING, failures as ERROR, scores at the end.

    python orchestrator.py "We need an HR assistant over 200 policy PDFs, on-prem, pilot in 6 weeks"
"""
import contextvars
import operator
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from typing import Annotated, TypedDict

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, StateGraph

import knowledge_search
from fallbacks import rule_based_spec, template_design
from schemas import KnowledgePack, Reference, RequirementSpec, RouteDecision, SolutionDesign
from tracing import estimate_cost, flush, observe_step, score_trace, trace_run

load_dotenv()

# ---------- limits ----------
MAX_ITERATIONS = int(os.getenv("MAX_ITERATIONS", "10"))      # supervisor rounds
MAX_ATTEMPTS = {"requirement_analyst": 2, "knowledge_retriever": 2, "solution_designer": 2}
STAGE_TIMEOUT_S = float(os.getenv("STAGE_TIMEOUT_S", "45"))  # one stage attempt
RUN_TIMEOUT_S = float(os.getenv("RUN_TIMEOUT_S", "180"))     # the whole run
LLM_TIMEOUT_S = 30                                           # one HTTP request to the LLM
COVERAGE_OK = 0.6        # below this the supervisor may ask for a broader search
MIN_MATCH_SCORE = 2      # keyword score for a requirement to count as covered
SUPERVISOR_MODE = os.getenv("SUPERVISOR_MODE", "llm")         # "llm" or "rules"
WORKERS = list(MAX_ATTEMPTS)


class State(TypedDict, total=False):
    request: str
    spec: RequirementSpec | None
    knowledge: KnowledgePack | None
    design: SolutionDesign | None
    design_issues: list[str]
    next: str
    iterations: int
    attempts: dict
    started_at: float
    stage_timeout_s: float
    simulate: dict            # demo only: {"solution_designer": "timeout"} or {"requirement_analyst": "error"}
    stop_reason: str
    trace: Annotated[list, operator.add]
    errors: Annotated[list, operator.add]
    fallbacks: Annotated[list, operator.add]
    llm_calls: Annotated[int, operator.add]
    status: str
    report: str


# ---------- LLM + timeout helpers ----------
_llm = None
_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="stage")


def get_llm():
    global _llm
    if _llm is None:
        if os.getenv("LLM_PROVIDER", "groq").lower() == "ollama":
            from langchain_ollama import ChatOllama
            _llm = ChatOllama(model=os.getenv("OLLAMA_MODEL", "llama3.2"), temperature=0)
        else:
            from langchain_groq import ChatGroq
            _llm = ChatGroq(model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"), temperature=0,
                            timeout=LLM_TIMEOUT_S, max_retries=1)
    return _llm


def ask(system, task, schema, name="llm_call"):
    """One structured LLM call, recorded as a Langfuse generation: prompt, output, model, tokens, cost."""
    llm = get_llm()
    model = getattr(llm, "model_name", None) or getattr(llm, "model", "unknown")
    messages = [{"role": "system", "content": system}, {"role": "user", "content": task}]
    with observe_step(name, as_type="generation", input=messages, model=model,
                      model_parameters={"temperature": 0}) as gen:
        out = llm.with_structured_output(schema, include_raw=True).invoke(
            [SystemMessage(system), HumanMessage(task)])
        usage = getattr(out["raw"], "usage_metadata", None) or {}
        tokens = {"input": usage.get("input_tokens", 0), "output": usage.get("output_tokens", 0)}
        cost = estimate_cost(model, tokens["input"], tokens["output"])
        if out["parsed"] is None:
            # tokens were spent anyway, so record them before failing
            gen.update(usage=tokens, cost=cost)
            raise ValueError(f"answer did not match {schema.__name__}: {out['parsing_error']}")
        gen.update(output=out["parsed"].model_dump(), usage=tokens, cost=cost)
        return out["parsed"]


def run_with_timeout(fn, seconds):
    """Wait at most `seconds` for fn(). Python can't kill a running thread, so on timeout we just
    stop waiting for it; the LLM client's own timeout makes sure the thread ends soon after."""
    ctx = contextvars.copy_context()   # carry the current Langfuse span into the worker thread
    future = _executor.submit(ctx.run, fn)
    try:
        return future.result(timeout=seconds)
    except FutureTimeout:
        future.cancel()
        raise TimeoutError(f"no result after {seconds:.0f}s") from None


def remaining(state):
    return RUN_TIMEOUT_S - (time.time() - state["started_at"])


def words(text):
    return set(re.findall(r"[a-z0-9-]{4,}", text.lower()))


def run_stage(state, stage, body, fallback):
    """Runs one attempt of a stage with a timeout. On failure it records the error, and if that was
    the last allowed attempt it runs the fallback so the workflow can still finish."""
    attempts = dict(state.get("attempts", {}))
    attempts[stage] = attempts.get(stage, 0) + 1
    n = attempts[stage]
    timeout = max(1.0, min(state.get("stage_timeout_s", STAGE_TIMEOUT_S), remaining(state)))
    simulated = state.get("simulate", {}).get(stage)

    def work():
        if simulated == "error":
            raise RuntimeError(f"simulated failure in {stage}")
        if simulated == "timeout":
            time.sleep(timeout + 1)  # hang longer than the timeout
            raise RuntimeError("simulated hang ended")  # nobody is waiting any more, don't call the LLM
        return body(n)

    with observe_step(stage, as_type="agent", input={"attempt": n},
                      metadata={"attempt": n, "timeout_s": round(timeout, 1), "simulated": simulated}) as step:
        start = time.perf_counter()
        try:
            update = run_with_timeout(work, timeout)
            trace = [f"{stage} attempt {n}: ok in {time.perf_counter() - start:.1f}s"]
            errors, fallbacks = [], []
            step.update(output=stage_output(update))
        except Exception as e:  # noqa: BLE001 - any failure of a stage is handled the same way
            kind = "timeout" if isinstance(e, TimeoutError) else type(e).__name__
            print(f"  ! {stage} attempt {n} failed: {kind}: {e}")
            step.error(e, kind=kind)
            update = {}
            trace = [f"{stage} attempt {n}: FAILED ({kind})"]
            errors = [f"{stage} attempt {n}: {kind}: {str(e)[:200]}"]
            fallbacks = []
            if n >= MAX_ATTEMPTS[stage]:
                with observe_step(f"{stage}.fallback", metadata={"after_attempts": n}) as fb:
                    update = fallback()
                    note = update.pop("_fallback_note")
                    fb.warning(f"fallback used: {note}")
                    fb.update(output=stage_output(update))
                fallbacks = [f"{stage}: {note}"]
                trace.append(f"{stage}: fallback used")
    update.update({"attempts": attempts, "trace": trace, "errors": errors, "fallbacks": fallbacks})
    return update


def stage_output(update):
    """What a stage produced, in a form Langfuse can show."""
    out = {}
    for key in ("spec", "knowledge", "design", "design_issues"):
        if key in update:
            value = update[key]
            out[key] = value.model_dump() if hasattr(value, "model_dump") else value
    return out


# ---------- Stage 1: Requirement Analysis ----------
ANALYST_PROMPT = (
    "You are the Requirement Analyst. Turn the customer request into a structured specification. "
    "Only write down what the request says, split it into objectives, functional requirements and constraints, "
    "and list open questions instead of guessing. Mark clarity 'unclear' only if there is no concrete requirement "
    "at all. Write 3-5 short keyword search queries for the internal delivery documents."
)


def requirement_analyst(state: State):
    print("[Requirement Analyst]")

    def body(attempt):
        spec = ask(ANALYST_PROMPT, f"Customer request:\n{state['request']}", RequirementSpec,
                   name="requirement_analyst.llm")
        print(f"  -> {len(spec.functional_requirements)} requirements, {len(spec.constraints)} constraints, "
              f"clarity={spec.clarity}")
        return {"spec": spec, "llm_calls": 1}

    def fallback():
        return {"spec": rule_based_spec(state["request"]), "_fallback_note": "rule-based specification"}

    return run_stage(state, "requirement_analyst", body, fallback)


# ---------- Stage 2: Knowledge Retrieval (no LLM) ----------
def traced_search(query, top_k, document=None):
    """One search over the documents, as a retriever span (query in, sources + scores out)."""
    with observe_step("knowledge_search", as_type="retriever",
                      input={"query": query, "top_k": top_k, "document_filter": document}) as step:
        hits = knowledge_search.search(query, top_k=top_k, document=document)
        step.update(output=[{"source": h["source"], "score": h["score"]} for h in hits],
                    metadata={"hits": len(hits), "top_score": hits[0]["score"] if hits else 0})
        return hits


def knowledge_retriever(state: State):
    spec = state["spec"]
    print("[Knowledge Retriever]")
    # demo of a silent bug (like the video): a wrong filter, no exception, just bad results
    doc_filter = "deployment_runbook" if state.get("simulate", {}).get("knowledge_retriever") == "wrong_filter" else None

    def body(attempt):
        items = spec.functional_requirements + spec.constraints
        # first attempt: the analyst's queries. Retry: also search every requirement on its own, more hits each
        queries = list(spec.search_queries) if attempt == 1 else list(dict.fromkeys(spec.search_queries + items))
        top_k = 2 if attempt == 1 else 3

        refs, by_source = [], {}

        def add(hit):
            if hit["source"] not in by_source:
                ref = Reference(id=f"R{len(refs) + 1}", source=hit["source"], text=hit["text"], score=hit["score"])
                refs.append(ref)
                by_source[hit["source"]] = ref

        for q in queries:
            for hit in traced_search(q, top_k, doc_filter):
                add(hit)
        covered, uncovered = [], []
        for item in items:
            best = traced_search(item, 1, doc_filter)
            if best and best[0]["score"] >= MIN_MATCH_SCORE:
                covered.append(item)
                add(best[0])
            else:
                uncovered.append(item)

        pack = KnowledgePack(queries=queries, references=refs, covered=covered, uncovered=uncovered,
                             coverage=round(len(covered) / max(1, len(items)), 2))
        print(f"  -> {len(refs)} references, coverage {pack.coverage:.0%}, uncovered: {uncovered}")
        return {"knowledge": pack}

    def fallback():
        items = spec.functional_requirements + spec.constraints
        return {"knowledge": KnowledgePack(queries=[], references=[], covered=[], uncovered=items, coverage=0.0),
                "_fallback_note": "no references, design continues without them"}

    return run_stage(state, "knowledge_retriever", body, fallback)


# ---------- Stage 3: Solution Design ----------
DESIGNER_PROMPT = (
    "You are the Solution Designer. Propose an implementation for the specification using the references. "
    "Write one recommendation per functional requirement and per constraint. Cite reference ids (R1, R2 ...) "
    "that support each recommendation, and only ids from the list. If no reference fits, leave references empty "
    "and say it needs design work. Keep the architecture description short and concrete."
)


def validate_design(design, spec, knowledge):
    ids = {r.id for r in knowledge.references} if knowledge else set()
    issues = []
    if not design.recommendations:
        issues.append("no recommendations")
    for rec in design.recommendations:
        for ref in rec.references:
            if ref not in ids:
                issues.append(f"'{rec.requirement}' cites unknown reference {ref}")
    for req in spec.functional_requirements:
        req_words = words(req)
        if not req_words:
            continue
        addressed = any(len(req_words & words(r.requirement + " " + r.recommendation)) >= max(1, len(req_words) // 2)
                        for r in design.recommendations)
        if not addressed:
            issues.append(f"requirement not addressed: {req}")
    return issues


def solution_designer(state: State):
    spec, knowledge = state["spec"], state.get("knowledge")
    print("[Solution Designer]" + (" (revising)" if state.get("design_issues") else ""))

    def body(attempt):
        refs = "\n".join(f"[{r.id}] {r.source}: {r.text}" for r in knowledge.references) if knowledge else ""
        task = (f"Specification:\n{spec.model_dump_json(indent=2)}\n\n"
                f"References:\n{refs or 'none'}\n\n"
                f"Not covered by the documents: {knowledge.uncovered if knowledge else 'everything'}")
        if state.get("design_issues"):
            task += "\n\nYour previous design was rejected for these issues, fix them:\n- " + \
                    "\n- ".join(state["design_issues"])
        design = ask(DESIGNER_PROMPT, task, SolutionDesign, name="solution_designer.llm")
        issues = validate_design(design, spec, knowledge)
        print(f"  -> {len(design.recommendations)} recommendations, {len(issues)} issues")
        return {"design": design, "design_issues": issues, "llm_calls": 1}

    def fallback():
        return {"design": template_design(spec, knowledge), "design_issues": [],
                "_fallback_note": "template design from the references"}

    return run_stage(state, "solution_designer", body, fallback)


# ---------- Supervisor ----------
SUPERVISOR_PROMPT = (
    "You are the supervisor of a solution design workflow with three agents: requirement_analyst, "
    "knowledge_retriever and solution_designer. Look at the current state and pick the next step from the "
    "allowed options only. Prefer finishing when the result is good enough, and don't repeat work without a reason."
)

MOVE_HELP = {
    "requirement_analyst": "analyse the request into a specification",
    "knowledge_retriever": "search the delivery documents (a repeat search is broader)",
    "solution_designer": "write or revise the solution design",
    "FINISH": "stop and write the final report",
}


def allowed_moves(state):
    """Returns (allowed moves, default move, reason). The rules here are the guard rails:
    whatever the LLM supervisor says, it can only choose from this list."""
    att = state.get("attempts", {})

    def left(stage):
        return att.get(stage, 0) < MAX_ATTEMPTS[stage]

    if state.get("iterations", 0) >= MAX_ITERATIONS:
        return ["FINISH"], "FINISH", f"iteration limit ({MAX_ITERATIONS}) reached"
    if remaining(state) <= 0:
        return ["FINISH"], "FINISH", f"run time budget ({RUN_TIMEOUT_S:.0f}s) used up"

    spec = state.get("spec")
    if spec is None:
        if att.get("requirement_analyst"):
            return ["requirement_analyst"], "requirement_analyst", "analysis failed, retrying"
        return ["requirement_analyst"], "requirement_analyst", "no specification yet"
    if spec.clarity == "unclear" or not spec.functional_requirements:
        return ["FINISH"], "FINISH", "request too vague to design, need answers from the customer first"

    knowledge = state.get("knowledge")
    if knowledge is None:
        return ["knowledge_retriever"], "knowledge_retriever", "specification ready, references needed"

    design = state.get("design")
    if design is None:
        if knowledge.coverage < COVERAGE_OK and left("knowledge_retriever") and att.get("solution_designer", 0) == 0:
            return (["knowledge_retriever", "solution_designer"], "knowledge_retriever",
                    f"coverage only {knowledge.coverage:.0%}, a broader search may help")
        if att.get("solution_designer"):
            return ["solution_designer"], "solution_designer", "design failed, retrying"
        return ["solution_designer"], "solution_designer", "knowledge ready, design next"

    issues = state.get("design_issues", [])
    if any(f.startswith("solution_designer") for f in state.get("fallbacks", [])):
        return ["FINISH"], "FINISH", "design stage failed on every attempt, template fallback used"
    if not issues:
        return ["FINISH"], "FINISH", "design passed validation"
    moves, default, reason = ["FINISH"], "FINISH", f"design still has {len(issues)} issue(s), no attempts left"
    if left("solution_designer"):
        moves.insert(0, "solution_designer")
        default, reason = "solution_designer", f"design has {len(issues)} issue(s)"
    if left("knowledge_retriever") and any(i.startswith("requirement not addressed") for i in issues):
        moves.append("knowledge_retriever")
    return moves, default, reason


def supervisor_view(state, moves):
    spec, knowledge, design = state.get("spec"), state.get("knowledge"), state.get("design")
    spec_text = f"{len(spec.functional_requirements)} requirements, {len(spec.constraints)} constraints" if spec else "missing"
    lines = [f"Request: {state['request']}", f"Specification: {spec_text}"]
    if knowledge:
        lines.append(f"Knowledge: {len(knowledge.references)} references, coverage {knowledge.coverage:.0%}, "
                     f"uncovered: {knowledge.uncovered}")
    if design:
        lines.append(f"Design: {len(design.recommendations)} recommendations, issues: {state.get('design_issues')}")
    lines.append(f"Attempts used: {state.get('attempts', {})} (max {MAX_ATTEMPTS})")
    lines.append(f"Time left: {remaining(state):.0f}s, rounds left: {MAX_ITERATIONS - state.get('iterations', 0)}")
    lines.append("Allowed next steps:")
    lines += [f"- {m}: {MOVE_HELP[m]}" for m in moves]
    return "\n".join(lines)


def supervisor(state: State):
    round_no = state.get("iterations", 0) + 1
    moves, choice, reason = allowed_moves(state)
    how, llm_calls = "rule", 0

    with observe_step("supervisor", input={"round": round_no, "options": moves},
                      metadata={"round": round_no}) as step:
        if len(moves) > 1 and SUPERVISOR_MODE == "llm":
            try:
                decision = run_with_timeout(
                    lambda: ask(SUPERVISOR_PROMPT, supervisor_view(state, moves), RouteDecision, name="supervisor.llm"),
                    LLM_TIMEOUT_S)
                llm_calls = 1
                if decision.next in moves:
                    choice, reason, how = decision.next, decision.reason, "llm"
                else:
                    reason += f" (LLM picked '{decision.next}', not allowed, used the rule)"
                    step.warning(f"LLM picked '{decision.next}', not in {moves}")
            except Exception as e:  # noqa: BLE001 - a broken supervisor call falls back to the rule
                reason += f" (LLM supervisor failed: {type(e).__name__}, used the rule)"
                step.warning(f"LLM supervisor failed: {type(e).__name__}")
        step.update(output={"next": choice, "reason": reason, "decided_by": how})

    line = f"supervisor #{round_no} [{how}] options={moves} -> {choice}: {reason}"
    print(line)
    update = {"next": choice, "iterations": round_no, "trace": [line], "llm_calls": llm_calls}
    if choice == "FINISH":
        update["stop_reason"] = reason
    return update


def route(state: State):
    return "finalize" if state["next"] == "FINISH" else state["next"]


# ---------- final output ----------
def finalize(state: State):
    spec, design = state.get("spec"), state.get("design")
    stop = state.get("stop_reason", "")
    if spec is None:
        status = "failed"
    elif spec.clarity == "unclear" or not spec.functional_requirements:
        status = "needs_clarification"
    elif design is None or state.get("fallbacks") or state.get("design_issues") or "limit" in stop or "budget" in stop:
        status = "partial"
    else:
        status = "completed"
    print(f"[finalize] status={status}")

    # scores on the trace: these are what you filter and chart in the Langfuse dashboard
    knowledge = state.get("knowledge")
    score_trace("completed", 1.0 if status == "completed" else 0.0, comment=status)
    score_trace("retrieval_coverage", knowledge.coverage if knowledge else 0.0,
                comment=f"uncovered: {knowledge.uncovered}" if knowledge and knowledge.uncovered else None)
    score_trace("design_issues", float(len(state.get("design_issues", []))))
    score_trace("fallbacks_used", float(len(state.get("fallbacks", []))))
    return {"status": status, "report": render_report(state, status)}


def render_report(state, status):
    spec, knowledge, design = state.get("spec"), state.get("knowledge"), state.get("design")
    seconds = time.time() - state["started_at"]
    out = [f"# Solution proposal: {status.upper()}", "", f"**Request:** {state['request']}", "",
           f"**Stopped because:** {state.get('stop_reason', '-')}", ""]

    if spec:
        out += ["## 1. Requirements", "", spec.summary, ""]
        if spec.objectives:
            out += ["**Objectives**", *[f"- {o}" for o in spec.objectives], ""]
        out += ["**Functional requirements**", *bullets(spec.functional_requirements), "",
                "**Constraints**", *bullets(spec.constraints), ""]

    if design:
        out += ["## 2. Proposed solution", "", design.architecture, "",
                "| Requirement | Recommendation | References |", "|---|---|---|"]
        out += [f"| {_cell(r.requirement)} | {_cell(r.recommendation)} | {', '.join(r.references) or '-'} |"
                for r in design.recommendations]
        if design.risks:
            out += ["", "**Risks**", *[f"- {r}" for r in design.risks]]
        if design.next_steps:
            out += ["", "**Next steps**", *[f"- {s}" for s in design.next_steps]]
        if state.get("design_issues"):
            out += ["", "**Open validation issues**", *[f"- {i}" for i in state["design_issues"]]]
        out.append("")

    if knowledge:
        cited = {ref for r in design.recommendations for ref in r.references} if design else set()
        out += ["## 3. Supporting references", "",
                f"Coverage: {knowledge.coverage:.0%} of requirements and constraints matched the documents.", ""]
        out += bullets([f"**{r.id}**{' (cited)' if r.id in cited else ''} `{r.source}`: {r.text[:160]}"
                        for r in knowledge.references], empty="none found")
        if knowledge.uncovered:
            out += ["", "Not covered by the documents:", *[f"- {u}" for u in knowledge.uncovered]]
        out.append("")

    if spec and spec.open_questions:
        out += ["## 4. Open questions for the customer", "", *[f"- {q}" for q in spec.open_questions], ""]

    out += ["## Execution", "",
            f"- supervisor rounds: {state.get('iterations', 0)} / {MAX_ITERATIONS}",
            f"- stage attempts: {state.get('attempts', {})}",
            f"- LLM calls: {state.get('llm_calls', 0)}",
            f"- time: {seconds:.1f}s (budget {RUN_TIMEOUT_S:.0f}s)",
            f"- fallbacks: {', '.join(state.get('fallbacks', [])) or 'none'}",
            "", "**Trace**", "", "```", *state.get("trace", []), "```"]
    if state.get("errors"):
        out += ["", "**Errors**", *[f"- {e}" for e in state["errors"]]]
    return "\n".join(out) + "\n"


def bullets(items, empty="none"):
    return [f"- {i}" for i in items] or [f"- {empty}"]


def _cell(text):
    return str(text).replace("|", "/").replace("\n", " ")


# ---------- graph ----------
def build_graph():
    graph = StateGraph(State)
    graph.add_node("supervisor", supervisor)
    graph.add_node("requirement_analyst", requirement_analyst)
    graph.add_node("knowledge_retriever", knowledge_retriever)
    graph.add_node("solution_designer", solution_designer)
    graph.add_node("finalize", finalize)

    graph.set_entry_point("supervisor")
    graph.add_conditional_edges("supervisor", route, {**{w: w for w in WORKERS}, "finalize": "finalize"})
    for w in WORKERS:
        graph.add_edge(w, "supervisor")    # workers always report back to the supervisor
    graph.add_edge("finalize", END)
    return graph.compile()


def run(request, simulate=None, stage_timeout_s=None, run_name="adhoc", tags=None):
    initial = {"request": request, "iterations": 0, "attempts": {}, "started_at": time.time(),
               "simulate": simulate or {}, "trace": [], "errors": [], "fallbacks": [], "llm_calls": 0}
    if stage_timeout_s:
        initial["stage_timeout_s"] = stage_timeout_s
    # every round is supervisor + worker (2 steps), plus finalize; the supervisor stops long before this
    config = {"recursion_limit": 2 * MAX_ITERATIONS + 5}

    with trace_run(run_name, request, tags=tags) as (root, info):
        try:
            result = build_graph().invoke(initial, config)
        except GraphRecursionError:
            # should not happen because the supervisor counts rounds, but never loop forever
            state = {**initial, "stop_reason": "LangGraph recursion limit hit"}
            result = {**state, "status": "failed", "report": render_report(state, "failed")}

        root.update(output={"status": result["status"], "stop_reason": result.get("stop_reason")},
                    metadata={"status": result["status"], "supervisor_rounds": result.get("iterations"), "llm_calls": result.get("llm_calls"),
                              "fallbacks": result.get("fallbacks"), "errors": len(result.get("errors", []))})
        if result["status"] == "failed":
            root.error(result.get("stop_reason", "failed"), kind="failed")
        elif result["status"] != "completed":
            root.warning(f"status {result['status']}: {result.get('stop_reason')}")
    flush()
    result["trace_info"] = info
    return result


if __name__ == "__main__":
    text = " ".join(sys.argv[1:]) or ("We need an internal HR assistant that answers questions from 200 policy PDFs. "
                                      "It must run on-prem because of salary data, and show the source of each answer. "
                                      "Pilot in 6 weeks.")
    result = run(text)
    print()
    print(result["report"])
    print("local log:", result["trace_info"]["log_file"])
    print("Langfuse trace:", result["trace_info"]["trace_url"] or "(Langfuse keys not set, only the local log)")
