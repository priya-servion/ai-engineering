"""Travel planning agent that puts together its context on every turn from:

  instructions   - the system prompt below (static)
  summary        - compressed older chat history (history.py)
  knowledge      - top sections retrieved from knowledge/ (retriever.py)
  history        - the recent messages
  tools          - scratchpad tools for preferences and completed tasks
"""
import json
from dataclasses import dataclass
from pathlib import Path

from history import ChatHistoryReducer
from retriever import Retriever
from scratchpad import Scratchpad

KNOWLEDGE_DIR = Path(__file__).parent / "knowledge"

INSTRUCTIONS = """You are a travel planning assistant for Wanderly Travel.

How to work:
1. If you don't know the user's preferences, call read_scratchpad first.
2. When the user tells you a destination, budget, dates, number of travellers
   or interests, save it with update_user_preference.
3. When you finish a task for the user (for example an itinerary or a price
   estimate), record it with log_completed_task.
4. Answer questions about destinations, weather, prices, packages and booking
   policies ONLY from the Knowledge section. If it isn't there, say you don't
   have that information. Never invent hotels, prices or policies.
5. Keep answers short and practical, under 150 words."""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "read_scratchpad",
            "description": "Read the saved user preferences and the tasks already completed in this session.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_user_preference",
            "description": "Save one user travel preference to the scratchpad.",
            "parameters": {
                "type": "object",
                "properties": {
                    "key": {"type": "string", "enum": ["destination", "budget", "dates", "travellers", "interests"]},
                    "value": {"type": "string"},
                },
                "required": ["key", "value"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "log_completed_task",
            "description": "Record a task you have completed for the user, e.g. 'Created 7-day Bali itinerary'.",
            "parameters": {
                "type": "object",
                "properties": {"task": {"type": "string"}},
                "required": ["task"],
            },
        },
    },
]


@dataclass
class TurnInfo:
    turn: int
    sources: list
    tool_calls: list
    prompt_tokens: int
    messages_in_history: int
    messages_removed: int = 0
    summary: str = ""


class TravelAgent:
    def __init__(self, llm, scratchpad_path="agent_scratchpad.md", target_count=6,
                 threshold_count=15, top_k=3, max_steps=4):
        self.llm = llm
        self.retriever = Retriever(KNOWLEDGE_DIR)
        self.scratchpad = Scratchpad(scratchpad_path, known_destinations=["bali", "greek", "santorini", "naxos", "milos", "crete", "kyoto"])
        self.history = ChatHistoryReducer(llm, target_count, threshold_count)
        self.top_k = top_k
        self.max_steps = max_steps
        self.turns = []

    def retrieve(self, user_text):
        # Follow-ups like "what's the weather like?" don't name the place,
        # so add the saved destination to the search query.
        query = user_text
        destination = self.scratchpad.preferences.get("destination")
        if destination:
            query += " " + destination[0]
        return self.retriever.search(query, top_k=self.top_k)

    def build_context(self, results):
        messages = [{"role": "system", "content": INSTRUCTIONS}]
        if self.history.summary:
            messages.append({"role": "system", "content": "Summary of the earlier conversation:\n" + self.history.summary})
        if results:
            knowledge = "\n\n".join(f"[{chunk.title}]\n{chunk.text}" for _, chunk in results)
        else:
            knowledge = "(nothing relevant found)"
        messages.append({"role": "system", "content": "Knowledge:\n" + knowledge})
        # retrieved text is not stored in the history, it is fetched fresh every turn
        return messages + self.history.messages

    def run_tool(self, name, arguments):
        try:
            args = json.loads(arguments or "{}")
            if name == "read_scratchpad":
                return self.scratchpad.read()
            if name == "update_user_preference":
                return self.scratchpad.update_preference(args["key"], args["value"])
            if name == "log_completed_task":
                return self.scratchpad.log_task(args["task"])
            return f"Unknown tool: {name}"
        except (json.JSONDecodeError, KeyError) as exc:
            return f"Tool error: {exc}"

    def ask(self, user_text):
        self.history.add({"role": "user", "content": user_text})
        results = self.retrieve(user_text)
        tool_calls, prompt_tokens, reply = [], 0, None

        for _ in range(self.max_steps):
            reply, prompt_tokens = self.llm.complete(self.build_context(results), tools=TOOLS)
            self.history.add(reply)
            if not reply.get("tool_calls"):
                break
            for call in reply["tool_calls"]:
                fn = call["function"]
                result = self.run_tool(fn["name"], fn["arguments"])
                tool_calls.append(f"{fn['name']}({fn['arguments']}) -> {result.splitlines()[0]}")
                self.history.add({"role": "tool", "tool_call_id": call["id"], "content": result})

        if reply.get("tool_calls"):
            # ran out of steps while still calling tools
            reply = {"role": "assistant", "content": "Sorry, I couldn't finish that. Could you rephrase?"}
            self.history.add(reply)

        info = TurnInfo(
            turn=len(self.turns) + 1,
            sources=[f"{chunk.title} ({score:.1f})" for score, chunk in results],
            tool_calls=tool_calls,
            prompt_tokens=prompt_tokens,
            messages_in_history=len(self.history.messages),
        )
        removed = self.history.reduce()
        if removed:
            info.messages_removed = removed
            info.summary = self.history.summary
        self.turns.append(info)
        return reply["content"], info
