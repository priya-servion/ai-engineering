# Day 20 - Evaluation and regression testing report

What is evaluated:
- **RAG pipeline**: the day 9 / day 10 handbook Q&A (PDF -> chunks -> Chroma -> Groq answer with page citations)
- **Agent tool use**: a small handbook agent with three tools (`agent_tools.py`)
- **Multi-agent workflow**: the day 18 supervisor workflow (routing, bounds, structured outputs)

Generated results (after running, see README):
- `results/<config>.md / .json`: per-config evaluation (+ RAGAS with `--ragas`)
- `results/regression_<candidate>.md`: candidate vs baseline
- `results/pytest_report.txt`: the pytest run
- `baselines/baseline.json`: the saved baseline that every change is compared against

## 1. Golden dataset (`golden_dataset.json`)

The 20 questions from day 10, enhanced with:
- `category` (leave, remote_work, it_security, expenses, general, out_of_scope) so failures can be grouped by topic
- `must_refuse` so the out-of-scope check doesn't depend on the question type label

| Type | Count | Purpose |
|---|---|---|
| single-hop | 16 | one fact from one place |
| multi-hop | 2 | facts from two places (Q12 spans pages 2 and 3, Q18 two rules from the same section) |
| noisy | 1 | typos ("how many leeve days do i get per yr") |
| out-of-scope | 1 | not in the handbook, the answer must be a refusal |

Each question has a reference answer, the source pages and `key_facts` (exact strings from the PDF).
The dataset itself is tested (`test_golden_dataset.py`): every key fact must be on the listed pages and
inside the reference answer, so a reference can't silently drift away from the document.

## 2. Metrics

| Group | Metric | How | Needs |
|---|---|---|---|
| Retrieval | hit rate, MRR, retrieval precision / recall, page accuracy | a chunk is relevant if it contains a key fact (day 10) | embeddings |
| Answer | answer_correct | all key facts in the answer, or a refusal when `must_refuse` | LLM answer |
| Groundedness | groundedness (0-1) | each sentence's content words (and all its numbers) must appear in the retrieved context | LLM answer |
| Citations | citation_rate, invalid citations | `[page N]` present, and N was actually retrieved | LLM answer |
| Refusal | refusal_ok, false_refusals | refuses out-of-scope, doesn't refuse answerable questions | LLM answer |
| RAGAS | context precision (with reference), context recall, faithfulness, response relevancy | LLM as judge (`--ragas`) | LLM judge + embeddings |
| Overall | pass_rate | correct AND groundedness >= 0.8 AND no invalid citation | - |

RAGAS: same setup as day 10 (`ragas>=0.3,<0.4`, Groq as the judge through `LangchainLLMWrapper`).
RAGAS 0.4 changed the metrics API, so I kept the version the day 10 code was written for.

How a RAGAS run works:

1. Run the pipeline on every golden question and keep the question, the retrieved contexts, the answer
   and the reference answer (one row per question).
2. Turn the rows into a RAGAS `EvaluationDataset` and call `evaluate()` with the four metrics.
3. The judge LLM comes from `--judge` / `JUDGE_MODEL`, so it can be a different model than the one being
   evaluated. The embeddings stay the same as the pipeline's.
4. Per-question scores go to `results/<config>_ragas_<judge>.csv`, the averages to the report.
5. Averages are compared with targets (precision and recall 0.7, faithfulness and relevancy 0.8). A low
   one points to where to go back: low precision = noisy retrieval (chunking, k, reranking), low recall =
   the right chunk is not found, low faithfulness = the prompt lets the model add things, low relevancy =
   answers drift from the question. Change one thing, run again, compare.

Running the same config with two judges gives two opinions. If they differ by more than a few points
on a metric, that metric is not reliable enough to gate on.

## 3. Automated tests (pytest)

| File | Tests | Offline? |
|---|---|---|
| `test_golden_dataset.py` | size, fields, type mix, key facts on the listed pages, key facts in the reference, out-of-scope has no source | yes |
| `test_retrieval.py` | hit rate >= 0.9, MRR >= 0.7, each in-scope question retrieves an expected page (19 cases), out-of-scope scores lower than in-scope | embeddings |
| `test_groundedness.py` | the checker (supported, wrong number, made-up sentence, refusals, invalid citation) + every baseline answer grounded / refusing (20 cases) | checker yes, answers LLM |
| `test_schema.py` | schema files valid, schema = Pydantic model (drift check), good example passes, 6 bad examples and 4 missing-field cases fail, real structured answers (5) and a real day 18 `RequirementSpec` validate | schema yes, real outputs LLM |
| `test_tools.py` | sections parsed, tool schemas complete, enum = real section titles, expense rules still match the PDF, approval limit edge cases (500 vs 500.01), 7 invalid calls return errors instead of crashing, tool selection for 10 cases, tool result used in the answer (5) | tools yes, selection LLM |
| `test_workflow.py` | day 18 routing for 5 states, vague -> finish, iteration limit, run budget, unknown reference caught, full run bounded with schema-valid spec and only known references | routing yes, full run LLM |
| `test_regression.py` | comparison logic (no change, small drop, big drop, broken question, more false refusals, RAGAS metric drop) + quality gate on the saved baseline | yes |

