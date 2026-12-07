"""Model abstraction: every provider exposes the same `chat()` method.

The rest of the app only talks to LLMProvider, so switching from a local
Ollama model to a hosted one is a config change, not a code change.
"""
import os
from abc import ABC, abstractmethod

from openai import OpenAI


class LLMProvider(ABC):
    name = "base"

    @abstractmethod
    def chat(self, messages, temperature=0.0, max_tokens=500, json_mode=True):
        """Send chat messages and return the reply text."""


class OpenAICompatibleProvider(LLMProvider):
    """Works for anything that speaks the OpenAI chat API.

    Ollama, Groq, OpenRouter and OpenAI itself all do, so only
    base_url, api_key and model change between them.
    """

    def __init__(self, name, base_url, api_key, model):
        self.name = name
        self.model = model
        self.client = OpenAI(base_url=base_url, api_key=api_key)

    def chat(self, messages, temperature=0.0, max_tokens=500, json_mode=True):
        kwargs = {}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        response = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs,
        )
        return response.choices[0].message.content or ""


# name -> (base_url, env var holding the key, default model)
PROVIDERS = {
    "openai": ("https://api.openai.com/v1", "OPENAI_API_KEY", "gpt-3.5-turbo"),
    "ollama": ("http://localhost:11434/v1", None, "llama3.2"),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY", "llama-3.1-8b-instant"),
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY", "meta-llama/llama-3.2-3b-instruct:free"),
}


def get_provider(name=None, model=None):
    """Build a provider from its name, falling back to LLM_PROVIDER / LLM_MODEL env vars."""
    name = (name or os.environ.get("LLM_PROVIDER", "openai")).lower()
    if name not in PROVIDERS:
        raise ValueError(f"Unknown provider '{name}'. Choose from: {', '.join(PROVIDERS)}")

    base_url, key_var, default_model = PROVIDERS[name]
    if key_var:
        api_key = os.environ.get(key_var)
        if not api_key:
            raise ValueError(f"Set {key_var} to use the {name} provider")
    else:
        api_key = "ollama"  # Ollama ignores it, but the openai library needs a value

    if name == "openai":
        # lets you point at a company proxy / gateway if that's what IT provides
        base_url = os.environ.get("OPENAI_BASE_URL", base_url)

    model = model or os.environ.get("LLM_MODEL") or default_model
    return OpenAICompatibleProvider(name, base_url, api_key, model)
