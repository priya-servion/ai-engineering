# Day 18 - Integrated multi-agent workflow v1

## Supervisor pattern (from the video)

A supervisor agent coordinates specialised workers. At every step it decides which worker
goes next or whether the task is finished; workers always report back to the supervisor.
`supervisor_basics.py` is the video's version step by step:

| Video step | Code |
|---|---|
| Worker roles = system prompts (researcher, analyst, writer) | `WORKERS` dict |
| State with `messages`, `next`, `iterations` | `State` TypedDict, `messages` uses an `operator.add` reducer |
| Supervisor: decision prompt listing the workers, answer = worker name or FINISH | `supervisor()`, JSON response `{"next": ...}` |
| Workers: system message (role) + user message (the conversation) | `make_worker()` |
| `StateGraph`, `add_node` for supervisor and workers | bottom of the file |
| Conditional edge supervisor -> workers / END, edge worker -> supervisor | `add_conditional_edges`, `add_edge` |
| Entry point = supervisor, compile, invoke | `set_entry_point("supervisor")`, `app.invoke(...)` |
| Example question: vector database or Postgres + pgvector for a 50-person startup | `__main__` |

The video uses the OpenAI client with gpt-4o-mini. I use the same `OpenAI` client pointed at
Groq's OpenAI-compatible endpoint. I also added a `MAX_ITERATIONS` check, since the video's
version has no limit if the supervisor never says FINISH.

## The integrated workflow (`orchestrator.py`)

```mermaid
flowchart TD
    S([start]) --> SUP{Supervisor<br/>rules + LLM}
    SUP -- no spec --> A[Stage 1<br/>Requirement Analyst]
    SUP -- spec ready --> K[Stage 2<br/>Knowledge Retriever]
    SUP -- low coverage: broader search --> K
    SUP -- knowledge ready / issues to fix --> D[Stage 3<br/>Solution Designer]
    A --> SUP
    K --> SUP
    D --> SUP
    SUP -- done / vague / limit / budget --> F[Finalize<br/>report + references]
    F --> E([end])
    K <-.-> DOCS[(knowledge/docs)]
```

`sample_outputs/workflow_graph.md` has the diagram LangGraph generates from the compiled graph
(written by `run_samples.py`).

### The three stages

| Stage | Agent | Uses LLM | Writes to state | Fallback after the last failed attempt |
|---|---|---|---|---|
| 1 | Requirement Analyst | yes | `spec`: objectives, functional requirements, constraints, search queries, clarity, open questions | rule-based spec (split the request into clauses, keyword rules for constraints) |
| 2 | Knowledge Retriever | no | `knowledge`: references R1..Rn with `document#section`, covered / uncovered requirements, coverage % | empty knowledge pack, design continues without references |
| 3 | Solution Designer | yes | `design`: architecture, one recommendation per requirement with reference ids, risks, next steps; `design_issues` from validation | template design: closest matching reference for each requirement |

After every design the code validates it: every cited reference id must exist, and every
functional requirement must be addressed. Failed checks go into `design_issues`, which the
supervisor sees and the designer gets as feedback on the next attempt.

### Shared state

One `State` dict that every node reads and writes:

| Field | Written by | Used for |
|---|---|---|
| `request` | caller | all stages |
| `spec`, `knowledge`, `design`, `design_issues` | the stages | the next stage, routing, the report |
| `next`, `iterations`, `stop_reason` | supervisor | routing, bounded loop |
| `attempts` (per stage) | `run_stage` | bounded retries, routing |
| `started_at`, `stage_timeout_s` | caller | timeouts |
| `trace`, `errors`, `fallbacks`, `llm_calls` | everyone (reducer `operator.add`, append only) | report, debugging |
| `status`, `report` | finalize | final output |

### Routing

The supervisor works in two steps:

1. `allowed_moves(state)`: rules decide which moves make sense now (and a default).
2. If there is more than one option, the LLM supervisor picks one and gives a reason. If it picks
   something not on the list, or the call fails or times out, the default is used. With only one
   option there is no LLM call at all.

