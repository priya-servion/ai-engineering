"""Run a scripted conversation (similar to the one in the video) and save the
results to sample_outputs/: the conversation, a token report and the scratchpad.
"""
from pathlib import Path

from agent import TravelAgent
from llm import LLMClient

OUT = Path(__file__).parent / "sample_outputs"

CONVERSATION = [
    "Hi, I want to plan a beach vacation for two people.",
    "Let's go to Bali. Our budget is around 3,000 USD in total.",
    "When is the best time to go, and what is the weather like in December?",
    "Which area should we stay in? We like good food and a quiet place.",
    "Please make a simple 7-day itinerary for us.",
    "Actually, we changed our mind. Let's do the Greek islands instead.",
    "Which islands would you suggest if we don't want it too expensive?",
    "What does your Greek Islands package include and how much is it?",
    "If we cancel 20 days before departure, how much do we get back?",
    "Can I call your team by phone to book?",
    "Do you also have trips to Iceland?",
    "Remind me, what did we decide so far?",
]


def main():
    OUT.mkdir(exist_ok=True)
    agent = TravelAgent(LLMClient(), scratchpad_path=OUT / "agent_scratchpad.md")

    lines = [f"# Sample conversation\n\nModel: `{agent.llm.model}`  |  "
             f"reducer: threshold {agent.history.threshold_count}, target {agent.history.target_count}\n"]
    for question in CONVERSATION:
        answer, info = agent.ask(question)
        print(f"\n[{info.turn}] You: {question}\nAgent: {answer}")
        lines += [
            f"## Turn {info.turn}",
            f"**User:** {question}\n",
            f"**Agent:** {answer}\n",
            f"- Retrieved: {', '.join(info.sources) or 'nothing'}",
            f"- Tool calls: {'; '.join(info.tool_calls) or 'none'}",
            f"- Prompt tokens: {info.prompt_tokens}, messages in history: {info.messages_in_history}",
        ]
        if info.messages_removed:
            print(f"   >> history reduced: {info.messages_removed} messages summarised")
            lines += [f"- **History reduced:** {info.messages_removed} older messages summarised into:",
                      f"  > {info.summary}"]
        lines.append("")

    (OUT / "conversation.md").write_text("\n".join(lines), encoding="utf-8")
    (OUT / "token_report.md").write_text(token_report(agent), encoding="utf-8")
    print("\n" + token_report(agent))
    print(f"Saved to {OUT}/")


def token_report(agent):
    rows = ["# Token report", "", "| Turn | Prompt tokens | Messages in history | Reduced |", "|---|---|---|---|"]
    for t in agent.turns:
        rows.append(f"| {t.turn} | {t.prompt_tokens} | {t.messages_in_history} | "
                    f"{'yes, -' + str(t.messages_removed) + ' msgs' if t.messages_removed else ''} |")
    # tokens saved = drop in prompt tokens on the turn right after each reduction
    saved = []
    for prev, cur in zip(agent.turns, agent.turns[1:]):
        if prev.messages_removed and prev.prompt_tokens:
            saved.append((prev.prompt_tokens - cur.prompt_tokens) / prev.prompt_tokens * 100)
    rows += ["", f"Reductions: {agent.history.reductions}"]
    if saved:
        rows.append("Tokens saved after each reduction: " + ", ".join(f"{s:.1f}%" for s in saved))
    return "\n".join(rows) + "\n"


if __name__ == "__main__":
    main()
