"""Chat with the travel agent in the terminal.

Commands: /scratchpad  /summary  /quit
"""
from agent import TravelAgent
from llm import LLMClient


def main():
    agent = TravelAgent(LLMClient())
    print("Travel agent ready. Ask about Bali, the Greek islands or Kyoto. /quit to exit.\n")
    while True:
        text = input("You: ").strip()
        if not text:
            continue
        if text == "/quit":
            break
        if text == "/scratchpad":
            print(agent.scratchpad.read())
            continue
        if text == "/summary":
            print(agent.history.summary or "(no summary yet)")
            continue

        answer, info = agent.ask(text)
        print(f"\nAgent: {answer}\n")
        print(f"  [retrieved: {', '.join(info.sources) or 'nothing'}]")
        for call in info.tool_calls:
            print(f"  [tool: {call}]")
        print(f"  [prompt tokens: {info.prompt_tokens}, messages in history: {info.messages_in_history}]")
        if info.messages_removed:
            print(f"  [history reduced: {info.messages_removed} old messages summarised]")
        print()


if __name__ == "__main__":
    main()
