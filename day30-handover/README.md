# Day 30 - Assessment and handover

Final assessment, code review, v1.0 release and handover of the day 27 capstone (CXone Implementation
Assistant).

| Step | File |
|---|---|
| 1 Individual assessment | [ASSESSMENT_RUBRIC.md](ASSESSMENT_RUBRIC.md) |
| 2 Code review | [CODE_REVIEW.md](CODE_REVIEW.md); fixes are in `day27-capstone` with tests in `tests/test_review_fixes.py` |
| 3 Functional validation | `release_check.py` (runs the day 27 and day 28 tests and the offline validation) |
| 4 Release v1.0 | [RELEASE_NOTES_v1.0.md](RELEASE_NOTES_v1.0.md), `release_check.py`, `../day27-capstone/CHANGELOG.md` |
| 5 Documentation | `../day27-capstone/README.md` (architecture, setup), `API.md`, `../day28-validation/LIMITATIONS.md` |
| 6 Capability scorecard | [CAPABILITY_SCORECARD.md](CAPABILITY_SCORECARD.md) (scores filled in with the mentor) |
| 7 Retrospective | [RETROSPECTIVE.md](RETROSPECTIVE.md) |
| 8 Knowledge handover | [HANDOVER.md](HANDOVER.md) |
| 9 Leadership readout | [LEADERSHIP_READOUT.md](LEADERSHIP_READOUT.md) |
| 10 Next steps | [LEADERSHIP_READOUT.md](LEADERSHIP_READOUT.md#recommendations-and-next-steps) |

## Release check

From the repository root, in the day 27 virtual environment (needs the day 27 requirements and `pytest`):

```powershell
pip freeze > day27-capstone\requirements.lock.txt
python day30-handover\release_check.py
```

Writes `results/release_check.md` with GO / NO-GO. It reads git (tracked files, tags) but never commits or
tags; the tag commands are in the release notes.

## How the code review was done

Following the day 30 video: ask why before what, look at the design trade-offs, say what works and should
be kept, and agree on style once (ruff, day 25) so the review is about behaviour. Each finding has a reason
and an outcome (fixed in v1.0 or moved to the backlog).
