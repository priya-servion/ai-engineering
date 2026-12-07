# Task 3 - vague prompt vs structured prompt (prompts copied from the handout).
from llm_client import ask

VAGUE = "Write about our new chat feature."

STRUCTURED = """Role: You are a product marketer for a B2B customer-experience software company.
Task: Write a launch announcement for a new AI chat summarisation feature.
Audience: Contact-centre managers (non-technical).
Context: The feature summarises a customer chat in 3 bullet points so agents
         spend less time on after-call notes.
Constraints: Max 120 words. Friendly, professional tone. No hype words such as
             'revolutionary'. Do not invent statistics.
Format: A headline, then 2 short paragraphs, then one call-to-action line."""

# Extension from the handout: ask for JSON output instead
STRUCTURED_JSON = STRUCTURED.replace(
    "Format: A headline, then 2 short paragraphs, then one call-to-action line.",
    'Format: Return only JSON with keys "headline", "paragraphs" (list of 2 strings) '
    'and "call_to_action".',
)

for name, prompt in [("VAGUE", VAGUE), ("STRUCTURED", STRUCTURED), ("STRUCTURED + JSON", STRUCTURED_JSON)]:
    reply = ask(prompt, temperature=0.3, max_tokens=400)
    text = reply.choices[0].message.content
    print(f"\n===== {name} prompt  ({len(text.split())} words)")
    print(text)
