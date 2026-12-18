"""Builds the consolidated output (markdown) from the three agents' results.
Both frameworks end with the same call, so their reports can be compared side by side."""


def render_report(framework, request, spec, research, review, meta):
    lines = [
        f"# Implementation recommendations ({framework})",
        "",
        f"**Request:** {request}",
        "",
        f"**Review verdict:** {review.verdict}, score {review.score}/10, "
        f"revisions: {meta.get('revisions', 0)}",
        "",
        "## 1. Specification (Requirement Analyst)",
        "",
        spec.project_summary,
        "",
        "**Users:** " + ", ".join(spec.users),
        "",
        "**Functional requirements**",
        *[f"- {r}" for r in spec.functional_requirements],
        "",
        "**Constraints**",
        *[f"- {c}" for c in spec.constraints],
        "",
        "## 2. Recommendations (Researcher)",
        "",
        "| Requirement | Recommendation | Source |",
        "|---|---|---|",
        *[f"| {_cell(f.requirement)} | {_cell(f.recommendation)} | {_cell(f.source)} |" for f in research.findings],
    ]
    if research.gaps:
        lines += ["", "**Not covered by our documents**", *[f"- {g}" for g in research.gaps]]

    lines += [
        "",
        "## 3. Review (Reviewer)",
        "",
        "| Requirement | Covered | Comment |",
        "|---|---|---|",
        *[f"| {_cell(c.requirement)} | {'yes' if c.covered else 'no'} | {_cell(c.comment)} |" for c in review.coverage],
    ]
    if review.issues:
        lines += ["", "**Issues**", *[f"- {i}" for i in review.issues]]

    lines += ["", "## 4. Open questions for the customer", "", *[f"- {q}" for q in spec.open_questions]]

    lines += [
        "",
        "## Run details",
        "",
        f"- time: {meta.get('seconds', 0):.1f} s",
        f"- LLM calls: {meta.get('llm_calls', '?')}",
        f"- tokens: {meta.get('tokens', '?')}",
        "- handoffs: " + " -> ".join(meta.get("handoffs", [])),
    ]
    return "\n".join(lines) + "\n"


def _cell(text):
    return str(text).replace("|", "/").replace("\n", " ")
