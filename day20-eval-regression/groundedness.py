"""Groundedness checks without an LLM, so they can run in every pytest run and never cost tokens.

- claim support: split the answer into sentences, a sentence is supported if most of its content
  words (and all of its numbers) appear in the retrieved context
- citations: every [page N] in the answer must be a page that was actually retrieved
- refusal: did the answer say it doesn't know

This is cruder than RAGAS faithfulness (which uses an LLM to check each claim), but it is free,
fast and deterministic. The two are compared in the evaluation report.
"""
import re

STOPWORDS = set("""a an the of and or to in on for is are be been was were it its this that these those with
as at by from your you we our their they them can may must not no yes do does should would will if than
then so any all also only per up out into about there here which who what when where how i me my""".split())

REFUSAL_PATTERNS = [r"\bi don'?t know\b", r"\bdo(es)? not (cover|contain|mention)\b", r"\bdon'?t cover\b",
                    r"\bnot (covered|mentioned|in the (context|documents?))\b", r"\bno information\b",
                    r"\bcannot find\b", r"\bcan'?t find\b"]
PAGE_CITATION = re.compile(r"\[page\s*(\d+)\]", re.I)


def content_words(text):
    # keep "@", "." and ":" inside tokens (emails, 10:00) but not at the end of a sentence
    tokens = (w.strip(".:-") for w in re.findall(r"[a-z0-9@.:-]+", text.lower()))
    return {w for w in tokens if w not in STOPWORDS and len(w) > 2}


def numbers(text):
    return set(re.findall(r"\d+(?:[.:]\d+)?", text))


def split_claims(answer):
    answer = PAGE_CITATION.sub("", answer)
    parts = re.split(r"(?<=[.!?])\s+|\n+|;\s+", answer)
    return [p.strip(" -*") for p in parts if len(content_words(p)) >= 2]


def claim_supported(claim, context_text, min_overlap=0.6):
    words = content_words(claim)
    ctx_words = content_words(context_text)
    if not words:
        return True
    overlap = len(words & ctx_words) / len(words)
    # a number that is not in the context is the classic hallucination, so numbers must all match
    return overlap >= min_overlap and numbers(claim) <= numbers(context_text)


def is_refusal(answer):
    return any(re.search(p, answer.lower()) for p in REFUSAL_PATTERNS)


def groundedness(answer, contexts, min_overlap=0.6):
    """Returns {"score": 0..1, "claims": n, "unsupported": [...]} ; a refusal counts as grounded."""
    if is_refusal(answer):
        return {"score": 1.0, "claims": 0, "unsupported": []}
    context_text = " ".join(c["text"] for c in contexts)
    claims = split_claims(answer)
    if not claims:
        return {"score": 1.0, "claims": 0, "unsupported": []}
    unsupported = [c for c in claims if not claim_supported(c, context_text, min_overlap)]
    return {"score": round(1 - len(unsupported) / len(claims), 3), "claims": len(claims), "unsupported": unsupported}


def citation_check(answer, contexts):
    """Pages cited in the answer vs pages actually retrieved."""
    cited = {int(p) for p in PAGE_CITATION.findall(answer)}
    retrieved = {c["page"] for c in contexts}
    return {"cited": sorted(cited), "invalid": sorted(cited - retrieved), "has_citation": bool(cited)}
