"""Tool 1 - requirement parsing.

Turns a free-text request into a list of separate requirements, each with a topic
and the details found in it (amounts, durations, places). Plain Python, no LLM,
so the same input always gives the same output.
"""
import re

TOPIC_KEYWORDS = {
    "leave": ["annual leave", "leave", "holiday", "vacation", "day off", "days off", "carry over", "sick"],
    "remote_work": ["remote", "from home", "work from", "wfh", "abroad", "another country", "core hours"],
    "it_security": ["password", "laptop", "mfa", "phishing", "vpn", "wi-fi", "wifi", "stolen", "lost",
                    "device", "customer data", "ai tool", "chatgpt", "suspicious"],
    "expenses": ["expense", "claim", "receipt", "reimburse", "buy", "purchase", "meal", "flight",
                 "hotel", "train", "ticket", "eur", "€", "allowance"],
}
COUNTRIES = ["spain", "portugal", "france", "germany", "italy", "india", "uk", "usa", "netherlands", "poland"]
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
                "seven": 7, "eight": 8, "nine": 9, "ten": 10}

AMOUNT = re.compile(r"(?:€\s*(\d+(?:[.,]\d+)?)|(\d+(?:[.,]\d+)?)\s*(?:eur|euros?|€))", re.IGNORECASE)
DURATION = re.compile(r"\b(\d+|" + "|".join(NUMBER_WORDS) + r")\s+(day|week|month|hour)s?\b", re.IGNORECASE)
CLAUSE_SPLIT = re.compile(r"(?<=[.?!])\s+|;\s*|,?\s+and also\s+|,\s+and\s+|\s+and\s+(?=i\b|my\b|how\b|what\b|can\b)",
                          re.IGNORECASE)


def _topic(text):
    lower = text.lower()
    scores = {t: sum(k in lower for k in kws) for t, kws in TOPIC_KEYWORDS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "general"


def _details(text):
    lower = text.lower()
    amounts = [float((a or b).replace(",", ".")) for a, b in AMOUNT.findall(text)]
    durations = [f"{NUMBER_WORDS.get(n.lower(), n)} {unit}s" for n, unit in DURATION.findall(text)]
    places = [c.upper() if c in ("uk", "usa") else c.title() for c in COUNTRIES if re.search(rf"\b{c}\b", lower)]
    if "abroad" in lower or "another country" in lower:
        places.append("abroad")
    return {"amounts_eur": amounts, "durations": durations, "places": places}


def parse_requirements(request: str) -> dict:
    clauses = [c.strip(" ,.") for c in CLAUSE_SPLIT.split(request) if c and len(c.split()) >= 3]
    requirements = []
    for clause in clauses or [request.strip()]:
        topic = _topic(clause)
        # a clause with only a question word ("What do I need to do?") belongs to the previous requirement
        if topic == "general" and requirements:
            requirements[-1]["text"] += ". " + clause
            continue
        requirements.append({"id": len(requirements) + 1, "text": clause, "topic": topic, **_details(clause)})

    return {
        "requirement_count": len(requirements),
        "requirements": requirements,
        "suggested_searches": [{"query": r["text"], "topic": r["topic"]} for r in requirements if r["topic"] != "general"],
    }


if __name__ == "__main__":
    import json
    print(json.dumps(parse_requirements(
        "I'm planning to work from Spain for two weeks in May, and I need to buy a 700 EUR monitor "
        "for my home office. What do I need to do?"), indent=2))
