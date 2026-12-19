# Day 19 - Tracing and observability with Langfuse

The day 18 workflow (supervisor -> requirement analysis -> knowledge retrieval -> solution design),
instrumented so every run can be followed step by step in Langfuse.

## What the video shows

A RAG support agent gives a confident, fluent and wrong answer. The final output alone doesn't say
which step failed. In the trace:

1. the retrieval relevance score on the trace is very low, so something broke upstream
2. the classify step was correct (rate limits)
3. the retrieve step's metadata shows the filter applied was "billing", and every document has a
   similarity near zero
4. the tool call used the same wrong category, so it fetched billing data
5. the answer step only got billing content, so the model stitched together a wrong answer

The cause was one wrong row in a routing table. No exception, no error log. After fixing it, the
same question routes correctly and the relevance and faithfulness scores are high.
His point: when an agent fans out into many steps, you debug it by reading the trace, not the output.

I rebuilt that situation as the `silent_failure` scenario (see below).

## Step 1 - Setup

Two options, both work with the same code (only the `.env` changes):

**Langfuse Cloud** (quickest): sign up at cloud.langfuse.com, create a project, Settings -> API keys.

**Self-hosted** (data stays on your machine):
```bash
git clone https://github.com/langfuse/langfuse.git
cd langfuse
docker compose up        # UI on http://localhost:3000, create a project and API keys there
```

Then in `.env`:
```
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_BASE_URL=https://cloud.langfuse.com     # or http://localhost:3000
```

`tracing.py` calls `get_client()`, which reads these variables. Without keys the client disables
itself and the workflow still runs, writing only the local log. Langfuse sends data in the background,
so `flush()` is called at the end of each run.

The sample requests are made up. For real customer data, self-host or check the data policy first.

## Step 2 / 3 - Traces and spans

One run = one trace. The tree for a normal run looks like this:

```
solution_workflow                      agent       (root: request in, status out, tags = scenario)
├── supervisor                         span        round 1, options, decision + reason
├── requirement_analyst                agent       attempt 1, timeout, output = spec
│   └── requirement_analyst.llm        generation  prompt, structured output, model, tokens, cost
├── supervisor                         span
├── knowledge_retriever                agent       output = references, coverage
│   ├── knowledge_search               retriever   query, filter -> sources + scores
│   └── ... one per query / requirement
├── supervisor                         span        (+ supervisor.llm generation when there was a real choice)
├── solution_designer                  agent
│   └── solution_designer.llm          generation
├── supervisor                         span        -> FINISH
└── scores: completed, retrieval_coverage, design_issues, fallbacks_used
```

How it's done (`tracing.py`):

| Concept | Langfuse SDK | Where |
|---|---|---|
| Trace | root observation + `propagate_attributes(trace_name, tags, metadata)` | `trace_run()` |
| Span per stage attempt | `start_as_current_observation(as_type="agent")` | `run_stage()` |
| LLM call | `as_type="generation"` with `model`, `model_parameters`, `usage_details`, `cost_details` | `ask()` |
| Tool / retrieval call | `as_type="retriever"` | `traced_search()` |
| Routing decision | span with options in, decision + reason out | `supervisor()` |
| Failure | `level="ERROR"` + `status_message` | `Step.error()` |
| Fallback | child span with `level="WARNING"` | `run_stage()` |
| Quality signal | `score_current_trace()` | `finalize()` |

One thing I had to fix: day 18 runs each stage in a worker thread for the timeout. Langfuse v3+ is
built on OpenTelemetry, and the current span lives in a context variable that does **not** follow
into a new thread. Without `contextvars.copy_context()` in `run_with_timeout`, every LLM call showed
up as its own trace instead of under its stage.

## Step 4 - Latency

Every observation has a start and end time, so the Langfuse trace view shows a timeline per step.
The same durations go into `logs/<time>_<scenario>.jsonl`, and `analyze_logs.py` turns them into:
time per run, avg / p95 / max per step, time share per stage, and the slowest step of each run.

## Step 5 - Tokens and cost

