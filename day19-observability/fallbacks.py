"""Fallbacks used when an LLM stage keeps failing or timing out.
They are worse than the LLM versions on purpose: simple rules, but the workflow can still finish
and the report says clearly that a fallback was used."""
import re

from schemas import Recommendation, RequirementSpec, SolutionDesign

CONSTRAINT_HINTS = ["on-prem", "on prem", "offline", "gdpr", "pii", "salary", "salaries", "budget", "deadline",
                    "weeks", "months", "english", "german", "hindi", "languages", "approve", "approval",
                    "read-only", "audit", "latency", "cost"]


def rule_based_spec(request):
    """Split the request into sentences/clauses. Clauses that look like limits become constraints,
    the rest become functional requirements."""
    clauses = [c.strip(" .") for c in re.split(r"[.;\n]|,\s*(?:and|but)\s+", request) if len(c.strip()) > 8]
    constraints = [c for c in clauses if any(h in c.lower() for h in CONSTRAINT_HINTS)]
    functional = [c for c in clauses if c not in constraints]
    words = [w for w in re.findall(r"[a-zA-Z-]{4,}", request.lower())]
    queries = list(dict.fromkeys(constraints + functional))[:5] or [" ".join(words[:6])]
    return RequirementSpec(
        summary=clauses[0] if clauses else request[:150],
        objectives=[],
        functional_requirements=functional,
        constraints=constraints,
        search_queries=queries,
        clarity="clear" if functional else "unclear",
        open_questions=["(rule-based fallback, the LLM analysis failed) Confirm the requirements with the customer"],
    )


def template_design(spec, knowledge):
    """One recommendation per requirement: the best matching reference text, quoted."""
    recs = []
    refs = knowledge.references if knowledge else []
    for req in spec.functional_requirements + spec.constraints:
        req_words = set(re.findall(r"[a-z0-9-]{4,}", req.lower()))
        best = max(refs, key=lambda r: len(req_words & set(re.findall(r"[a-z0-9-]{4,}", r.text.lower()))),
                   default=None)
        if best and req_words & set(re.findall(r"[a-z0-9-]{4,}", best.text.lower())):
            first_sentence = best.text.split(". ")[0].rstrip(".") + "."
            recs.append(Recommendation(requirement=req, recommendation=f"Follow {best.source}: {first_sentence}",
                                       references=[best.id]))
        else:
            recs.append(Recommendation(requirement=req, recommendation="No guidance in our documents, needs design work.",
                                       references=[]))
    return SolutionDesign(
        architecture="(template fallback, the LLM design step failed) Recommendations below are the closest "
                     "matching guidance from the knowledge base and need a review by an engineer.",
        recommendations=recs,
        risks=["Generated without the LLM design step"],
        next_steps=["Re-run the design stage or have an engineer complete the design"],
    )
