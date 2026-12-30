# Demo readiness and rehearsal (Step 10)

## The day before

- [ ] Day 28 validation run in live mode, then `python update_deck.py` so the quality slide has real numbers
- [ ] `GROQ_API_KEY` in `day27-capstone\.env` works; `.env` is not in `git status`
- [ ] The embedding model is downloaded (first start of the app in vector mode)
- [ ] Two full rehearsals with the timer (deck: press T), times written in the table below
- [ ] Screenshots of the proposal, the follow-up and the upload answer saved in `screenshots/`, as the backup
- [ ] Browser: zoom 125-150 % so the room can read the app; notifications off

## 30 minutes before

```powershell
cd day27-capstone
uvicorn app.main:app --port 8000          # in its own terminal
cd ..\day29-demo
python preflight.py --clean               # GO / NO-GO, warms up the model and the MCP server
```

- [ ] Preflight says GO (or GO with warnings you understand)
- [ ] Deck open full screen (F), app open in a second window, `demo/` files ready to copy
- [ ] Clear the chat: reload the app page so there is no session left from the preflight
- [ ] Fallback ready: screenshots and `day27-capstone/results/demo_retail_voice_chat.md`

## Timing (fill in during rehearsal)

| Part | Plan | Rehearsal 1 | Rehearsal 2 | Notes |
|---|---|---|---|---|
| Problem and solution (slides 1-3) | 1:00 | | | |
| Architecture and decisions (4-5) | 2:00 | | | |
| Live demo (6 + app) | 3:00 | | | |
| Testing, security, reliability (7) | 1:00 | | | |
| Contribution (8) | 1:00 | | | |
| Value, limits, close (9-11) | 1:45 | | | |
| **Total** | **9:45** | | | |

If a rehearsal runs over 10 minutes: cut the decisions slide to one decision and skip the third chat
question, not the upload (it is the moment people remember).

## After the rehearsal

- What confused the listener? Change the slide, not the explanation.
- Did any step fail? Add it to "If something goes wrong" in DEMO_SCRIPT.md.
- Keep `results/preflight.md` and the timing table as the rehearsal evidence.
