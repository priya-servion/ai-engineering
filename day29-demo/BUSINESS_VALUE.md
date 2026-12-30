# Business value (Step 8)

## The problem in business terms

Every CXone implementation turns workshop notes and a requirements document into a solution design. The
consultant searches help pages, internal playbooks and earlier projects, and writes the design by hand. That
costs consultant time at the start of every project, the result depends on who writes it, and gaps (card
data in recordings, retention, SSO) often show up only in a later workshop.

## What changes

| | Today | With the assistant |
|---|---|---|
| First draft of the design | Written by hand from notes and searches | Generated from the notes in one request, then reviewed |
| Where a recommendation comes from | In the consultant's head | Shown under every recommendation (document and section) |
| Open questions for the customer | Found while writing, or later | Listed with the first draft |
| Delivery checklist | Copied from an old project | From the delivery tools (MCP), matched to the project type |
| Questions during configuration | Search or ask a colleague | Asked in the session, answered from the documents or "not covered" |
| Improving the answers | Update a wiki nobody reads | Upload a document; the next answer uses it |

## Measured and estimated

| Figure | Value | Source |
|---|---|---|
| Time for one proposal | from `run_validation.py` (latency in `scores.json`) and the demo | day 28 / day 29, measured |
| LLM cost per design | about $0.011 | day 26 estimate, not an invoice |
| LLM cost per month for 40 consultants | about $32 | day 26 estimate (520 designs, 12,600 questions) |
| Acceptance scenarios, security cases | pass rates in `results/validation_report.md` | day 28, measured |

The LLM cost is small next to consultant time, so the value is in the hours, not in the tokens.

## Time saved: the formula

```
hours saved per month = designs per month x (hours for a manual first draft - hours to review the assistant's draft)
```

Fill it in with your team's real numbers; don't present an invented figure. An example with clearly made-up
inputs, only to show the calculation:

| Input | Example value | Replace with |
|---|---|---|
| Designs per month | 520 (day 26 launch size: 40 consultants x 3 per week) | your team's volume |
| Hours for a manual first draft | 6 (assumption) | ask two or three consultants |
| Hours to review the assistant's draft | 2 (assumption) | time it in a pilot |
| Hours saved per month | 520 x (6 - 2) = 2,080 | |

## Benefits that are not hours

- **Consistency:** the same guidance whoever writes the design; every recommendation shows its source.
- **Fewer late surprises:** compliance and open questions come up in the first draft.
- **Knowledge that grows:** knowledge owners add documents, consultants get better answers, no code change.
- **Onboarding:** new consultants learn the standard way to configure CXone from cited answers.

## What has to be true

- The knowledge base contains real, current CXone documentation and playbooks (the demo uses 9 sample
  documents written for training).
- A consultant still reviews every design: the assistant drafts, a person decides.
- A pilot with a few projects measures the review time before anyone counts savings.
