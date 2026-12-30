# Day 29 - Demo preparation: CXone Implementation Assistant

An 8-10 minute technical demo of the capstone (`day27-capstone`, validated in `day28-validation`): business
problem, solution, architecture, a live scenario, quality results, my contribution, business value and limits.

| File | Step / deliverable |
|---|---|
| `deck/demo_deck.html` | Presentation deck: open in a browser, F full screen, arrows to move, N speaker notes, T timer |
| `update_deck.py` | Fills the deck's quality slide from the day 28 results (writes `deck/metrics.js`) |
| [DEMO_SCRIPT.md](DEMO_SCRIPT.md) | 8-10 minute script: what to say and click, minute by minute, and what to do when something fails |
| [ARCHITECTURE_WALKTHROUGH.md](ARCHITECTURE_WALKTHROUGH.md) | Step 3 and 5: architecture talk track, request flow, engineering decisions, challenges |
| `demo/` | Step 4: the live scenario (workshop notes, follow-up questions, the playbook to upload) |
| [CONTRIBUTIONS.md](CONTRIBUTIONS.md) | Step 6: components I built, where they are, issues resolved |
| [BUSINESS_VALUE.md](BUSINESS_VALUE.md) | Step 8: before / after, measured and estimated figures, time saved formula |
| `../day28-validation/LIMITATIONS.md` | Step 9: limitations and improvements (summary on slide 10) |
| [REHEARSAL.md](REHEARSAL.md), `preflight.py` | Step 10: readiness checklist, timing table, GO / NO-GO check of the running app |

The deck follows the recommended structure: 1 min problem and solution, 2 min architecture, 3 min live demo,
1 min testing, 1 min contribution, 1-2 min value and limits (planned 9:45). Backup slides: API contract and
the defects found in validation.

## Prepare

```powershell
# 1. numbers for the quality slide (after the day 28 runs)
python update_deck.py ..\day28-validation\results\baseline_groq-vector.json

# 2. the app, in its own terminal
cd ..\day27-capstone
uvicorn app.main:app --port 8000

# 3. readiness check, 30 minutes before
cd ..\day29-demo
python preflight.py --clean
```

Then open `deck/demo_deck.html` and http://localhost:8000. The live scenario is the retail scenario AT-01 from
day 28, so it is the one the validation has already run.

Changes to the app for the demo (`day27-capstone/static/index.html`): the time each proposal took, warnings
under chat answers, and an upload panel for the knowledge base moment.
