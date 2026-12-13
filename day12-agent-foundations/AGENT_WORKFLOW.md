# Day 12 - Agent workflow and notes

## The agent

An HR helpdesk agent for Acme Corp. An employee writes a request in their own words.
The agent works out what is being asked, searches the handbook for each part, and
replies with one combined answer with sources.

| Tool | What it does | Why the agent needs it |
|---|---|---|
| `parse_requirements` | Splits the request into separate requirements, each with a topic (leave, remote_work, it_security, expenses) and details: amounts, durations, places | Planning. A request like "work from Spain for two weeks **and** buy a 700 EUR monitor" is two jobs |
| `search_documents` | Keyword (BM25) search over the handbook sections, optionally narrowed to a topic, and returns section + page | The model has never seen the handbook. It can only answer from what the tool returns |

## The loop

```mermaid
flowchart TD
    U[Employee request] --> L[Message list:<br/>system prompt + request]
    L --> M{Model}
    M -- asks for a tool --> T[Our code runs the tool]
    T --> R[Tool result added<br/>to the message list]
    R --> M
    M -- asks for nothing --> A[Final answer with sources]
    M -. more than 20 steps .-> S[Stop - step cap]
```

An example run for "work from Spain for two weeks and buy a 700 EUR monitor":

```mermaid
sequenceDiagram
    participant U as Employee
    participant A as Agent loop
    participant M as Model
    participant P as parse_requirements
    participant D as search_documents
    U->>A: request
    A->>M: system + request
    M-->>A: call parse_requirements
    A->>P: run
    P-->>A: 2 requirements (remote_work, expenses)
    A->>M: list + parsed requirements
    M-->>A: call search_documents (remote_work) and search_documents (expenses)
    A->>D: run both
    D-->>A: Remote Work p2, Expense Claims p3
    A->>M: list + both sections
    M-->>A: no tool call -> combined answer
    A->>U: answer with [section, page] sources
```

## What I took from the lecture

- **An agent is a model called in a loop.** The model only *asks* for a tool. Our program runs it, adds the result to the list and calls the model again, until the model asks for nothing. `agent_from_scratch.py` is exactly that, with no library. The log line `[tool ran]` only appears when our code really runs a tool.
- **The model keeps nothing between requests.** The state is the message list, and the whole list is sent again on every request. That's why the token count grows with every step: `agent_from_scratch.py` prints the tokens per request.
- **Tools are described in plain text:** a name, one sentence on what it does, and what it needs. By hand that's the `TOOLS` JSON. LangChain builds the same description from the function name, type hints and docstring.
- **LangChain doesn't add anything clever.** `create_agent` is the same loop, already built, and changing model provider is a one-line change (`groq:...` or `ollama:...`).
- **The loop stops when the model stops asking, not when the job is done.** So the system prompt tells it when to use each tool, and to finish with one answer per requirement.
- **Cap the steps.** `recursion_limit=20`, or `max_requests` in the version by hand, stops a confused agent before it burns money.

## Workflow vs agent

| | Workflow | This agent |
|---|---|---|
| Path | Fixed in code: always parse → search → answer | The model decides at each step |
| "Hi, what can you do?" | Would still parse and search | Answers directly, no tool calls |
| Simple question | Would still run the parser | Goes straight to `search_documents` |
| Two needs in one message | Same fixed path | Parses, then searches once per requirement |

`run_samples.py` runs each of these cases and saves them in `sample_outputs/sample_runs.md`.

## Limits and next steps (later parts of the video)

- Every request carries the whole list, so long jobs get expensive. The video's fix is subagents (Deep Agents).
- State is only in memory. A crash loses the run. LangGraph with a checkpointer saves every step.
- The tools here only read. If they wrote something, like booking leave, they'd need a human approval step (middleware) and idempotent tools.
- `search_documents` is keyword search. The Day 11 vector search with a relevance threshold could replace it.
