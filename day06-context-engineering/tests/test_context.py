"""Tests run with a fake LLM, so no model or network is needed."""
import json

from agent import KNOWLEDGE_DIR, TravelAgent
from history import ChatHistoryReducer
from retriever import Retriever
from scratchpad import Scratchpad


class FakeLLM:
    """Plays back scripted replies and records every context it was given."""

    model = "fake"

    def __init__(self, replies=()):
        self.replies = list(replies)
        self.calls = []

    def complete(self, messages, tools=None, temperature=0.3):
        self.calls.append(messages)
        reply = self.replies.pop(0) if self.replies else "ok"
        if isinstance(reply, dict):
            return reply, 100
        return {"role": "assistant", "content": reply}, 100


def tool_call(name, **args):
    return {"role": "assistant", "content": "", "tool_calls": [
        {"id": f"call_{name}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}
    ]}


# --- retrieval ---

def test_retriever_finds_the_right_section():
    top = Retriever(KNOWLEDGE_DIR).search("cancel 20 days before departure refund")
    assert top[0][1].title == "Booking and cancellation policies > Cancellation"


def test_retriever_weather_question_for_bali():
    top = Retriever(KNOWLEDGE_DIR).search("weather in december bali")
    assert top[0][1].title.startswith("Bali") and "weather" in top[0][1].title.lower()


def test_retriever_returns_nothing_for_unrelated_query():
    assert Retriever(KNOWLEDGE_DIR).search("iceland northern lights") == []


# --- scratchpad ---

def test_scratchpad_saves_and_validates(tmp_path):
    pad = Scratchpad(tmp_path / "pad.md", known_destinations=["bali"])
    assert pad.update_preference("destination", "Bali").startswith("Saved")
    assert pad.update_preference("destination", "Iceland").startswith("Rejected")
    assert pad.update_preference("favourite_colour", "blue").startswith("Rejected")
    pad.log_task("Created Bali itinerary")
    text = (tmp_path / "pad.md").read_text()
    assert "destination: Bali" in text and "Created Bali itinerary" in text and "Iceland" not in text


# --- history reduction ---

def test_history_is_summarised_after_threshold():
    llm = FakeLLM(["User wants a Bali beach trip for two."])
    history = ChatHistoryReducer(llm, target_count=4, threshold_count=6)
    for i in range(4):
        history.add({"role": "user", "content": f"question {i}"})
        history.add({"role": "assistant", "content": f"answer {i}"})
    removed = history.reduce()
    assert removed == 4 and len(history.messages) == 4
    assert history.messages[0]["role"] == "user"
    assert history.summary == "User wants a Bali beach trip for two."


def test_history_falls_back_to_pruning_if_summary_fails():
    class BrokenLLM:
        def complete(self, *a, **k):
            raise ConnectionError("down")

    history = ChatHistoryReducer(BrokenLLM(), target_count=2, threshold_count=3)
    for i in range(3):
        history.add({"role": "user", "content": f"q{i}"})
        history.add({"role": "assistant", "content": f"a{i}"})
    assert history.reduce() == 4 and len(history.messages) == 2


def test_reduction_does_not_split_tool_calls():
    history = ChatHistoryReducer(FakeLLM(["summary"]), target_count=3, threshold_count=4)
    history.add({"role": "user", "content": "q1"})
    history.add(tool_call("read_scratchpad"))
    history.add({"role": "tool", "tool_call_id": "call_read_scratchpad", "content": "empty"})
    history.add({"role": "assistant", "content": "a1"})
    history.add({"role": "user", "content": "q2"})
    history.add({"role": "assistant", "content": "a2"})
    history.reduce()
    assert history.messages[0] == {"role": "user", "content": "q2"}


# --- agent ---

def test_agent_puts_retrieved_knowledge_in_context(tmp_path):
    llm = FakeLLM(["The dry season is April to October."])
    agent = TravelAgent(llm, scratchpad_path=tmp_path / "pad.md")
    answer, info = agent.ask("When is the best time to visit Bali?")
    context = "\n".join(m["content"] for m in llm.calls[0] if m["role"] == "system")
    assert "April to October" in context
    assert info.sources[0].startswith("Bali, Indonesia > Best time")


def test_agent_runs_tools_and_uses_saved_destination(tmp_path):
    llm = FakeLLM([
        tool_call("update_user_preference", key="destination", value="Bali"),
        "Bali it is!",
        "It's the wet season, with short afternoon showers.",
    ])
    agent = TravelAgent(llm, scratchpad_path=tmp_path / "pad.md")
    answer, info = agent.ask("Let's go to Bali")
    assert answer == "Bali it is!"
    assert "Saved destination = Bali" in info.tool_calls[0]
    # follow-up doesn't say "Bali", the saved preference is added to the search
    _, info2 = agent.ask("What is the weather like in December?")
    assert info2.sources[0].startswith("Bali")


def test_agent_reduces_history_in_a_long_chat(tmp_path):
    agent = TravelAgent(FakeLLM(), scratchpad_path=tmp_path / "pad.md", target_count=4, threshold_count=8)
    for i in range(6):
        agent.ask(f"question {i} about Bali")
    assert agent.history.reductions >= 1
    assert len(agent.history.messages) <= 8
