# Leadership readout (Steps 9 and 10)

One page for leadership: what the training delivered, what the capstone does, what it would take to use
it, and what to do next.

## Summary

- 30-day AI Engineer (FDE) training completed, one folder per day in the repository: from Python and APIs
  to RAG, agents, MCP, evaluation, security, reliability, Docker, CI and system design.
- Capstone delivered as release v1.0: the **CXone Implementation Assistant** turns customer workshop
  notes into a cited first-draft solution design, a delivery checklist and open questions, and answers
  follow-up questions from the documentation.
- Validated end to end (day 28): all critical and high defects found were fixed and retested; two low
  defects remain open, both in the offline mode. Code reviewed (day 30) and released.
- Ready for a **pilot with one delivery team**. Not ready for wide use until login, rate limiting and real
  CXone documentation are in place.

## Capabilities built

| Area | What can now be built and supported |
|---|---|
| Retrieval-augmented generation | Answers grounded in our documents, with sources, evaluation and chunking choices |
| Agents and workflows | LangGraph workflows with routing, retries, human approval, multiple agents |
| Tool integration | MCP servers that expose internal tools to AI assistants safely (read-only, allowlist) |
| Quality | Golden datasets, regression baselines, LLM-as-judge with calibration |
| Safety | Prompt injection screening, personal data masking, output checks, threat models |
| Operations | Retries, timeouts, fallbacks, tracing, Docker images, CI pipeline |

Individual scores: `CAPABILITY_SCORECARD.md` (filled in with the mentor).

## Capstone outcomes

| Outcome | Evidence |
|---|---|
| Works without the LLM (rule-based fallback, keyword search) | Tests run with no key; demo has a backup path |
| Every recommendation shows its source; invented sources are removed | Validation checks, DEF-05 |
| Personal data masked before it reaches the LLM provider or storage | DEF-01, DEF-07 retested |
| Unsafe or off-topic input handled (rejected, or questions asked back) | Negative and security tests, day 28 |
| Cost per design about $0.011 in LLM usage | Day 26 estimate, to be confirmed in a pilot |

Pass rates and timings: `day28-validation/results/validation_report.md` from the latest run.

## Business opportunity

The value is consultant time and consistency, not LLM cost. Time saved = designs per month x (manual draft
hours - review hours). The inputs are not measured yet; the pilot should measure them
(`day29-demo/BUSINESS_VALUE.md`).

## Risks

| Risk | Mitigation |
|---|---|
| Wrong advice in a customer design | Consultant reviews every draft; sources shown; groundedness checks |
| Customer data sent to an external LLM | Masking before the call; a provider agreement or an approved hosted model is needed before real data |
| Prompt injection through uploaded documents | Screening, documents wrapped as untrusted, output guard; reworded attacks can still pass |
| Unofficial knowledge | Replace the 9 training documents with approved content and an owner |

## Recommendations and next steps

1. **Pilot (4-6 weeks):** one delivery team, 5-10 real projects, measure draft and review time and
   consultant ratings.
2. **Before the pilot:** SSO and per-user sessions, rate limiting, approved CXone documentation with an
   owner, the LLM provider cleared by security and legal.
3. **Engineering:** capstone into CI with the day 28 regression and baseline; tracing in production; the
   code review backlog (CR-09 to CR-12).
4. **Future AI initiatives:** reuse the same building blocks (RAG with sources, MCP tools, the guard,
   golden-set evaluation) for neighbouring use cases, for example RFP answers, configuration checks against
   the design, and support ticket triage. Start each with a golden dataset and a success measure agreed with
   the business, before writing code.
5. **People:** keep the regression suite and the defect log as the standard for any AI feature we ship.