| Situation | Allowed moves | Default |
|---|---|---|
| no spec yet (or analysis failed and attempts are left) | requirement_analyst | requirement_analyst |
| spec is `unclear` / has no functional requirements | FINISH | FINISH -> status `needs_clarification` |
| spec, no knowledge | knowledge_retriever | knowledge_retriever |
| knowledge coverage < 60%, retriever attempt left, no design yet | knowledge_retriever, solution_designer | knowledge_retriever (broader search) |
| knowledge ready, no design | solution_designer | solution_designer |
| design with issues, designer attempt left | solution_designer, FINISH (+ knowledge_retriever if a requirement is not addressed) | solution_designer |
| design valid, or no attempts left, or fallback used | FINISH | FINISH |
| iteration limit or run budget reached | FINISH | FINISH -> status `partial` |

`SUPERVISOR_MODE=rules` switches the LLM off and always takes the default, which is useful to
compare and to save tokens.

### Bounded loops

| Limit | Value | Where |
|---|---|---|
| Supervisor rounds | `MAX_ITERATIONS` = 10 | `allowed_moves` returns only FINISH after that |
| Attempts per stage | 2 each | `MAX_ATTEMPTS`, `run_stage` |
| Repeated search | 1 extra, broader (also searches every requirement on its own, more hits) | retriever attempt 2 |
| Design revisions | 1 (second attempt gets the validation issues as feedback) | designer attempt 2 |
| LangGraph `recursion_limit` | 2 x 10 + 5 = 25 steps | `run()`, last safety net if my counting had a bug |

So the worst case is a handful of LLM calls, and a run always ends.

### Timeouts

| Timeout | Value | What happens |
|---|---|---|
| LLM request | 30 s, 1 client retry | `ChatGroq(timeout=..., max_retries=1)` |
| One stage attempt | 45 s (`STAGE_TIMEOUT_S`) | `run_with_timeout`: the stage counts as failed, supervisor retries it or the fallback is used |
| Whole run | 180 s (`RUN_TIMEOUT_S`) | stage timeouts shrink to the time left; the supervisor finishes with what it has, status `partial` |
| Supervisor LLM decision | 30 s | the rule's default move is used |

Python can't kill a running thread, so on a stage timeout the workflow just stops waiting. The
LLM client timeout makes sure the abandoned call ends soon after.

### Error handling and recovery

1. A stage raises an error or times out -> recorded in `errors` and `trace`, nothing crashes.
2. The supervisor sees the stage still has no result and sends it back (retry).
3. After the last attempt `run_stage` runs the stage's fallback and records it in `fallbacks`.
4. The final status is honest: `completed` only if no fallback was used, the design passed
   validation and no limit was hit. Otherwise `partial`, `needs_clarification` or `failed`.

### Consolidated output

`finalize` writes one markdown report: status and why it stopped, requirements, proposed solution
(table of recommendations with reference ids), risks, next steps, open validation issues,
supporting references (cited ones marked), what the documents don't cover, open questions for
the customer, and the execution details (rounds, attempts, LLM calls, time, fallbacks, full trace,
errors).

## Sample runs

`run_samples.py` runs five scenarios:

| Scenario | Path it shows |
|---|---|
| `happy_path` | analyse -> retrieve -> design -> finish |
| `vague` | supervisor stops after the analysis, status `needs_clarification` |
| `low_coverage` | the documents don't cover voice / telephony, so a broader search is offered before design |
| `timeout` | design stage hangs twice (5 s stage timeout for the demo), template fallback, status `partial` |
| `llm_error` | analyst fails twice, rule-based spec, the rest of the workflow still runs |

The two failure scenarios use the `simulate` field in the state. It is demo-only, so the
error paths can be shown without waiting for a real outage.

Results: `sample_outputs/summary.md` and one file per scenario.

## Observations

- The video's supervisor is fully LLM-driven: it can call the same worker again and again, or
  never finish. Putting rules around it (allowed moves + limits) kept the flexibility where it
  matters and removed the risk.
- Most routing steps have only one sensible option, so the LLM supervisor is only asked when there
  is a real choice. That saves calls and makes runs more repeatable.
- Keeping retrieval as plain code (no LLM) made it fast and easy to measure (coverage), and that
  number became a routing signal.
- Validation after the design step was the most useful part: it turned "looks fine" into concrete
  issues the designer can fix.
- Compared with day 17 (a fixed analyst -> researcher -> reviewer chain), the supervisor version
  can skip, repeat or stop stages based on the state, but it needs the limits to be safe.
