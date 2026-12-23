# Day 23 - Reliability

The day 18 multi-agent workflow (supervisor -> requirement analyst -> knowledge retriever -> solution
designer) made resilient: retries with exponential backoff, timeouts, rate-limit handling, request ids,
structured errors, fallbacks, caching, and tests that simulate failures.

| File | What it does |
|---|---|
| `video_tool_retry.py` | The video's example in Python: `ToolRetryMiddleware` on a flaky weather tool, plus `ModelRetryMiddleware` and `ModelFallbackMiddleware` |
| `reliability/errors.py` | Step 6: error kinds (NETWORK, TIMEOUT, RATE_LIMIT, ...), which ones are retried, safe messages |
| `reliability/retry.py` | Steps 1, 2, 4: retry policy, backoff 1s / 2s / 4s with jitter, Retry-After, stage deadline |
| `reliability/timeouts.py` | Step 3: time limit per call, keeps the request id in the worker thread |
| `reliability/rate_limiter.py` | Step 4: token bucket so we stay under the provider's requests per minute |
| `reliability/circuit_breaker.py` | Stops calling a service that keeps failing, tries again after 30s |
| `reliability/cache.py` | Step 8: TTL + LRU cache for the read-only knowledge search |
| `reliability/tracking.py` | Step 5: request ids, JSONL logs in `logs/` |
| `reliability/fault_injection.py` | Step 9: planned failures (network, timeout, 429, 503, 401, wrong format, down) |
| `reliable_workflow.py` | Steps 1-8 applied to the day 18 workflow (day 18 files are not changed) |
| `run_reliability_tests.py` | Step 9: 13 failure scenarios with checks -> `results/reliability_results.md` |
| `tests/` | pytest: unit tests with a fake clock, and every scenario on the offline stand-in |
| `RELIABILITY.md` | Implementation notes, what each failure does, observations |

Uses `day18-agent-orchestration` (imported, not copied). Keep that folder next to this one.

## Run

```bash
python -m venv .venv
.venv\Scripts\activate             # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env             # add GROQ_API_KEY

pytest -m "not llm"                                  # offline, about 10s
python run_reliability_tests.py --offline --fast     # all scenarios without the LLM, waits not slept
python run_reliability_tests.py                      # real model and real waits, a few minutes
python reliable_workflow.py                          # one run, prints the report with its request id
python video_tool_retry.py                           # tool fails twice, then works
python video_tool_retry.py --fails 9                 # retries run out, the agent gets the on_failure message
```

Every event of a run is in `logs/reliability.jsonl` (failures also in `logs/errors.jsonl`), one JSON line
each, with the request id: `findstr req-3f9a1c2b logs\reliability.jsonl` (Linux/Mac: `grep`).
`logs/` is not committed.

## Check-in

- `results/reliability_results.md` and a few `results/<scenario>.md` (e.g. `rate_limit_persistent`, `llm_down`, `cache_repeat`)
- a few lines of `logs/errors.jsonl` for one request id
- output of `python video_tool_retry.py` and `python video_tool_retry.py --fails 9`
- `pytest -m "not llm"` output
- `RELIABILITY.md`
