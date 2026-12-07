"""Thin wrapper around an OpenAI-compatible chat API.

Defaults to a local Ollama model. To use OpenAI instead:
    LLM_BASE_URL=https://api.openai.com/v1  LLM_API_KEY=<key>  LLM_MODEL=gpt-4o-mini
"""
import os

from openai import OpenAI


class LLMClient:
    def __init__(self, base_url=None, api_key=None, model=None):
        self.model = model or os.getenv("LLM_MODEL", "llama3.2")
        self.client = OpenAI(
            base_url=base_url or os.getenv("LLM_BASE_URL", "http://localhost:11434/v1"),
            api_key=api_key or os.getenv("LLM_API_KEY", "ollama"),
        )

    def complete(self, messages, tools=None, temperature=0.3):
        """Returns (assistant message as a dict, prompt tokens used)."""
        kwargs = {"tools": tools} if tools else {}
        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            **kwargs,
        )
        msg = response.choices[0].message
        message = {"role": "assistant", "content": msg.content or ""}
        if msg.tool_calls:
            message["tool_calls"] = [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {"name": call.function.name, "arguments": call.function.arguments},
                }
                for call in msg.tool_calls
            ]
        prompt_tokens = response.usage.prompt_tokens if response.usage else 0
        return message, prompt_tokens
