"""Ask an LLM for JSON, validate it against a Pydantic schema, retry if it's wrong."""
import json
import logging
import re
import time

from pydantic import BaseModel, ValidationError

from .providers import LLMProvider

log = logging.getLogger(__name__)


class LLMOutputError(Exception):
    """Raised when the model never produced valid output within the retry budget."""

    def __init__(self, message, attempts):
        super().__init__(message)
        self.attempts = attempts


SYSTEM_PROMPT = """You are a careful assistant that only replies with JSON.
Return a single JSON object that matches this JSON schema:

{schema}

Rules:
- Output JSON only. No markdown, no code fences, no extra text.
- Use exactly the field names in the schema.
- Do not invent facts that are not in the input."""


def extract_json(text):
    """Models sometimes wrap JSON in ```json fences or add a sentence around it."""
    text = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1).strip()
    if not text.startswith("{"):
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
    return json.loads(text)


class LLMConnector:
    def __init__(self, provider: LLMProvider, max_retries=3, temperature=0.0):
        self.provider = provider
        self.max_retries = max_retries
        self.temperature = temperature

    def generate(self, prompt: str, schema: type[BaseModel]) -> BaseModel:
        schema_json = json.dumps(schema.model_json_schema(), indent=2)
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT.format(schema=schema_json)},
            {"role": "user", "content": prompt},
        ]
        attempts = []

        for attempt in range(1, self.max_retries + 1):
            try:
                raw = self.provider.chat(messages, temperature=self.temperature)
            except Exception as exc:  # network error, timeout, rate limit...
                log.warning("attempt %d: provider error: %s", attempt, exc)
                attempts.append({"attempt": attempt, "error": f"provider error: {exc}"})
                time.sleep(2 ** (attempt - 1))  # 1s, 2s, 4s...
                continue

            try:
                result = schema.model_validate(extract_json(raw))
            except (json.JSONDecodeError, ValidationError) as exc:
                error = str(exc)
                log.warning("attempt %d: invalid output: %s", attempt, error.splitlines()[0])
                attempts.append({"attempt": attempt, "raw": raw, "error": error})
                # Show the model its own answer and what was wrong, then ask again
                messages.append({"role": "assistant", "content": raw})
                messages.append({
                    "role": "user",
                    "content": f"That response was not valid:\n{error}\n"
                               "Fix it and return only the corrected JSON object.",
                })
                continue

            log.info("attempt %d: valid %s", attempt, schema.__name__)
            attempts.append({"attempt": attempt, "raw": raw, "error": None})
            self.last_attempts = attempts
            return result

        self.last_attempts = attempts
        raise LLMOutputError(
            f"No valid {schema.__name__} after {self.max_retries} attempts", attempts
        )
