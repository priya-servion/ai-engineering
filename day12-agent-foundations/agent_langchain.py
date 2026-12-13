"""The same agent with LangChain, like the second half of the video.

- the model is one line: "provider:model"
- the tool descriptions are written by LangChain from the function name, types and docstring
- the loop is create_agent
- recursion_limit is the cap on steps, so a confused agent can't loop forever

    python agent_langchain.py "How many days of annual leave do I get?"
"""
import os
import sys

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.tools import tool

import document_search
import requirements_parser
from agent_from_scratch import SYSTEM

load_dotenv()

if os.getenv("LLM_PROVIDER", "groq").lower() == "ollama":
    MODEL = "ollama:" + os.getenv("OLLAMA_MODEL", "llama3.2")
else:
    MODEL = "groq:" + os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")


@tool
def parse_requirements(request: str) -> dict:
    """Split an employee request into separate requirements, each with a topic
    (leave, remote_work, it_security, expenses, general) and details like amounts and durations."""
    print("   [tool ran] parse_requirements")
    return requirements_parser.parse_requirements(request)


@tool
def search_documents(query: str, topic: str | None = None) -> dict:
    """Search the Acme employee handbook and return the best matching sections with page numbers.
    topic is optional (leave, remote_work, it_security, expenses) and narrows the search."""
    print(f"   [tool ran] search_documents query={query!r} topic={topic}")
    return document_search.search_documents(query, topic)


agent = create_agent(model=MODEL, tools=[parse_requirements, search_documents], system_prompt=SYSTEM)


def ask(question):
    result = agent.invoke(
        {"messages": [{"role": "user", "content": question}]},
        config={"recursion_limit": 20},
    )
    return result["messages"]


def summarize(messages):
    """Which tools were asked for, how many model requests, and the token bill."""
    steps, tokens_in, tokens_out, requests = [], 0, 0, 0
    for m in messages:
        if m.type == "ai":
            requests += 1
            usage = getattr(m, "usage_metadata", None) or {}
            tokens_in += usage.get("input_tokens", 0)
            tokens_out += usage.get("output_tokens", 0)
            steps += [f"{c['name']}({c['args']})" for c in m.tool_calls]
    return {"model_requests": requests, "tool_calls": steps, "tokens_in": tokens_in,
            "tokens_out": tokens_out, "answer": messages[-1].content}


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "Is it OK to use public Wi-Fi with my work laptop?"
    print(f"Q: {question}\n")
    info = summarize(ask(question))
    print(f"\nModel requests: {info['model_requests']}, tokens in={info['tokens_in']} out={info['tokens_out']}")
    print("Tool calls:", info["tool_calls"] or "none")
    print(f"\nA: {info['answer']}")