`ask()` uses `with_structured_output(..., include_raw=True)` so the raw message (with
`usage_metadata`) comes back next to the parsed object. Input / output tokens go into
`usage_details`, and `estimate_cost()` computes `cost_details` from the per-million prices in
`PRICES_PER_M`. I pass the cost myself because Langfuse may not have a price for the Groq model
names. If a call fails parsing, the tokens are still recorded before the error, because they were
paid for.

## Step 6 - Failure tracking

`run_samples.py` runs these scenarios, each tagged in Langfuse with its name:

| Scenario | What happens | How it looks in the trace |
|---|---|---|
| `happy_path`, `second_request` | normal runs | all green, 4 scores, baseline latency / tokens |
| `vague` | request too vague, stops after the analysis | short trace, status `needs_clarification` |
| `timeout` | design stage hangs, 5 s stage timeout | 2 `solution_designer` spans at ERROR "timeout", then `solution_designer.fallback` at WARNING |
| `llm_error` | analyst LLM call fails twice | 2 ERROR spans, rule-based fallback, rest of the run normal |
| `tool_error` | retrieval tool fails twice | ERROR spans on the retriever, design without references, `retrieval_coverage` = 0 |
| `silent_failure` | retriever uses a wrong document filter, no exception | everything "ok", status can even be `completed`, but `retrieval_coverage` is low and the `knowledge_search` spans show `document_filter: deployment_runbook` and low scores |

The `simulate` field that triggers these is demo-only (same as day 18).

`silent_failure` is the most interesting one and the reason scores matter: no error is raised, so an
alert on errors would never fire. Filtering traces by `retrieval_coverage < 0.5` finds it, and opening
a `knowledge_search` span shows the wrong filter in its input, exactly like the video.

## Step 7 - Dashboard analysis

What I look at in the Langfuse UI:

- **Traces list**: filter by tag (scenario) or by score (`completed = 0`, `retrieval_coverage < 0.5`),
  sort by latency or cost.
- **Trace detail**: the tree + timeline. Expand the slowest span, check the generation's prompt and
  token count, check ERROR / WARNING levels.
- **Dashboard**: latency and cost over time, by trace name and by observation (model) name.
- **Scores**: distribution of `retrieval_coverage` and `design_issues` across runs.

The numbers from my runs are in `sample_outputs/observability_report.md` (from the local logs), and
screenshots of the traces go in `screenshots/`.

## Performance optimisation recommendations

From how the workflow is built and what the traces measure:

1. **The design call has the biggest prompt.** It gets the full text of every reference. Sending
   only the top references per requirement, or shorter excerpts, cuts input tokens and latency.
   Check `solution_designer.llm` input tokens in the report before and after.
2. **Use a smaller model for the small jobs.** The analyst and the supervisor produce short
   structured outputs. A small model (e.g. `llama-3.1-8b-instant`) is much cheaper and faster for
   those, keeping the 70b model for the design step. Compare `.llm` steps per model in Langfuse.
3. **The supervisor LLM call is only worth it when there is a real choice.** It already only runs
   when there is more than one allowed move. `SUPERVISOR_MODE=rules` removes it fully; compare the
   two in the traces to see if its decisions differ from the rule's default.
4. **Retries should be cheap.** A failed design attempt costs a full prompt. On a validation
   failure, sending only the issues and the previous design (not all references again) would make
   the second attempt cheaper.
5. **Timeouts are long compared to normal stage time.** Once the report shows normal p95 per stage,
   the stage timeout can be set closer to it (e.g. 2x p95) so a hung call is detected sooner.
6. **Alert on scores, not only on errors.** `silent_failure` shows a broken run can look
   successful. A rule like "retrieval_coverage < 0.5" catches config bugs that never raise.
7. **Retrieval is cheap.** It's plain code, many fast spans, no tokens, so it's not where to optimise.
   Caching would only matter with a real vector store.

## Execution logs

`logs/*.jsonl` has one JSON line per step: name, type, status, start offset, duration, input /
output preview, tokens, cost, error, plus the scores. It's the same information as the trace, kept
locally so it can be shared and analysed without access to the Langfuse project.
