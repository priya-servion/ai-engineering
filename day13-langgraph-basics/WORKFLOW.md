# Day 13 - LangGraph workflow notes

## Why LangGraph (from the lecture)

`create_agent` from Day 12 is a black box: the model decides what happens next.
LangGraph gives low-level control over the flow. You can mix **deterministic steps**
(API calls, database queries, plain Python) with **agentic steps** (LLM calls) in one graph,
and decide yourself which step runs next.

A graph has three parts:
- **State:** the shared notebook passed from node to node, a `TypedDict` with fixed keys
- **Node:** a plain Python function that takes the state and returns a dict with **updates** to it. It updates the state, it doesn't overwrite it
- **Edge:** the arrow between nodes. A **conditional edge** calls a function that returns the name of the next node

`basics_shout_excite.py` is the lecture example: `shout` makes the text upper case, `excite` adds `!!!`,
and both add 1 to `steps`. It covers `invoke` (only the final state), `stream_mode="values"`
(the full state after each node) and `stream_mode="updates"` (only what each node changed).

## The task workflow

```mermaid
flowchart TD
    S([START]) --> I[intake<br/>parse requirements]
    I --> R[retrieve<br/>search handbook per requirement]
    R -->|documents found| D[draft<br/>LLM writes answer with citations]
    R -->|nothing found| N[no_answer]
    D --> V[validate<br/>rule checks + LLM grader]
    V -->|passed| F[finalize<br/>answer + sources]
    V -->|failed, info missing,<br/>1st retrieval only| R
    V -->|failed| D
    V -->|failed 3 times| H[needs_review]
    F --> E([END])
    H --> E
    N --> E
```

| Node | Type | Reads | Writes |
|---|---|---|---|
| `intake` | deterministic (Day 12 parser) | `question` | `requirements`, counters |
| `retrieve` | deterministic (BM25 search) | `requirements`, `retrieve_rounds` | `documents`, `retrieve_rounds` |
| `draft` | LLM | `question`, `requirements`, `documents`, `feedback` | `draft`, `attempts` |
| `validate` | rules + LLM grader | `draft`, `documents` | `validation`, `feedback` |
| `finalize` / `needs_review` / `no_answer` | deterministic | `draft`, `validation` | `final_answer`, `status` |

The `path` key uses a **reducer** (`Annotated[list, operator.add]`): each node returns `["its name"]`,
and LangGraph *adds* it to the list instead of replacing it. That records the route every run took.

## Validation and conditional routing

`validate` checks the draft in two layers:
1. **Rule checks (free):**
   - is the answer too short?
   - does it have any citations?
   - does every `[Section, page N]` citation point to an extract that was really retrieved? This catches made-up sources.
2. **LLM grader (only if the rules pass):** returns structured output (Pydantic `Grade`) with `grounded`, `complete`, `relevant` and `missing_information`.

`route_after_validate` then decides the next node:

| Condition | Next node | Why |
|---|---|---|
| all checks passed | `finalize` | done |
| 3 draft attempts used | `needs_review` | stop retrying; a person should check it |
| extracts lack information, first retrieval only | `retrieve` | search again across the whole handbook, more results |
| any other failure | `draft` | rewrite, with the validator's issues added to the prompt |

`route_after_retrieve` sends the run to `no_answer` when the search finds nothing, so the LLM is never asked to answer from empty context.

## Sample runs

`run_samples.py` runs 4 questions and saves the path each one took in `sample_outputs/sample_runs.md`:
- a simple question
- two requirements in one message
- a **demo** where the first draft has its citations removed (`demo_bad_first_draft=True`). Validation fails and routes back to `draft`, which shows the retry path even when the LLM gets it right the first time.
- a question the handbook doesn't cover
