"""Cost and latency estimate for the CXone Implementation Assistant (COST_LATENCY.md).

    python estimate.py              # prints the tables used in COST_LATENCY.md
    python estimate.py --markdown   # same, as markdown

Every number here is an assumption written down so it can be checked and changed, not a measurement.
Replace the token counts and speeds with real ones from Langfuse (day 19) once the system runs.
"""
import argparse

# USD per 1M tokens (input, output). Groq price list as of 2025 - check https://groq.com/pricing before using.
PRICES = {
    "large": ("llama-3.3-70b-versatile", 0.59, 0.79),
    "small": ("llama-3.1-8b-instant", 0.05, 0.08),
    # what-if: a frontier model at an assumed $3 in / $15 out per 1M tokens, to see how much the price matters
    "premium": ("frontier model (assumed price)", 3.00, 15.00),
}
# output tokens per second and time to first token (s), conservative values for Groq
SPEED = {"large": (250, 0.4), "small": (600, 0.2)}

# One proposal (requirement -> design). (step, model, input tokens, output tokens, calls per proposal)
PROPOSAL = [
    ("Requirement Analyst", "large", 2500, 800, 1.0),
    ("Supervisor routing (LLM, 2 of 5 rounds)", "small", 900, 80, 2.0),
    ("Solution Designer", "large", 7000, 2200, 1.3),     # 30 % of proposals need one revision
    ("Validator (LLM check of citations)", "small", 5000, 300, 1.3),
]
# One question in the chat ("which skills do I need for callback?"): RAG answer with citations
CHAT = [("Chat answer (RAG)", "large", 3500, 500, 1.0)]

USAGE = {
    "consultants": 40,
    "proposals_per_consultant_per_week": 3,
    "chat_questions_per_consultant_per_day": 15,
    "working_days_per_month": 21,
}
RETRY_OVERHEAD = 0.05          # 5 % extra calls from retries (day 23)
CHAT_CACHE_HIT = 0.20          # repeated questions answered from the answer cache (same question, same docs)

# Non-LLM steps on the critical path, seconds (p50)
FIXED = {
    "gateway, auth, input checks, PII redaction": 0.15,
    "retrieval: embed query + vector search + rerank": 0.5,
    "CXone tenant read (MCP tools, 3 calls)": 1.5,
    "validation rules, schema check, save": 0.2,
}


def call_cost(model, tokens_in, tokens_out):
    _, p_in, p_out = PRICES[model]
    return tokens_in / 1e6 * p_in + tokens_out / 1e6 * p_out


def flow_cost(steps, force_model=None):
    return sum(call_cost(force_model or m, i, o) * n for _, m, i, o, n in steps) * (1 + RETRY_OVERHEAD)


def call_seconds(model, tokens_out):
    tps, ttft = SPEED[model]
    return ttft + tokens_out / tps


def monthly(force_model=None, chat_cache=CHAT_CACHE_HIT):
    u = USAGE
    proposals = u["consultants"] * u["proposals_per_consultant_per_week"] * 52 / 12
    chats = u["consultants"] * u["chat_questions_per_consultant_per_day"] * u["working_days_per_month"]
    cost = proposals * flow_cost(PROPOSAL, force_model) + chats * (1 - chat_cache) * flow_cost(CHAT, force_model)
    return proposals, chats, cost


def tokens_per_month():
    proposals, chats, _ = monthly()
    chats *= 1 - CHAT_CACHE_HIT
    t_in = proposals * sum(i * n for _, _, i, _, n in PROPOSAL) + chats * sum(i * n for _, _, i, _, n in CHAT)
    t_out = proposals * sum(o * n for _, _, _, o, n in PROPOSAL) + chats * sum(o * n for _, _, _, o, n in CHAT)
    return t_in * (1 + RETRY_OVERHEAD), t_out * (1 + RETRY_OVERHEAD)


def latency():
    """Critical path of one proposal, first pass (no revision)."""
    llm = {
        "Requirement Analyst": call_seconds("large", 800),
        "Supervisor routing (2 LLM calls)": 2 * call_seconds("small", 80),
        "Solution Designer": call_seconds("large", 2200),
        "Validator (LLM check)": call_seconds("small", 300),
    }
    sequential = sum(llm.values()) + sum(FIXED.values())
    # optimised: rule-based routing, retrieval and tenant read in parallel, designer output capped at 1500
    # tokens (details on demand), small model for the analyst
    optimised = (call_seconds("small", 800) + max(FIXED["retrieval: embed query + vector search + rerank"],
                                                   FIXED["CXone tenant read (MCP tools, 3 calls)"])
                 + call_seconds("large", 1500) + call_seconds("small", 300)
                 + FIXED["gateway, auth, input checks, PII redaction"] + FIXED["validation rules, schema check, save"])
    revision = call_seconds("large", 2200) + call_seconds("small", 300)
    return llm, sequential, optimised, revision


def table(headers, rows, md):
    if md:
        out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
        out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    else:
        widths = [max(len(str(x)) for x in col) for col in zip(headers, *rows)]
        out = ["  ".join(str(c).ljust(w) for c, w in zip(headers, widths))]
        out += ["  ".join(str(c).ljust(w) for c, w in zip(r, widths)) for r in rows]
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--markdown", action="store_true")
    md = parser.parse_args().markdown

    print("Cost per proposal\n")
    rows = [(s, PRICES[m][0], i, o, n, f"${call_cost(m, i, o) * n:.4f}") for s, m, i, o, n in PROPOSAL]
    print(table(["Step", "Model", "Input tok", "Output tok", "Calls", "Cost"], rows, md))
    print(f"\nPer proposal incl. {RETRY_OVERHEAD:.0%} retries: ${flow_cost(PROPOSAL):.4f} "
          f"(everything on the large model: ${flow_cost(PROPOSAL, 'large'):.4f})")
    print(f"Per chat question: ${flow_cost(CHAT):.4f}\n")

    proposals, chats, cost = monthly()
    _, _, cost_large = monthly(force_model="large")
    _, _, cost_premium = monthly(force_model="premium")
    _, _, cost_nocache = monthly(chat_cache=0)
    t_in, t_out = tokens_per_month()
    print("Per month\n")
    print(table(["Item", "Value"], [
        ("Proposals", f"{proposals:,.0f}"),
        ("Chat questions", f"{chats:,.0f} ({CHAT_CACHE_HIT:.0%} from the cache)"),
        ("Tokens in / out", f"{t_in / 1e6:,.1f}M / {t_out / 1e6:,.1f}M"),
        ("LLM cost (model routing + chat cache)", f"${cost:,.2f}"),
        ("LLM cost without the chat cache", f"${cost_nocache:,.2f}"),
        ("LLM cost, large model for everything", f"${cost_large:,.2f}"),
        ("LLM cost, frontier-priced model for everything", f"${cost_premium:,.2f}"),
    ], md))

    llm, sequential, optimised, revision = latency()
    print("\nLatency of one proposal (p50, first pass)\n")
    rows = [(k, f"{v:.1f}s") for k, v in llm.items()] + [(k, f"{v:.1f}s") for k, v in FIXED.items()]
    print(table(["Step", "Seconds"], rows, md))
    print(f"\nSequential total: {sequential:.1f}s, after the optimisations: {optimised:.1f}s, "
          f"one revision adds {revision:.1f}s")


if __name__ == "__main__":
    main()
