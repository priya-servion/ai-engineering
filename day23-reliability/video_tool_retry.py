"""The example from the LangChain video "Automatic Tool Retries with Exponential Backoff", in Python.

A weather tool fails on its first calls (like a flaky API). ToolRetryMiddleware retries it with
exponential backoff, only for that tool and only for network errors; after the last retry the agent gets
a friendly message instead of crashing. ModelRetryMiddleware does the same for the model call itself,
and ModelFallbackMiddleware switches to a smaller model if the main one keeps failing.

    python video_tool_retry.py            # tool fails twice, the 3rd try works
    python video_tool_retry.py --fails 9  # tool never works: retries run out, on_failure message
"""
import argparse
import time

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import ModelFallbackMiddleware, ModelRetryMiddleware, ToolRetryMiddleware
from langchain_core.tools import tool
from langchain_groq import ChatGroq

load_dotenv()

FAILS = {"left": 2}
CALLS = []


@tool
def get_weather(city: str) -> str:
    """Current weather for a city."""
    CALLS.append(time.perf_counter())
    if FAILS["left"] > 0:
        FAILS["left"] -= 1
        raise ConnectionError("weather API: connection reset")
    return f"{city}: 18 C, light rain (demo data)"


@tool
def to_fahrenheit(celsius: float) -> str:
    """Convert a temperature from Celsius to Fahrenheit."""
    return f"{celsius * 9 / 5 + 32:.1f} F"


def weather_unavailable(error):
    return f"The weather service is not reachable right now ({type(error).__name__}). Tell the user to try again later."


def build_agent():
    return create_agent(
        model=ChatGroq(model="llama-3.3-70b-versatile", temperature=0, max_retries=0),
        tools=[get_weather, to_fahrenheit],
        system_prompt="You answer weather questions with the tools. Keep it to one or two sentences.",
        middleware=[
            ToolRetryMiddleware(
                max_retries=3,                                 # 1 call + 3 retries
                tools=["get_weather"],                         # to_fahrenheit can't fail on the network, no retry
                retry_on=(ConnectionError, TimeoutError),      # a bug (e.g. ValueError) is not retried
                initial_delay=1.0, backoff_factor=2.0, max_delay=8.0, jitter=True,   # waits ~1s, 2s, 4s
                on_failure=weather_unavailable,
            ),
            ModelRetryMiddleware(max_retries=2, initial_delay=1.0, backoff_factor=2.0),
            ModelFallbackMiddleware(ChatGroq(model="llama-3.1-8b-instant", temperature=0, max_retries=0)),
        ],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fails", type=int, default=2, help="how many times get_weather fails before it works")
    args = parser.parse_args()
    FAILS["left"] = args.fails

    result = build_agent().invoke({"messages": [{"role": "user", "content": "What's the weather in Pune, in Fahrenheit too?"}]})
    for m in result["messages"]:
        print(f"[{m.type}] {m.content or getattr(m, 'tool_calls', '')}")
    gaps = [round(b - a, 1) for a, b in zip(CALLS, CALLS[1:])]
    print(f"\nget_weather was called {len(CALLS)} time(s), seconds between calls: {gaps}")
