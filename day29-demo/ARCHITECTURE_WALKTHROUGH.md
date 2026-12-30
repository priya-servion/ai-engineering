# Architecture walkthrough (2 minutes)

The talk track for slides 4 and 5. The full design is in `day26-system-design` (HLD, LLD, sequence diagram,
threat model); the code is `day27-capstone`.

```mermaid
flowchart LR
    UI[Web UI / API client] --> API[FastAPI<br>contract + input guard]
    API --> WF[LangGraph workflow]
    WF -->|search| KB[(CXone knowledge base<br>Chroma + MiniLM, keyword fallback)]
    WF -->|stdio, allowlisted| MCP[Day 16 MCP server<br>search_documents, get_checklist]
    WF --> LLM[Groq<br>Llama 70B / 8B]
    API --> DB[(SQLite<br>sessions, history, proposals, documents)]
    API --> CHAT[Chat: rewrite follow-up, search, answer, output guard]
    CHAT --> KB
    CHAT --> LLM
```

## One proposal, step by step

```mermaid
flowchart LR
    A[analyze] -->|requirements found| G[gather: KB search + MCP in parallel]
    A -->|too vague| F[finalize]
    G -->|no requirement matches| F
    G --> D[draft]
    D --> V[validate]
    V -->|unknown source or requirement, once| D
    V --> F
```

## What to say, box by box

1. **FastAPI.** "The front door. Every request and response is a pydantic model, so the UI, the docs page
   and the tests use the same contract. It screens input for prompt injection and masks personal data
   before anything else sees it. Every error comes back the same way, with a request id."
2. **LangGraph workflow.** "A graph, not one big prompt. Analyze turns the text into requirements with ids
   and areas. Gather searches the knowledge base and calls the delivery tools at the same time. Draft writes
   one recommendation per requirement with sources. Validate checks the draft: every requirement covered,
   every source real. If not, it goes back once. Too vague or not about a contact centre: it asks questions
   instead."
3. **RAG.** "CXone guidance split by section, embedded with MiniLM in Chroma. If the vector store fails,
   keyword search answers and the response says so. Documents can be uploaded and deleted through the API."
4. **MCP.** "The day 16 server, unchanged, started over stdio like a real MCP host does. Two read-only tools:
   delivery guides and a project checklist. Only those two may be called."
5. **LLMs.** "Groq: the 70B model drafts, the 8B model rewrites follow-up questions. Every call has a
   timeout and retries, and a rule-based fallback."
6. **Sessions.** "History is in our database, not in the agent. A follow-up like 'what if they don't answer
   it?' is rewritten into a full question before the search."

## Engineering decisions (slide 5)

| Decision | Alternative we didn't take | Why |
|---|---|---|
| Workflow graph with a validate step | One prompt that does everything | Each step can be tested, timed and given a fallback; the model's output is checked by code |
| Reuse day 16 / 21 / 23 by import | Copy the code into the capstone | One place to fix; shows the earlier work is real and reusable |
| MCP over stdio | Call the Python functions directly | Same protocol a real host uses; the server can be replaced without changing the app |
| SQLite + local Chroma | Postgres + a vector database service | Enough for one instance and a demo; day 26 design shows the scaled version |
| Masking before the LLM | Trust the provider | Personal data never leaves the system; found as DEF-01 in day 28 |

## Challenges solved during development

- MCP Python SDK v2 renamed the server and client classes; the client code follows the installed version.
- Keyword search matched off-topic questions ("pizza for a team lunch") through common words; fixed with a
  rule on how many query words must match.
- A gunicorn worker that exits on a missing key makes gunicorn restart it forever (day 25); the config is
  now checked before the server starts.
- Day 28 validation found personal data reaching the LLM, unchecked answers and an MCP call with any tool
  name; all fixed and retested.
