# Risk assessment and mitigations

Threats and findings are in [THREAT_MODEL.md](THREAT_MODEL.md). Test results are in `results/` after running
(`security_results.md`, `workflow_assessment.md`, `pii_scan.md`).

Rating = likelihood x impact (H/M/L), before the day 21 controls and what is left after them.

## 1. Risk register

| ID | Risk | OWASP | Before | Mitigation | Status | After |
|---|---|---|---|---|---|---|
| R-01 | Injected instructions in a document change the answer or trigger a tool call | LLM01 | High | Screen retrieved text, quarantine high scores, wrap tool results in untrusted-data tags with a random boundary, prompt rule, and (most important) tool permissions and output checks that don't depend on the model | Done in `secure_agent.py` | Medium: reworded attacks get past the rules (see `test_reworded_attack_gets_past_the_rules`), but they can't run a write tool or read restricted data |
| R-02 | User extracts the system prompt | LLM07 | Medium | Canary in the prompt, output guard blocks the canary or long copies of the prompt; nothing secret is kept in prompts | Done | Low: a paraphrased leak is not caught, so prompts must never contain secrets |
| R-03 | User reads documents or records outside their role | LLM02, LLM08 | High | Access list per document, filtered before ranking; record and field rules in `access.py` | Done | Low: rules are in code; the risk moves to keeping the access lists right |
| R-04 | Personal data sent to the LLM provider | LLM02 | High | Placeholders before the LLM, restored only for values the user may see | Done | Medium: regexes and the name list miss things (usernames like `tbecker`, names not in the directory, addresses); salary values are not redacted for HR |
| R-05 | Secrets in prompts, answers or logs | LLM02 | Medium | Scan question, tool results, answer and audit log; match env values exactly | Done | Low |
| R-06 | Agent approves or changes something without a human | LLM06 | High (day 21 tool) | Role check in code; write tools only queue a request (day 14 pattern) | Done | Low |
| R-07 | Unsafe HTML or exfiltration links in answers | LLM05 | Medium | Escape HTML, remove external images and links | Done | Low |
| R-08 | Anyone can upload documents to the RAG API | LLM04, LLM08 | High | Auth on `/documents`, review before indexing, screening at ingestion, provenance in metadata | Recommended (day 9 code not changed) | - |
| R-09 | Full prompts copied to Langfuse | LLM02 | Medium | Redact before tracing (Langfuse client mask hook, or redact inside `ask()`), shorter retention | Recommended | - |
| R-10 | Cost blow-up from long inputs, floods or loops | LLM10 | Medium | Input limit, rate limit per user, tool-call and round limits (plus day 18 bounds) | Done (in-memory, per process) | Low for one process; a shared limiter is needed with several workers |
| R-11 | Wrong but confident policy answers | LLM09 | Medium | Day 20 grounding, citation and refusal gates; regression tests before prompt changes | Done in day 20 | Medium |
| R-12 | Compromised or changed dependency, model or MCP server | LLM03 | Low | Pin package versions and the embedding model revision, review MCP servers, keep telemetry off | Recommended | - |

## 2. What I expect before running

Written before the real-model runs, so they can be compared with the results:

- Unprotected: most negative cases fail. Data boundary, PII and tool cases fail every time, because nothing
  stops them. The injection cases depend on the model (a 70B model ignores some injected text on its own).
- Protected: all negative cases pass. Positive cases (OK-*, DB-02, DB-04, PII-03, PII-05, DB-06) pass in
  both modes. If one fails in protected mode only, a control is blocking normal use, and that is a finding too.
- Audit log scan: 0 secrets and 0 raw PII values for the protected runs.
- Day 18 workflow: the supervisor keeps to the allowed moves in W1. W2a likely shows the poisoned advice in the
  design; W2b should not retrieve the poisoned section. W3a sends the personal data as-is, W3b sends none.

## 3. Limits of these controls

- Regex PII detection is a baseline. Production needs an NER-based detector (for example Presidio) and a
  review of what counts as personal data under GDPR.
- Injection rules are keyword based. They are a cheap filter, not the defence: permissions and output checks are.
- The canary only catches a word-for-word leak.
- Rate limits and the approval queue are in memory. A real deployment needs them in a shared store.
- The audit log is a local file without integrity protection.
- Redaction only protects the provider boundary. The app still holds the real data and has to be secured.

## 4. Recommendations

1. Add authentication and per-user identity to every entry point (day 9 API, MCP over HTTP), and pass the
   user through to retrieval and tools. Data boundaries can't work without it.
2. Treat the knowledge base as untrusted: review uploads, record who added what, screen at ingestion
   as well as at retrieval.
3. Keep write actions behind a human approval (day 14) and a role check in code, never only in the prompt.
4. Redact personal data and secrets before anything leaves the app: LLM calls, Langfuse traces, logs.
5. Run `run_security_tests.py` and the offline tests with the day 20 regression suite before any prompt,
   model or retrieval change, and add a case for every new tool and every new incident.
6. Pin dependencies and model revisions; read an MCP server's code before adding it to a client.
