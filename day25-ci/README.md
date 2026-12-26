# Day 25 - CI pipeline with GitHub Actions

A GitHub Actions workflow that checks every pull request to `main` before it can be merged: lint,
tests, dependency vulnerabilities, and the Docker image of the API from day 24.

| File | What it is |
|---|---|
| [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) | The workflow (at the repo root, where GitHub looks for it) |
| [`ruff.toml`](../ruff.toml) | Lint settings, the same for CI and for `ruff check .` locally |
| `failure_demo/` | Step 8: a test that fails on purpose and a lint error to try |
| `results/` | Screenshots and logs of the runs (added after the runs) |

## What the pipeline runs

Triggers: a pull request to `main` (opened, new commits pushed, reopened), a push to `main`, and
"Run workflow" by hand (`workflow_dispatch`). A new commit on the same branch cancels the run that is
still going.

| Job | What it checks | Fails when |
|---|---|---|
| Lint (ruff) | days 18, 20, 21, 23, 24: unused imports and variables, undefined names, f-strings without placeholders, bare `except`, ... | any finding |
| Tests - RAG pipeline (day 20) | golden dataset, retrieval with the real embedding model, groundedness, schemas, tools, day 18 workflow | a test fails |
| Tests - security (day 21) | PII redaction, secret scanning, prompt injection, access control, output guard | a test fails |
| Tests - agent workflow + reliability (day 23) | retries, backoff, timeouts, rate limits, circuit breaker, cache, all 13 failure scenarios on the day 18 workflow | a test fails |
| Tests - API (day 24) | settings, every endpoint, validation errors, request ids, busy / 503 / 500 handling | a test fails |
| Dependency audit (API image) | `pip-audit` on `day24-docker/requirements.txt`, the packages that go into the image | a known vulnerability |
| Docker image (day 24) | builds the production image, checks it refuses to start without a key, starts it with a dummy key, runs `smoke_test.py --skip-llm` | build fails, it starts without a key, an endpoint check fails |

The test jobs also run `pip-audit` on everything they installed and write it to the run summary, but
that part is report only: the training folders pull in large libraries (torch, ragas) whose advisories
I can't fix from here, while the API image is what would be deployed.

### Choices

- **No API key in CI.** Tests marked `llm` are skipped (`-m "not llm"`), and the day 23 / 24 tests use
  the offline stand-in for the LLM. The pipeline runs on pull requests, and secrets should not be
  needed (or exposed) there. The Docker job uses an obviously fake key; no LLM call is made.
- **Python 3.12** everywhere, the same as the Docker image.
- **One job per folder** (matrix, `fail-fast: false`): each folder has its own requirements, and a
  red RAG job doesn't hide whether the API tests passed.
- **CPU-only torch** for day 20; otherwise `sentence-transformers` installs the CUDA build. The embedding
  model is cached between runs.
- **pip cache** per folder (`setup-python` with `cache: pip`), so later runs install much faster.
- **Ruff default rules only** (`E4, E7, E9, F`): they find bugs, not style. Formatting (`ruff format`)
  and import sorting would mean reformatting all the earlier days first.
- **Days 3-16 and 22 are not in CI.** The early days are exercises, and day 22 needs NeMo Guardrails
  (native build, embedding model download). Adding a folder is one more `include` entry in the matrix
  and one line in `ruff.toml`.
- Test results (JUnit XML), the smoke test report and the container logs are uploaded as artifacts of
  each run.

## Steps

### 1. Repository

The code is already in `ai-engineer-program` on GitHub. Copy `.github/`, `ruff.toml`, `day25-ci/`, the
updated `day24-docker/` files (see below) and `README.md` into it, commit on `main` and push. That first
push already runs the workflow (Actions tab).

### 2-7. Workflow

`.github/workflows/ci.yml`, described above.

### Quality gate (branch protection)

So a red pull request can't be merged: GitHub -> repo **Settings -> Branches -> Add branch ruleset**
(or "Add classic branch protection rule") for `main`:

- Require a pull request before merging
- Require status checks to pass: add `Lint (ruff)`, the four `Tests - ...` jobs, `Dependency audit (API image)` and `Docker image (day 24)`
  (they appear in the list after the workflow has run once)

On a private repo with a free plan GitHub may not enforce this; the checks still show red / green on
the pull request.

### 8. Controlled failure

```powershell
git checkout -b ci-failure-demo
copy day25-ci\failure_demo\test_failure_demo.py day24-docker\tests\
git add day24-docker/tests/test_failure_demo.py
git commit -m "CI demo: test that fails on purpose"
git push -u origin ci-failure-demo
```

Open a pull request from `ci-failure-demo` to `main`. Expected: "Tests - API (day 24)" fails with
`assert '1.0.0' == '2.0.0'`, every other job is green, and with branch protection the merge button is
blocked. Optionally also the lint error from `failure_demo/lint_failure.md`.

### 9. Fix and green run

```powershell
git rm day24-docker/tests/test_failure_demo.py
git commit -m "Remove the CI failure demo test"
git push
```

The pull request runs again and all checks go green. Close the pull request without merging (or merge
it; after the fix it changes nothing).

### 10. Evidence

Save into `day25-ci/results/`:

- screenshot of the pull request with the failed check, and the failed job's log (the assert)
- screenshot of the same pull request with all checks green
- screenshot of a green run on `main` (Actions tab, all 7 jobs)
- the run summary with the pip-audit tables
- the `docker-smoke-test` artifact (`api_test_ci.md`, `container_logs.txt`)

## Running the same checks locally

Before pushing, from the repo root (in each day's virtual environment for the tests):

```powershell
pip install ruff pip-audit
ruff check .
pip-audit -r day24-docker/requirements.txt
cd day24-docker; pytest; cd ..
cd day23-reliability; pytest -m "not llm"; cd ..
```

## Day 24 change found while building this

The Docker job checks that the production container stops when the API key is missing. Working that
out showed it didn't: the check ran inside the gunicorn worker, gunicorn treats a worker that exits
with code 1 as a crash and starts a new one, so the container kept restarting workers instead of
stopping. Now `docker/entrypoint.prod.sh` runs `python -m app.check_config` before gunicorn
(`day24-docker/app/check_config.py`, plus a test in `tests/test_settings.py`).
