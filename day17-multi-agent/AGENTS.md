# Day 17 - Agent roles, tasks and handoffs

The use case: a customer sends a short request for an AI project. Three agents turn it into
implementation recommendations that a delivery team could start from.

## Roles

| Agent | Role | Goal | Tools | Output (handoff) |
|---|---|---|---|---|
| 1 | Requirement Analyst | Turn the request into a structured specification | none | `RequirementSpec` |
| 2 | Technical Researcher | Find guidance in the internal delivery docs for every requirement, with sources | `search_delivery_docs` (keyword search over `knowledge/docs/`) | `ResearchNotes` |
| 3 | Solution Reviewer | Check coverage, constraints and sources, approve or send back | none | `ReviewReport` |

Full role / goal / backstory text and the task descriptions are in `roles.py`. Both frameworks
import them from there, so both teams get exactly the same instructions.

## Tasks

| Task | Agent | Input | Expected output |
|---|---|---|---|
| Analysis | Requirement Analyst | the customer request | summary, users, functional requirements, constraints, open questions, 3-5 search topics |
| Research | Technical Researcher | the spec (+ reviewer feedback on a revision) | one finding per requirement / constraint with a `document#section` source, plus gaps |
| Review | Solution Reviewer | request + spec + findings | verdict (`approved` / `needs_changes`), score 1-10, coverage per requirement, issues, feedback |

## Handoffs and shared context

```mermaid
flowchart LR
    R([Customer request]) --> A[Requirement Analyst]
    A -- RequirementSpec --> B[Researcher]
    B -- ResearchNotes --> C[Reviewer]
    C -- approved --> F([Consolidated report])
    C -- needs_changes + feedback<br/>max 1 time --> B
    B <-.-> K[(knowledge/docs)]
```

The handoffs are typed. Each agent returns a Pydantic model (`schemas.py`), not free text, so
the next agent gets fields it can rely on, e.g. the researcher loops over `spec.search_topics`
and the reviewer checks every item of `spec.functional_requirements`.

What each agent can see:

| | request | spec | findings | review feedback |
|---|---|---|---|---|
| Requirement Analyst | yes | writes it | - | - |
| Researcher | via the spec | yes | writes it (sees its old one on a revision) | on a revision |
| Reviewer | yes | yes | yes | writes it |

How that shared context is kept:

- **LangGraph**: one `TeamState` dict that every node reads from and writes to. `handoffs`,
  `llm_calls` and `tokens` use an `operator.add` reducer, so every node appends to them.
- **CrewAI**: `Task(context=[...])`. The research task lists the analysis task as context, the
  review task lists both, and CrewAI puts those outputs into the prompt. The `{request}` placeholder
  is filled from `crew.kickoff(inputs=...)`.

## Consolidated output

`report.py` builds one markdown report from the three results: specification, recommendation
table with sources, review table, issues, open questions for the customer and run details
(time, LLM calls, tokens, handoff chain). Both frameworks end in the same function, so the
reports can be put side by side.