`pytest -m "not llm and not embeddings"` runs only the offline tests (no API key, no model download).
LLM tests are skipped automatically when there is no API key.

## 4. Groundedness validation

Two independent checks:
1. **Rule-based** (`groundedness.py`): free, deterministic, runs in every test run. Catches wrong
   numbers and sentences with words that are not in the context, and citations of pages that were not
   retrieved.
2. **RAGAS faithfulness**: an LLM splits the answer into claims and checks each against the context.
   Better at paraphrases, but costs tokens and varies slightly between runs.

Comparing the two per question in `results/baseline.md` shows where the cheap check is good enough.

## 5. Schema validation

Structured outputs are checked against hand-written JSON Schemas in `json_schemas/` with `jsonschema`
(draft 2020-12), not only with Pydantic. That way the contract is a file another team or service can
use, and the drift tests fail if the Pydantic model and the schema file go out of sync.

## 6. Tool correctness

For each case in `tool_cases.json`: right tool (or an accepted alternative), arguments that pass the
tool's schema, expected argument values (amount, category, section), no tool for small talk, and the
final answer actually uses the tool result. Invalid calls (negative amount, unknown section, unknown
tool) return `{"ok": false, "error": ...}` for the model to read, they never crash the agent.

## 7. Regression testing

Baseline = day 10 setup: chunks 500 / 100, k = 3, prompt v1 (grounded, cite pages, refuse if unknown).
Two candidates, each changing **one** thing:

| Candidate | Change | What I expect to see |
|---|---|---|
| `candidate_prompt` | prompt v2: "friendly, complete and helpful", no citation rule, no refusal rule | citation_rate drops to about 0, out-of-scope question answered instead of refused (refusal_ok 0), lower groundedness / faithfulness because of extra "helpful" content |
| `candidate_retrieval` | chunks 250 / 0 overlap, k = 2 | multi-hop questions (Q12, Q18) lose one of their facts, lower retrieval recall and answer_correct; single-hop mostly unchanged |

These are expectations, written before running. The actual numbers are in
`results/regression_candidate_prompt.md` and `results/regression_candidate_retrieval.md`.
`regression.py` exits with code 1 when a metric drops more than its tolerance or a question that passed
now fails, so it can block a change in CI.

The tolerances are not zero because LLM answers change a little between runs even at temperature 0.
A difference of one question (0.05 of 20) is treated as noise.

## 8. Evaluator limitations

- **Keyword checks are strict.** `answer_correct` needs the exact key fact string. "twenty-four days"
  instead of "24 days" counts as wrong. That's why failed answers are printed in full for a human to read.
- **The groundedness rule can be fooled both ways.** A paraphrase with different words can be flagged
  as unsupported, and very short sentences (2-3 content words) are easy to flag wrongly. A sentence that
  reuses the context's words in a wrong combination can pass.
- **LLM judges are not ground truth.** If no separate judge is set, RAGAS uses the pipeline model, which
  may be lenient with its own style. Scores also change a little on each run and between judges.
- **20 questions is small.** One question = 5 percentage points, and there is only one out-of-scope
  question. For decisions you trust, the golden set should be 100+ questions.
- **Tool selection has more than one correct answer.** "How long must my password be?" can be answered
  with `search_handbook` or `get_policy_section`, so the cases list accepted alternatives.
- **Pass / fail thresholds are my choice** (0.8 groundedness, 0.9 hit rate), not a standard.

So the automated results decide what a human should look at; the failed-question sections in
the reports are there for manual review.

## 9. Recommendations

1. Run the offline tests on every commit and the LLM tests plus `evaluate.py` + `regression.py`
   before any prompt, model or retrieval change is merged.
2. Grow the golden set: more out-of-scope and partly-answerable questions (only 1 today), more
   multi-hop, and questions from real users once there are logs (day 19 traces).
3. Keep `must_refuse` and citation checks as hard gates. They catch the most damaging failures
   (made-up policy, no source) and are cheap.
4. Replace exact key-fact matching with a small normalisation (numbers as words, units) or an LLM
   grader for the correctness check, and keep the strict version as a second signal.
5. Always set a separate RAGAS judge (`JUDGE_MODEL`) and check important results with a second judge.
6. Version prompts like code (`PROMPTS["v1"]`, `PROMPTS["v2"]`) and save a new baseline only after a
   human has reviewed the regression report.
7. Send the evaluation scores to Langfuse (day 19) as scores on the traces, so production runs and
   test runs can be compared on the same dashboard.
