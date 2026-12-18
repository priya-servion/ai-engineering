# CrewAI vs LangGraph for the same 3-agent workflow

## From the video

The video runs the same use case (a stock research team: market data, news researcher,
analyst, report writer) in LangGraph, CrewAI, AutoGen and the OpenAI Agents SDK, with the
same model. My notes:

| Framework | Mental model | Pick it for |
|---|---|---|
| LangGraph | graph: typed shared state, nodes, explicit edges, parallel fan-out / fan-in | control and production: checkpoints, replays, human approval gates, state and memory |
| CrewAI | role-based crew: agents with role / goal / backstory, tasks, sequential by default (hierarchical possible) | the fastest proof of concept, intuitive team design, research pipelines |
| AutoGen | group chat, the LLM picks the next speaker | dynamic / exploratory flows and code execution loops |
| OpenAI Agents SDK | minimal: agents, handoffs, agents as tools, streamed events | simple handoffs with little code, OpenAI ecosystem |

- Latency in his runs went from the OpenAI SDK (fastest) through LangGraph and AutoGen to CrewAI
  (slowest). CrewAI is slower because every task is a reason-act loop with several LLM calls.
  His point: the fastest one doesn't win, the one that does the task best does.
- Ease of learning: CrewAI is the easiest, LangGraph takes the longest.
- Flow control and state: LangGraph is best. Role design: CrewAI is best.
- Why multi-agent at all: one capable model with tools is often enough. Split into several agents
  when a single agent hits context length limits, or you need specialisation or parallelism.
- His learning path: OpenAI SDK (triage + 2 specialists) -> CrewAI (researcher / analyst / writer)
  -> LangGraph (same pipeline as a graph, with a conditional edge, checkpoint and human approval)
  -> observability and evals.

## The same workflow in both

| Concept | LangGraph (`langgraph_team.py`) | CrewAI (`crewai_team.py`) |
|---|---|---|
| Agent | a node function + system prompt built from `roles.py` | `Agent(role, goal, backstory, tools, llm)` |
| Task | the prompt inside the node | `Task(description, expected_output, agent, output_pydantic)` |
| Order | `add_edge` analyst -> researcher -> reviewer | `Crew(tasks=[...], process=Process.sequential)` |
| Handoff | node returns a dict, the state is the handoff | `Task(context=[previous tasks])` |
| Shared context | `TeamState` TypedDict, reducers for lists / counters | task outputs injected into later prompts, `kickoff(inputs=...)` |
| Structured output | `llm.with_structured_output(Model)` | `output_pydantic=Model` |
| Tool use | the node calls the search function for each search topic, then one LLM call | the agent gets a `@tool` and decides when / how often to call it (ReAct loop) |
| Reviewer sends work back | one `add_conditional_edges` from reviewer to researcher | not in a sequential crew: a Python loop runs a second crew (CrewAI Flows would be the built-in way) |
| Counting calls and tokens | added up in the state from `usage_metadata` | `crew_output.token_usage` |

## What I noticed building it

**CrewAI**
- + Very quick to write. The role / goal / backstory format makes you think about each agent's
  job, and the code reads like the team description.
- + Tool use is built in: give the agent a tool and it searches on its own, also follow-up searches.
- + `output_pydantic` and `context=[...]` make typed handoffs easy.
- - Less control: how many LLM calls a task takes depends on the agent's reasoning loop, which makes
  time and cost harder to predict.
- - No loop-back in a sequential crew. The revision step had to go outside the crew.
- - More hidden prompting: CrewAI wraps my text in its own prompt, so when something goes wrong
  it takes longer to see why. `verbose=True` helps.
- - Heavier install, and it sends anonymous telemetry unless you switch it off (done in the code).

**LangGraph**
- + Everything is explicit: what runs, in which order, what is passed. The revision loop is one
  conditional edge, and a max-revision rule is one `if`.
- + Predictable cost here: exactly 3 LLM calls, or 5 with one revision.
- + Easy to add what we did on days 13-14: checkpointer, `interrupt()` for human approval,
  streaming of each step, retries.
- + Easy to debug: print or inspect the state after every node.
- - More code to write and more concepts (state, reducers, edges) before the first run.
- - No built-in idea of "role", I build the prompt myself.
- - The researcher here does not choose its searches. That is more predictable but less flexible.
  For a free agent loop in LangGraph you would add a tool node or `create_agent`.

## Trade-offs

| | LangGraph | CrewAI |
|---|---|---|
| Flexibility | any shape: loops, branches, parallel, sub-graphs | sequential or hierarchical, loops via Flows |
| Implementation effort | higher | lower |
| Control over execution | full | partly given to the agent loop |
| Debugging | state after every node, LangSmith | verbose logs, harder to see the exact prompts |
| Cost / latency predictability | high | lower (ReAct loops) |
| Scalability to production | checkpointing, human-in-the-loop, streaming built in | fine for pipelines, needs Flows for complex control |
| Learning curve | steeper | gentle |

Measured time, LLM calls and tokens for my runs: `sample_outputs/comparison.md`
(written by `run_compare.py`).

## Recommendation

- **Prototype or demo, mostly linear "team" work** (research -> write -> review): CrewAI. You get a
  working crew in an hour and the role design is easy to explain to a customer.
- **Customer-facing or production workflow**: LangGraph. Our projects need approval steps,
  retries, a limit on cost and an audit trail of each step, and those are first-class in LangGraph.
- What I'd do on a real project: sketch the agents and tasks in CrewAI to agree on the roles with
  the customer, then build the real thing in LangGraph with the same role text (like `roles.py`
  here), adding the checkpointer and human approval from day 14.
