# LangGraph basics - the example from the lecture.
# State = the shared notebook passed from node to node
# Node  = a plain Python function: takes the state, returns an update (dict)
# Edge  = the arrow that decides which node runs next
from typing import TypedDict

from langgraph.graph import END, START, StateGraph


class State(TypedDict):
    text: str
    steps: int


def shout(state: State) -> dict:
    _text = str(state["text"]).upper()
    _steps = state["steps"] + 1
    return {"text": _text, "steps": _steps}


def excite(state: State) -> dict:
    _text = str(state["text"]) + " !!!"
    _steps = state["steps"] + 1
    return {"text": _text, "steps": _steps}


builder = StateGraph(State)
builder.add_node("shout", shout)
builder.add_node("excite", excite)

builder.add_edge(START, "shout")
builder.add_edge("shout", "excite")
builder.add_edge("excite", END)

graph = builder.compile()

# Look at the graph (draw_ascii needs the grandalf package)
try:
    print(graph.get_graph().draw_ascii())
except ImportError:
    print(graph.get_graph().draw_mermaid())

initial_state = {"text": "hello graph", "steps": 0}

# invoke -> only the final state
output = graph.invoke(initial_state)
print("invoke:", output)

# stream_mode="values" -> the full state after every node
print("\nstream values:")
for value in graph.stream(initial_state, stream_mode="values"):
    print(value)

# stream_mode="updates" -> only what each node changed
print("\nstream updates:")
for update in graph.stream(initial_state, stream_mode="updates"):
    print(update)
