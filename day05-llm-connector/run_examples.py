"""Run the connector on a few inputs and save the validated JSON to sample_outputs/.

Usage:
    python run_examples.py                      # OpenAI (default), needs OPENAI_API_KEY
    python run_examples.py --provider groq      # needs GROQ_API_KEY
    python run_examples.py --provider ollama    # local Ollama, only if approved
"""
import argparse
import json
import logging
from pathlib import Path

from llm_connector import LLMConnector, LLMOutputError, get_provider
from schemas import MeetingNotes, TicketAnalysis

TICKETS = {
    "ticket_billing": (
        "Hi, I was charged twice for order #A-10452 this morning. I only placed "
        "one order. Please refund the extra payment as soon as possible, this is "
        "really frustrating."
    ),
    "ticket_technical": (
        "The mobile app keeps logging me out every few minutes since yesterday's "
        "update. I can still use the website, so it's not urgent, but it's annoying."
    ),
    "ticket_positive": (
        "Just wanted to say thanks to Ravi from your support team, he sorted out "
        "my account login in five minutes. Great service!"
    ),
}

MEETING = """Weekly sync - 4 Dec
- Agreed to move the chat summary feature to the January release.
- Decided to use llama3.2 locally for the prototype, no customer data.
- Asha will write the evaluation test set by 11 Dec.
- Ravi to check the GPU budget with IT.
"""

OUT = Path(__file__).parent / "sample_outputs"


def save(name, provider, prompt, result, attempts):
    OUT.mkdir(exist_ok=True)
    data = {
        "provider": provider.name,
        "model": provider.model,
        "input": prompt,
        "attempts_used": len(attempts),
        "output": result.model_dump() if result else None,
    }
    (OUT / f"{name}.json").write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    print(f"\n[{name}] attempts: {len(attempts)}")
    print(json.dumps(data["output"], indent=2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", help="openai (default), groq, openrouter or ollama")
    parser.add_argument("--model")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    provider = get_provider(args.provider, args.model)
    connector = LLMConnector(provider, max_retries=3)
    print(f"Using {provider.name} / {provider.model}")

    jobs = [(name, text, TicketAnalysis) for name, text in TICKETS.items()]
    jobs.append(("meeting_notes", MEETING, MeetingNotes))

    for name, text, schema in jobs:
        prompt = f"Analyse the following text.\n\n{text}"
        try:
            result = connector.generate(prompt, schema)
            save(name, provider, text, result, connector.last_attempts)
        except LLMOutputError as exc:
            print(f"\n[{name}] FAILED: {exc}")


if __name__ == "__main__":
    main()
