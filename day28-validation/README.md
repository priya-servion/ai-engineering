# Day 28 - End-to-end validation of the CXone Implementation Assistant

Testing the day 27 application from requirement intake to the final answer: acceptance scenarios, functional,
negative and security tests, regression over all earlier days, response quality (including an LLM judge),
a defect log with fixes, known limitations and a generated validation report.

Validation found 13 defects in day 27. All 5 critical / high ones are fixed in `day27-capstone` and retested;
2 low ones are open (both only in the offline / keyword fallback mode). See [DEFECT_LOG.md](DEFECT_LOG.md).

| File | Step |
|---|---|
| [TEST_PLAN.md](TEST_PLAN.md) | 1: scope, acceptance criteria, how LLM output is tested, test case list, exit criteria |
| `golden/acceptance.json` | 1: 7 acceptance scenarios with expected behaviour |
| `golden/qa.json` | 2, 3, 6: 17 questions with the sections that answer them (and 4 it must refuse) |
| `golden/api_cases.json` | 3, 4: 23 negative and security requests with the expected status and error |
| `golden/judge_calibration.json` | 6: 10 answers labelled pass / fail by hand, to check the judge |
| `evals/checks.py` | Programmatic checks (schema, citations, coverage, trajectory, groundedness, retrieval) |
| `evals/judge.py` | 6: LLM as a judge (rubric, different model family, calibration) |
| `tests/` | 2-6: pytest suite against the day 27 code (offline; API tests need FastAPI, `mcp` tests the MCP package) |
| `run_regression.py` | 5: runs every day's tests -> `results/regression.md` |
| `run_validation.py` | 1-6, 10: runs the golden sets through the API -> `results/*.md`, `results/scores.json` |
| [DEFECT_LOG.md](DEFECT_LOG.md) | 7, 8: defects with severity, steps, expected / actual, fix and retest |
| [LIMITATIONS.md](LIMITATIONS.md) | 9: known limitations, what still needs a live run, improvements |
| `results/validation_report.md` | 10: generated summary with coverage, scores, failures, defects and the readiness verdict |

## Changes made to day 27 (Step 8)

| File | Change | Defect |
|---|---|---|
| `app/guard.py` (new) | Injection check, logging of suspicious input, personal data masking, output guard (day 21 code) | DEF-01, 04, 12 |
| `app/main.py` | Uses the guard; reads at most 5 MB + 1 byte of an upload; returns upload notes | DEF-01, 10 |
| `app/proposals.py` (new) | Proposal building moved out of `main.py`, so it can be tested without HTTP | - |
| `app/workflow.py` | Off-topic -> `needs_clarification`; uncovered requirement -> `partial`; invented requirement ids removed | DEF-02, 03, 06 |
| `app/chat.py` | Unknown citations removed; answers through the output guard | DEF-04, 05 |
| `app/knowledge.py` | Personal data masked before indexing | DEF-07 |
| `app/mcp_tools.py` | Tool allowlist and read-only check | DEF-11 |
| `app/schemas.py` | Spaces stripped before length checks; `notes` on upload responses | DEF-09 |

## Run it

From the repo root, in the day 27 virtual environment (`pip install -r day27-capstone/requirements.txt`):

```powershell
cd day28-validation

# 1. the test suite (offline, about a minute)
mkdir results -Force
pytest -v | Tee-Object results\pytest_day28.txt

# 2. regression: every day's tests with this Python (folders whose packages are missing show "not run")
python run_regression.py

# 3. offline validation through the API, saved as the offline baseline
python run_validation.py --offline --save-baseline
copy results\validation_report.md results\validation_report_offline.md

# 4. live validation (Groq + Chroma, needs GROQ_API_KEY in day27-capstone\.env), with the judge
python run_validation.py --judge --save-baseline

# later, after a change: compare with the baseline of the same mode
python run_validation.py --offline --baseline results\baseline_offline-keyword.json
```

`run_validation.py` overwrites `validation_report.md` on every run, hence the copy in step 3. Baselines are
kept per mode (`baseline_offline-keyword.json`, `baseline_groq-vector.json`) because offline and live scores
can't be compared. A drop against the baseline (lower score or a case that flips to fail) makes the run exit
with 1 and the verdict NOT READY, which is how it would fail a CI build.

The judge model is `JUDGE_MODEL` (default `openai/gpt-oss-120b` on Groq, a different family from the app's
Llama). It is only used if it agrees with the hand labels at least 80 % of the time.

In-process runs use a temporary database and Chroma folder, so `day27-capstone/data` is not touched.
