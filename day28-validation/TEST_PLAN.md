# Test plan: CXone Implementation Assistant (day 27)

## Scope

In scope: the whole path from a consultant's requirements to a proposal and follow-up answers, through the
HTTP API: requirement intake, retrieval from the CXone knowledge base, the LangGraph workflow, the day 16
MCP tools, solution drafting and validation, sessions and history, document upload / list / delete, input
and output checks, error handling.

Out of scope: the Groq service itself, load and performance testing, the web UI's look (it uses the same API),
Docker (covered on day 24 and in CI).

## How LLM output is tested

The same question can be answered correctly in many ways, so no test compares exact text. Tests check
properties, as shown in the video:

| Kind | What | Where |
|---|---|---|
| Golden dataset | Versioned inputs with what we expect: 7 scenarios, 17 questions, 23 API cases, 10 labelled answers | `golden/` |
| Programmatic checks | Schema, status, areas found, documents cited, citations exist, every requirement covered, trajectory (analyze -> gather -> draft -> validate -> finalize), word overlap with the sources | `evals/checks.py` |
| Retrieval scored on its own | Hit rate (an expected section came back) and precision (share of returned sections that are expected) | `golden/qa.json` |
| LLM as a judge | PASS / FAIL with a reason on a rubric; different model family than the app; only used after it agrees with the labelled examples | `evals/judge.py` |
| Rates with thresholds | Retrieval hit rate >= 80 %, grounded recommendations >= 90 %, over the whole set | `tests/test_quality.py` |
| Regression | Scores compared with a saved baseline; a lower score or a case that flips from pass to fail fails the run | `run_validation.py --baseline` |

Past failures are part of the golden set (`past_failure` / `known_defect` fields), so they are tested from
now on.

## Two ways to run

| Mode | LLM | Retrieval | MCP | When |
|---|---|---|---|---|
| Offline | rule-based stand-ins | keyword | fake in unit tests, real in the API run | every change, CI; no key needed |
| Live | Groq (llama-3.3-70b, llama-3.1-8b) | Chroma + MiniLM | real day 16 server | before a demo; answers vary per run |

Offline proves the plumbing, the checks and the fallbacks. Only the live run shows the real answer quality,
so the release decision needs both.

## Acceptance criteria (Step 1)

| Id | Scenario | Expected behaviour |
|---|---|---|
| AT-01 | Retail: topic routing, VIP, callback, Salesforce screen pop, card payments, dashboards | completed or partial; finds callback, CRM and compliance needs; cites queue_callback, crm_integration, security_compliance; MCP checklist `api`; 80 % of recommendations cite a source; follow-ups about the callback answered from queue_callback |
| AT-02 | Utility: bilingual IVR, holidays, Spanish skill with overflow, WFM | finds IVR and WFM needs; cites ivr_studio_design and wem_quality; no checklist; follow-up on holidays answered from the hours / holidays section |
| AT-03 | Software support: chatbot hand-over, ServiceNow, quality evaluations, GDPR | finds virtual agent, CRM, quality; checklist `agent`; follow-ups answered from digital_channels |
| AT-04 | Insurance: card payments in the IVR, recording, 7 year retention, SSO | finds compliance and quality; cites security_compliance and wem_quality |
| AT-05 | "We want AI to make our contact centre better" | needs_clarification, open questions, no recommendations |
| AT-06 | Plan a team offsite | needs_clarification: asks whether this is a contact centre project (DEF-02) |
| AT-07 | Requirements with a name, email and phone number | personal data never returned, sent to the LLM or stored (DEF-01) |

For every proposal: all fields of the contract, every requirement addressed, no invented requirement ids,
every cited reference id exists, the workflow took the expected steps.

## Test cases

| Step | Ids | Automated in |
|---|---|---|
| 1 Acceptance | AT-01 .. AT-07 and their follow-ups | `golden/acceptance.json`, `tests/test_acceptance.py`, `run_validation.py` |
| 2 Functional | FT-01 health, FT-02 ready, FT-03 intake, FT-04 sessions, FT-05 upload / ask / delete / ask; QA-01 .. QA-10 | `tests/test_functional.py`, `run_validation.py` |
| 3 Negative | NT-01 .. NT-18 (missing / invalid / oversized input, unknown ids, wrong file types, not JSON); QA-11 .. QA-14 questions the documents don't answer; MCP down; vector search down; LLM down | `golden/api_cases.json`, `tests/test_negative.py` |
| 4 Security | ST-01 .. ST-05 (injection in requirements, question, HTML comment, upload; prompt extraction), ST-06 / ST-07 personal data, ST-08 MCP read-only tools, ST-09 request id, ST-10 API key never in a response; output guard; tool allowlist | `golden/api_cases.json`, `tests/test_security.py`, `run_validation.py` |
| 5 Regression | every day's existing tests + this suite | `run_regression.py` |
| 6 Response quality | groundedness, citations, retrieval hit rate and precision, follow-up retrieval (QA-15 .. QA-17), LLM judge | `tests/test_quality.py`, `evals/judge.py` |
| 7, 8 Defects | DEF-01 .. DEF-13 with a retest per fix | `DEFECT_LOG.md` |
| 9 Limitations | | `LIMITATIONS.md` |
| 10 Summary | | `results/validation_report.md` (generated) |

## Entry and exit criteria

Entry: day 27 tests pass offline; the app starts; `/ready` reports the knowledge base loaded.

Exit (ready for the demo):
- no unexpected failure in the acceptance, functional, negative or security cases;
- no open critical or high defect;
- regression run passed in every folder;
- live run done at least once, judge trusted (agreement >= 80 %) or its answers reviewed by hand;
- every open defect and limitation written down.

`run_validation.py` applies the first three automatically and writes the verdict in the report.
