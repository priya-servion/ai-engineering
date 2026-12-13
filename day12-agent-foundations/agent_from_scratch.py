"""The agent by hand, like the first half of the video: no agent library at all.

- one request to the model is plain JSON over HTTP (only the Python standard library)
- the tools are described to the model by hand: name, one sentence, what it needs
- the loop: send the list -> model asks for a tool -> our code runs it -> add result -> send again
  until the model asks for nothing

    python agent_from_scratch.py "How many days of annual leave do I get?"
"""
import json
import os
import sys
import urllib.request

from dotenv import load_dotenv

from tools import TOOL_LOG, run_tool

load_dotenv()

# Groq and Ollama both speak the OpenAI chat format
if os.getenv("LLM_PROVIDER", "groq").lower() == "ollama":
    BASE_URL, API_KEY, MODEL = "http://localhost:11434/v1", "ollama", os.getenv("OLLAMA_MODEL", "llama3.2")
else:
    BASE_URL, API_KEY = "https://api.groq.com/openai/v1", os.getenv("GROQ_API_KEY", "")
    MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

SYSTEM = """You are the HR helpdesk agent of Acme Corp. You answer employee questions from the employee handbook.
- If the request has more than one need, call parse_requirements first, then search_documents once per requirement.
- For a single simple question, call search_documents directly.
- For greetings or questions about yourself, answer without any tool.
- Answer only from search results and cite them like [Remote Work, page 2].
- If the search finds nothing for a requirement, say the handbook doesn't cover it. Never guess.
- Finish with one combined answer: one short point per requirement."""

# The tool descriptions, written by hand
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "parse_requirements",
            "description": "Split an employee request into separate requirements, each with a topic "
                           "(leave, remote_work, it_security, expenses, general) and details like amounts and durations.",
            "parameters": {
                "type": "object",
                "properties": {"request": {"type": "string", "description": "The employee's full request"}},
                "required": ["request"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_documents",
            "description": "Search the Acme employee handbook and return the best matching sections with page numbers.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "What to look for"},
                    "topic": {"type": "string", "enum": ["leave", "remote_work", "it_security", "expenses", "general"],
                              "description": "Optional topic from parse_requirements, narrows the search"},
                },
                "required": ["query"],
            },
        },
    },
]


def call_model(messages):
    """One request: the model name, the whole list of messages and the tools."""
    body = json.dumps({"model": MODEL, "messages": messages, "tools": TOOLS, "temperature": 0}).encode()
    request = urllib.request.Request(
        f"{BASE_URL}/chat/completions",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {API_KEY}"},
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read())


def run_agent(question, max_requests=10):
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    for n in range(1, max_requests + 1):
        reply = call_model(messages)
        message = reply["choices"][0]["message"]
        usage = reply.get("usage", {})
        print(f"request {n}: {len(messages)} messages sent, tokens in={usage.get('prompt_tokens')} "
              f"out={usage.get('completion_tokens')}, finish_reason={reply['choices'][0]['finish_reason']}")

        messages.append({"role": "assistant", "content": message.get("content"),
                         **({"tool_calls": message["tool_calls"]} if message.get("tool_calls") else {})})
        if not message.get("tool_calls"):  # the model asks for nothing -> that's the answer
            return message["content"], messages

        for call in message["tool_calls"]:  # the model asked, our code does the work
            args = json.loads(call["function"]["arguments"] or "{}")
            result = run_tool(call["function"]["name"], args)
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result)})

    return "Stopped: the agent used too many steps.", messages


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Is it OK to use public Wi-Fi with my work laptop?"
    print(f"Q: {question}\n")
    answer, _ = run_agent(question)
    print(f"\nTools that really ran: {TOOL_LOG or 'none'}")
    print(f"\nA: {answer}")
