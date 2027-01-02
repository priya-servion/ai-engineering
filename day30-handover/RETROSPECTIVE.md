# Retrospective (Step 7)

Looking back at the 30 days and the capstone: what went well, what was hard, what I would do differently.

## What went well

- **Building on earlier days instead of starting again.** The capstone imports the day 16 MCP server, the
  day 21 security checks and the day 23 retries from their folders. Small, tested pieces made the
  integration in day 27 mostly wiring.
- **Fallbacks from the start.** Every LLM step has a rule-based fallback and the vector search falls back to
  keywords. Because of that the whole test suite runs without a key or a model download, and the demo has
  a backup path.
- **Testing found real problems.** The day 28 security tests found that personal data reached the LLM and
  the history (DEF-01, DEF-07) and that chat answers were not checked (DEF-04). They were fixed and
  retested before the demo, not after.
- **Golden sets and baselines** (day 20, day 28) made it possible to change the code in the day 30 review and
  check that nothing got worse.

## What was hard

- **Local models were not an option.** Ollama is restricted on the company laptop, so the early days that
  used it (day 4, day 7) and everything after moved to Groq. That meant an API key, rate limits and
  sending data outside, which made masking personal data more important.
- **Libraries changing under the course.** The MCP Python SDK and LangChain / LangGraph changed between the
  videos and the current versions, so several examples needed changes before they worked.
- **Testing LLM output.** Exact-match assertions do not work. It took a mix of programmatic checks
  (schema, citations, coverage), word-overlap groundedness and a judge model that first had to be checked
  against my own labels.
- **Security issues found late.** PII handling was designed on day 21 but only connected to the capstone
  after day 28 found the gap. Wiring the guard in from day 27 would have saved a fix round.
- **Status semantics.** "Completed" for an off-topic request (DEF-02) looked fine in a happy-path demo and
  was only caught by a negative test.

## What I would do differently

1. Write the golden scenarios and negative cases before the capstone code, not after.
2. Put the capstone in the day 25 CI pipeline as soon as the folder exists.
3. Connect security (masking, output guard, tool allowlist) on the first day of integration.
4. Pin dependency versions at the start and update them on purpose.
5. Add tracing (day 19 Langfuse) to the capstone, so latency and cost come from real data.

## Learnings to keep

- An AI feature is a normal service plus an unreliable step: treat the LLM call like any external call
  (timeout, retry, fallback, validation of the output).
- Ground answers in sources and check citations in code, not only in the prompt.
- "It answered" is not "it is right": measure with a golden set and keep a baseline.
- The status of a result (completed, partial, needs clarification) is part of the answer and needs tests.
- Code reviews work better when they ask why and look at trade-offs, not only at style (day 30 video).
