"""Same task as run_examples.py, but letting the `instructor` library (from the
video) handle the schema prompt, validation and retries. Compare with
llm_connector/connector.py, which does those steps by hand.
"""
import os

import instructor
from openai import OpenAI

from schemas import TicketAnalysis

MODEL = os.getenv("LLM_MODEL", "gpt-3.5-turbo")

client = instructor.from_openai(OpenAI())

ticket = (
    "Hi, I was charged twice for order #A-10452 this morning. I only placed "
    "one order. Please refund the extra payment as soon as possible."
)

result = client.chat.completions.create(
    model=MODEL,
    response_model=TicketAnalysis,
    max_retries=3,  # on a validation error, instructor sends the error back and retries
    messages=[{"role": "user", "content": f"Analyse this support ticket:\n\n{ticket}"}],
    temperature=0,
)

print(type(result).__name__)
print(result.model_dump_json(indent=2))
