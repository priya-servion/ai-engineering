# Release v1.0: CXone Implementation Assistant (Step 4)

Tag: `v1.0` on the `ai-engineer-program` repository. Application: `day27-capstone` (version 1.0.0 in
`app/main.py`, `GET /health`). Changes: `day27-capstone/CHANGELOG.md`.

## What is in the release

| Part | Folder |
|---|---|
| Application | `day27-capstone` (with `day16-mcp-server`, `day21-ai-security`, `day23-reliability`, which it imports) |
| Validation | `day28-validation` (tests, golden sets, report) |
| Demo | `day29-demo` |
| Design | `day26-system-design` |
| Handover | `day30-handover` |

## Release criteria

| Criterion | How it is checked |
|---|---|
| Day 27 and day 28 tests pass | `python release_check.py` |
| Offline validation has no unexpected failure and no drop against the baseline | `release_check.py` runs `run_validation.py --offline` |
| No open critical or high defect | `release_check.py` reads `DEFECT_LOG.md` |
| No secrets or local data in git | `release_check.py` checks `git ls-files` for `.env` and `data/` |
| Version is 1.0.0 | `release_check.py` reads `app/main.py` |
| Dependencies pinned from the tested environment | `day27-capstone/requirements.lock.txt` (made in the release steps) |
| Live validation run once and reviewed | `day28-validation/results/` from the live run |

## Release steps

```powershell
# from the repo root, in the day 27 virtual environment
pip freeze > day27-capstone\requirements.lock.txt
python day30-handover\release_check.py          # must say GO
git add -A
git status                                      # check: no .env, no data/
git commit -m "Release v1.0: CXone Implementation Assistant"
git tag -a v1.0 -m "CXone Implementation Assistant v1.0"
git push origin main
git push origin v1.0
```

Optional, with the GitHub CLI: `gh release create v1.0 --title "v1.0" --notes-file day30-handover/RELEASE_NOTES_v1.0.md`.

## Known issues in v1.0

- No login or rate limiting: for a demo or a pilot with one team only.
- DEF-08 and DEF-13 (low): weaker follow-up rewriting and keyword search in offline mode.
- The knowledge base holds 9 sample documents written for training, not official NICE documentation.
- Full list: `day28-validation/LIMITATIONS.md`, backlog in `day30-handover/CODE_REVIEW.md`.
