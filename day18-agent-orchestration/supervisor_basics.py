"""Supervisor multi-agent architecture from the video: a supervisor and three workers
(researcher, analyst, writer). The supervisor picks the next worker at every step,
workers report back to it, and it decides when the task is finished.

The video uses the OpenAI client with gpt-4o-mini. Groq has an OpenAI-compatible API,
so the same client works with base_url pointing to Groq.

    python supervisor_basics.py
"""
import json
import os
import operator
from typing import Annotated, TypedDict

from dotenv import load_dotenv
from langgraph.graph import END, StateGraph
from openai import OpenAI

load_dotenv()

client = OpenAI(api_key=os.getenv("GROQ_API_KEY"), base_url="https://api.groq.com/openai/v1")
MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
MAX_ITERATIONS = 6

# 1. each worker role is just a system prompt
WORKERS = {
    "researcher": "You are a researcher. Gather the key facts, options and numbers relevant to the question. "
                  "Be factual and brief.",
    "analyst": "You are an analyst. Study the research, compare the options, and list pros, cons and trade-offs "
               "for the situation described.",
    "writer": "You are a writer. Summarise the research and the analysis into a short, clear recommendation "
              "for a decision maker.",
}


# 2. the state shared by the supervisor and the workers
class State(TypedDict):
    messages: Annotated[list, operator.add]  # every message exchanged
    next: str                                # next worker to call, or FINISH
    iterations: int                          # rounds between supervisor and workers


# 3. the supervisor
def supervisor(state: State):
    history = "\n\n".join(f"[{m['name']}]: {m['content']}" for m in state["messages"])
    decision_prompt = (
        "You are a supervisor managing these workers: " + ", ".join(WORKERS) + ".\n"
        "Given the conversation so far, decide which worker should act next, or FINISH if the task is done.\n"
        'Respond only with JSON like {"next": "researcher"} or {"next": "FINISH"}.\n\n'
        f"Conversation:\n{history}"
    )
    if state["iterations"] >= MAX_ITERATIONS:  # don't let it loop forever
        return {"next": "FINISH"}

    response = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": decision_prompt}],
        response_format={"type": "json_object"},
        temperature=0,
    )
    decision = json.loads(response.choices[0].message.content)
    nxt = decision.get("next", "FINISH")
    if nxt not in WORKERS:
        nxt = "FINISH"
    print(f"[supervisor] round {state['iterations'] + 1}: next -> {nxt}")
    return {"next": nxt, "iterations": state["iterations"] + 1}


# 4. the workers
def make_worker(name):
    def worker(state: State):
        task = "\n\n".join(f"[{m['name']}]: {m['content']}" for m in state["messages"])
        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": WORKERS[name]},
                {"role": "user", "content": task},
            ],
            temperature=0,
        )
        content = response.choices[0].message.content
        print(f"[{name}] done ({len(content)} chars)")
        return {"messages": [{"name": name, "content": content}]}
    return worker


# 5. the graph
graph = StateGraph(State)
graph.add_node("supervisor", supervisor)
for worker_name in WORKERS:
    graph.add_node(worker_name, make_worker(worker_name))


def route(state: State):
    return END if state["next"] == "FINISH" else state["next"]


graph.add_conditional_edges("supervisor", route, {**{w: w for w in WORKERS}, END: END})
for worker_name in WORKERS:
    graph.add_edge(worker_name, "supervisor")   # every worker reports back
graph.set_entry_point("supervisor")
app = graph.compile()


if __name__ == "__main__":
    question = "Should a 50-person startup adopt a vector database or stick to Postgres + pgvector?"
    result = app.invoke({"messages": [{"name": "user", "content": question}], "next": "", "iterations": 0})
    print("\n===== final answer =====\n")
    print(result["messages"][-1]["content"])
