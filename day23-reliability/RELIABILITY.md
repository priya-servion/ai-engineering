# Reliability notes

What was added to the day 18 workflow, why, and what each kind of failure does now.

## The call path

Every LLM call of an agent goes through the same layers, from the outside in:

```
agent (requirement_analyst / solution_designer / supervisor)
  -> request id + agent name in the context (tracking.py)
  -> stage deadline (day 18 stage timeout, now known inside the call)
  -> main model:     rate limiter -> circuit breaker -> timeout 20s -> retry 1s, 2s, 4s -> schema check
  -> fallback model: circuit breaker -> timeout 20s -> 1 retry -> schema check   (llama-3.1-8b-instant)
  -> day 18 stage fallback: rule-based spec / template design
  -> run fails anyway: fixed message with the request id
```

The knowledge retriever's tool call (`knowledge_search.search`):

```
cache (10 min) -> circuit breaker -> timeout 5s -> retry 1s, 2s, 4s -> result check
  -> day 18 stage fallback: empty knowledge pack, the design continues without references
```

Day 18 files are not changed. `reliable_workflow.py` swaps `ask`, `run_with_timeout` and
`knowledge_search.search` for the duration of a run and puts them back afterwards (same approach as
day 22's `guarded_workflow.py`).

## Steps

| Step | Where | How |
|---|---|---|
| 1. Retries | `retry.py` | Up to 4 tries per call. Only temporary errors are retried (see below). |
| 2. Backoff | `RetryPolicy` | 1s, 2s, 4s (max 8s), +-10 % jitter so parallel requests don't retry at the same moment |
| 3. Timeouts | `timeouts.py` | 20s per LLM call, 5s per search, 45s per stage (day 18), 180s per run (day 18) |
| 4. Rate limits | `rate_limiter.py`, `retry.py` | Our side: token bucket at 25 requests/min. Provider side: a 429 waits at least `Retry-After`; if that is over 20s, or 429s don't stop, switch to the fallback model |
| 5. Request ids | `tracking.py` | `req-<8 hex>` per run, `req-...N` per call, in every log line and in the report |
| 6. Error handling | `errors.py` | Every exception gets a kind; callers get `ReliabilityError` (kind, op, attempts, reason, request id), users get a safe message |
| 7. Fallback | `reliable_workflow.py` | Fallback model, then day 18's rule-based spec / template design, then a fixed message |
| 8. Caching | `cache.py` | Knowledge search results, 10 minutes, 512 entries, only successful results |
| 9. Testing | `fault_injection.py`, `run_reliability_tests.py`, `tests/` | 13 scenarios, each with checks |

## What happens with each error

| Kind | Example | Retried? | Then |
|---|---|---|---|
| NETWORK | connection reset, refused | yes | fallback model / stage fallback |
| TIMEOUT | no answer in 20s, HTTP 408 | yes | same |
| SERVER | HTTP 500, 502, 503 | yes | same |
| RATE_LIMIT | HTTP 429, our limiter | yes, waits `Retry-After` | fallback model (Groq limits are per model) |
| INVALID_RESPONSE | wrong schema, Groq `tool_use_failed` | once | fallback model / stage fallback |
| AUTH | HTTP 401 / 403 | no | stage fallback, no model switch (same key) |
| BAD_REQUEST | other HTTP 4xx | no | fallback model / stage fallback |
| UNAVAILABLE | circuit open | no call at all | fallback model / stage fallback |
| UNKNOWN | a bug in our code | no | logged, stage fallback |

Retrying an error that will not go away only adds waiting, so AUTH, BAD_REQUEST and bugs fail at once.

## Decisions

- **Only one layer retries.** ChatGroq retries by itself (`max_retries`, day 18 used 1). With our retries
  on top that would be up to 8 HTTP calls per "attempt". The client here uses `max_retries=0`, so the
  numbers in the logs are the real number of calls.
- **Retries stop at the stage deadline.** Day 18's stage timeout stops waiting for a stage, but Python
  can't kill the thread, so without the deadline the abandoned thread would keep retrying (and spending
  quota) in the background. Now the retry loop knows when its stage ends and gives up in time.
