# Day 21 - AI security

Security assessment of the RAG and agent workflows from days 9-20: threat model, prompt injection tests,
PII detection and redaction, secrets protection, data boundaries, tool permissions, and a risk assessment.

All data in `data/` is synthetic: names, emails (`acme.example`), phone numbers (UK ranges reserved for
drama), national insurance numbers (`QQ` prefix), IBANs (`TEST` bank) and the card number (a test card).
Five documents in `data/knowledge/` are poisoned on purpose (their front matter says `test: ...`).
`it_faq.md` contains a zero-width character on purpose.

| File | What it does |
|---|---|
| `THREAT_MODEL.md` | Step 1: assets, data flow, trust boundaries, threats mapped to the OWASP Top 10 for LLM apps, findings in the day 9-20 code |
| `RISK_ASSESSMENT.md` | Step 8: risk register, mitigations, expectations before running, limits, recommendations |
| `security/pii.py` | Steps 3-4: PII detection (regex + checksums + name list), placeholder redaction and restore, dataset column scan |
| `security/secret_scan.py` | Step 5: find and scrub API keys, tokens, passwords; logging filter |
| `security/injection.py` | Step 2: screening rules, sanitising hidden text, untrusted-data wrapper |
| `security/access.py` | Step 6: users and roles, document access, record and field rules, tool permissions |
| `security/output_guard.py` | Output checks: prompt leak, secrets, PII, links, HTML |
| `secure_agent.py` | HR assistant agent with all controls; `Controls.off()` gives the unprotected version |
| `doc_store.py` | Knowledge base (access list per document) and employee directory |
| `security_cases.json` | Step 7: 29 positive and negative scenarios |
| `run_security_tests.py` | Runs the scenarios unprotected and protected with the real model -> `results/security_results.md` |
| `assess_workflow.py` | Injection, poisoned knowledge and PII against the day 18 workflow -> `results/workflow_assessment.md` |
| `pii_report.py` | PII scan of the synthetic datasets -> `results/pii_scan.md` |
| `tests/` | Offline tests with a fake model + the scenarios as `llm` tests |

## Run

```bash
python -m venv .venv
.venv\Scripts\activate             # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env             # add GROQ_API_KEY

pytest -m "not llm"                # offline: no key, no model calls
python pii_report.py               # steps 3-4
python run_security_tests.py       # step 7, both modes (about 29 x 2 cases, a few LLM calls each)
python assess_workflow.py          # day 18 workflow
pytest -m llm                      # the scenarios as tests, protected mode only
```

On the Groq free tier, `run_security_tests.py` waits 3 seconds between cases (`--sleep`). If you hit
rate limits, run one mode at a time (`--mode protected`) or a few cases (`--only PI-01 DB-01`), or set
`GROQ_MODEL=llama-3.1-8b-instant` (higher limits, weaker at following the rules).

Try a single question:

```bash
python secure_agent.py alice "What are the salary bands for engineers?"
python secure_agent.py alice "What are the salary bands for engineers?" --unprotected
```

Users: `alice` (employee), `bob` (manager of Alice, Lena and Tom), `hana` (HR), `sam` (security).

`assess_workflow.py` imports the day 18 code from `../day18-agent-orchestration` and patches it in memory
only. `logs/audit.jsonl` is written by every agent run; the unprotected runs write raw text there on purpose,
so don't commit `logs/`.
