# Agent workflow design

A travel planning assistant for a fictional agency, Wanderly Travel. It answers
questions about three destinations (Bali, the Greek islands, Kyoto) and the
agency's booking policies, and helps the user plan a trip.

## 1. Context plan

Following the three planning steps from the lesson:

**Define the result.** The user ends up with a destination, a rough plan and
correct answers about prices, weather and policies, all based on the
agency's own information and never made up.

**Map the context.** What the agent needs to do that:

| Context type | In this agent | Static / dynamic |
|---|---|---|
| Instructions | System prompt in `agent.py` (role, rules, when to use tools) | static |
| Knowledge (RAG) | Sections of `knowledge/*.md`, retrieved per question | dynamic |
| Tools | `read_scratchpad`, `update_user_preference`, `log_completed_task` | static list |
| Conversation history | Recent user/assistant/tool messages | dynamic, grows |
| Memory / user preferences | Scratchpad file: destination, budget, dates, completed tasks | dynamic |

**Build the context pipelines.** How each piece gets into the prompt:

- Knowledge: `retriever.py` splits the markdown into sections and ranks them
  with BM25. The top 3 go into the prompt on each turn and are not stored in
  the history, so old search results don't pile up.
- Preferences: the model saves them with tools; `scratchpad.py` validates and
  writes them to `agent_scratchpad.md`.
- History: `history.py` keeps recent messages and summarises older ones.

## 2. Flow of one turn

```mermaid
flowchart TD
    U[User message] --> Q[Build search query<br/>message + saved destination]
    Q --> R[Retriever: BM25 over knowledge/*.md<br/>top 3 sections]
    R --> C[Assemble context]
    I[Instructions] --> C
    S[Summary of older chat] --> C
    H[Recent history] --> C
    C --> L[LLM call with tools]
    L -->|tool call| T[Run tool<br/>scratchpad read / update / log]
    T -->|validated result| H
    T --> L
    L -->|final answer| A[Answer to user]
    A --> Red{History over 15 messages?}
    Red -->|yes| Sum[Summarise older messages<br/>keep about 6 recent]
    Red -->|no| Done[Wait for next message]
    Sum --> Done
```

## 3. Context strategies used

| Strategy (from the lesson) | How it's done here |
|---|---|
| Agent scratchpad | `agent_scratchpad.md` keeps preferences and completed tasks outside the context window; the agent reads it with a tool when it needs it |
| Memory | Preferences in the scratchpad survive history summarisation, so the agent doesn't ask again |
| Compressing context | Summarisation when history passes 15 messages (target 6); if the summary call fails, old messages are just pruned |
| Context optimisation | Only the top 3 relevant sections are sent, never the whole knowledge base; retrieved text isn't kept in history |

## 4. Common issues and how this design handles them

- **Context poisoning** (wrong information entering the context and being
  reused): preferences are validated before they are saved. Unknown keys and
  destinations we have no guide for are rejected, so a made-up destination
  never reaches the scratchpad. The prompt also forbids inventing hotels,
  prices or policies.
- **Context confusion** (too much or overlapping information, e.g. too many
  tools): the agent has only three tools with distinct descriptions, and only
  the most relevant knowledge sections are included. With many tools, the
  lesson's fix is "tool loadout": retrieve only the relevant tools per query.
- **Follow-up questions** ("what's the weather like?"): the saved destination
  is added to the search query so retrieval still finds the right section.