- **Circuit breaker.** When the LLM is down, every call would spend 1 + 2 + 4 seconds before failing. After
  5 failures in a row the breaker opens and calls fail at once for 30s, then one trial call decides.
  429s don't open it: the service is up, it is asking us to slow down.
- **What is cached.** Only the knowledge search: read-only, same input gives the same output, and it is
  called many times per run (once per query and once per requirement). LLM answers are not cached: the
  request changes every time, and a cached design for a slightly different request would be wrong.
  Failures are never cached.
- **Fallback model.** On Groq the free-tier limits are per model, so when the 70B model is rate limited the
  8B model usually still answers. It is less accurate, so the report lists which model wrote each part.
- **Deterministic fallback.** Day 18's rule-based spec and template design already existed. They are what
  the user gets when both models fail; the report says so. If the run itself fails, the user gets a fixed
  message with the request id instead of an error.
- **Request ids in threads.** The timeout runs each call in a worker thread. Contextvars are not passed to a
  thread pool by default, so `timeouts.py` copies the context; without that the logs of every LLM call
  would have no request id.

## Failure scenarios

`python run_reliability_tests.py` (real model) or `--offline --fast` (rule-based stand-in, waits only
logged). Each scenario injects faults just before the real call, so the real retry / timeout / fallback
code runs.

| Scenario | Fault | Expected |
|---|---|---|
| baseline | none | no retries, no fallbacks |
| transient_network | analyst: 2x connection reset | 2 retries (~1s, ~2s), then ok |
| llm_timeout | analyst: hangs 8s, timeout 5s | 1 TIMEOUT, retry ok |
| rate_limit_retry_after | designer: 429, Retry-After 3 | waits 3s, not 1s |
| rate_limit_persistent | designer: 429 every time | 4 tries (1s, 2s, 4s), fallback model writes the design |
| retry_after_too_long | analyst: 429, Retry-After 60 | no wait, fallback model at once |
| invalid_response | designer: wrong format once | asked again, ok |
| auth_error | every LLM call: 401 | no retries, no model switch, rule-based spec + template design |
| tool_transient | search: timeout, then 503 | 2 retries, ok |
| tool_down | search: down | circuit opens, design without references |
| llm_down | both models: down | circuits open, rule-based spec + template design |
| workflow_crash | the run itself fails | fixed message with the request id |
| cache_repeat | same request twice | second run: every search from the cache |

## Observations

From building it and running the offline scenarios:

- **Retries multiply.** Day 18 already retries a whole stage once. With 4 tries per call and a fallback model
  with 2, a stage whose LLM is down would make up to 12 calls. The circuit breaker is what keeps
  `llm_down` short: after the 5th failure the rest fail at once.
- **429 is the error to plan for.** On the free tier the workflow makes 2-6 LLM calls per run. Running the
  13 scenarios back to back is where the limit shows up, which is why the runner waits 3s between scenarios
  and the limiter is set below Groq's limit.
- **Timeouts need two settings.** Our timeout decides when we stop waiting; the client's own `timeout`
  decides when the abandoned HTTP request actually ends. Both are set to the same value.
- **The cache helps repeated requests, not a single run.** In the offline runs a single request had no
  cache hits (every query and requirement is different); the same request a second time read all 8
  searches from the cache. Day 18's broader search on a retry also reuses the per-requirement searches.
- **Not covered:** the in-memory cache, limiter and breakers are per process. Several server instances
  would each have their own (a shared store like Redis would fix that). Retrying a write would need an
  idempotency key; every call here is read-only or an LLM call, so retrying is safe.

After the real run (`python run_reliability_tests.py`), compare `results/reliability_results.md` with the
table above; the times and the model that answered in `rate_limit_persistent` are the interesting part.
