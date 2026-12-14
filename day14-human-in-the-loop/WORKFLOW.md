# Day 14 - Human-in-the-loop notes

## What I took from the lecture

- LangGraph is good at human-in-the-loop because of its **persistence layer**. With a checkpointer, the graph state is saved after every step, so a run can stop anywhere and resume any time later, even days later, from the exact same state.
- `interrupt(value)` works like Python's `input()`, but it also works in production. The node stops there, `value` is saved with the checkpoint and shown to the person. Later the graph is invoked again with `Command(resume=answer)`, and `answer` becomes the return value of `interrupt()`.
- Interrupt **needs a checkpointer** and a `thread_id` in the config. The thread id is what you resume.
- `graph.get_state(config)` shows the paused run: `state.values`, `state.next`, and `state.tasks[...].interrupts` with the value passed to `interrupt()`.
- Common patterns:
  - approve or reject, then route to different nodes
  - review and edit the state
  - review tool calls before they run
  - a human node in multi-agent conversations

`interrupt_basics.py` is the lecture's example: one `human_node`, `MessagesState`, `InMemorySaver`, and resuming with "how is it going?".

## The workflow

The Day 13 graph (intake → retrieve → generate → validate), now generating **implementation recommendations**
for a project request, with a human approval checkpoint before anything is accepted.
The knowledge source is `knowledge/playbook.md`, my notes from the earlier days.

```mermaid
flowchart TD
    S([START]) --> I[intake<br/>LLM extracts requirements<br/>fallback: raw text]
    I --> R[retrieve<br/>playbook sections]
    R --> G[recommend<br/>LLM, 3 tries with backoff]
    G -->|ok| V[validate<br/>rule checks]
    G -->|failed 3 times| E[[handle_error<br/>interrupt: retry / cancel]]
    E -->|retry| G
    E -->|cancel| X[failed]
    V -->|issues, auto retry ≤ 2| G
    V -->|clean or out of retries| H[[human_review<br/>interrupt: approve / reject / changes]]
    H -->|approve| F[finalize<br/>show approved recommendations]
    H -->|changes + feedback| G
    H -->|reject + feedback| G
    H -->|3rd reject/change| J[rejected]
    F --> T([END])
    J --> T
    X --> T
```

Double-bordered nodes pause the run with `interrupt()`.

## Approval checkpoint

`human_review` sends this to the reviewer: the requirements, the recommendations, any automatic-check warnings, and the options.
The reviewer answers with `{"action": "approve" | "reject" | "changes", "feedback": "...", "reviewer": "name"}`.

| Answer | What happens |
|---|---|
| `approve` | → `finalize`, which shows the approved recommendations and who approved them |
| `changes` + feedback | → `recommend` revises the **same** recommendations using the feedback |
| `reject` + feedback | → `recommend` proposes a **different** approach; the rejected one is shown as rejected |
| anything else, or no feedback | `interrupt()` is called again with a correction message; the run stays paused |
| 3 rounds without approval | → `rejected`; the workflow stops instead of looping forever |

Every reviewer comment is kept in `feedback` (a list with an `operator.add` reducer), so the history of decisions stays with the run.

**Why `human_review` is its own node:** when a run resumes, LangGraph re-runs the paused node from the start.
If the LLM call were in the same node as `interrupt()`, it would run again on every resume.
With separate nodes, `recommend` runs once and only the cheap review node is replayed.

## Retry and error handling

| Problem | Handling |
|---|---|
| LLM call fails (rate limit, timeout, bad JSON) | `call_structured` tries 3 times with backoff (0.5s, 1s, 1.5s) |
| Intake LLM still fails | Fallback path: use the raw request text as the goal, and the run continues |
| Recommend LLM still fails | → `handle_error` pauses and asks the operator to retry or cancel |
| Recommendations fail the rule checks (count, vague, cites a section that wasn't retrieved) | Automatic retry with the issues in the prompt, up to 2 times. After that the person sees them with warnings |
| Human rejects / requests changes | Retry with feedback, up to 3 rounds |

## Workflow resumption

- `run_demo.py` uses `InMemorySaver`: the pause and resume happen in one process.
- `review_cli.py` uses `SqliteSaver` (`checkpoints.db`). Start a run, close the terminal while it waits for approval, and run `python review_cli.py --thread <id>` later. It picks up at the same question, because the paused state is in the database, not in memory.
