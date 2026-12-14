# The interrupt example from the lecture.
# interrupt() works like input(): the node stops there, the value is saved by the checkpointer,
# and the graph continues later when we resume it with Command(resume=...).
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, MessagesState, StateGraph
from langgraph.types import Command, interrupt


def human_node(state: MessagesState):
    value = interrupt(f"What should I say in response to {state['messages']}")
    return {"messages": [AIMessage(content=value)]}


builder = StateGraph(MessagesState)
builder.add_node("human_node", human_node)
builder.set_entry_point("human_node")
builder.add_edge("human_node", END)

checkpointer = InMemorySaver()  # interrupt needs a checkpointer - that's where the paused state lives
graph = builder.compile(checkpointer=checkpointer)

config = {"configurable": {"thread_id": "1"}}
graph.invoke({"messages": [{"role": "user", "content": "hi!"}]}, config)

# The run is paused. The state has our message, and one task with one interrupt
state = graph.get_state(config)
print("values:", state.values)
print("next:", state.next)
for task in state.tasks:
    print("interrupt:", task.interrupts[0].value)

# Resume: the value we pass is what interrupt() returns inside the node
graph.invoke(Command(resume="how is it going?"), config)
print("\nafter resume:")
for m in graph.get_state(config).values["messages"]:
    print(f"  {m.type}: {m.content}")
