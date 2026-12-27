# 1. Requirement analysis

CXone Implementation Assistant: an AI assistant for the people who implement NICE CXone for a
customer. It reads the customer's business requirements, finds the relevant CXone knowledge, looks at
how the customer's tenant is configured today, and drafts implementation recommendations that a
consultant reviews and approves.

This is a design exercise from the FDE training, built on the code from days 5-25. It is not an
official NICE product design.

## Problem

A CXone implementation starts with discovery workshops and a requirements document, and the
consultant turns that into a solution design: which channels, skills and routing, which Studio
scripts, which CRM integration, which WEM / QM settings, what to report on. Today that takes days of
reading help pages, internal playbooks and earlier projects, and the quality depends on who does it.
The same questions come up in every project ("how do I set up callback in queue?", "which skills for
a bilingual team?").

## Users

| User | What they want |
|---|---|
| Implementation consultant / FDE | A first solution design from the requirements in minutes, with sources; quick answers while configuring |
| Solution architect (reviewer) | See what the assistant based each recommendation on, fix it, approve it |
| Project manager | Open questions for the customer, a checklist of configuration tasks |
| Knowledge owner | Add playbooks and templates, see which questions the knowledge base can't answer |
| Platform admin | Manage access, see cost, errors and usage |

Customers do not use the assistant directly in this version.

## Use cases

1. **Requirements -> solution design.** Upload or paste the requirements (BRD, workshop notes). The
   assistant extracts structured requirements, retrieves knowledge, drafts a design per area (routing,
   IVR, digital, integrations, WEM, reporting), validates it and sends it for approval.
2. **Gap analysis against the tenant.** With read-only access to the customer's CXone tenant, compare
   the requirements with what is configured (skills, teams, points of contact, hours of operation) and
   list what is missing.
3. **Implementation Q&A.** Chat questions answered from the knowledge base with citations, or "not in
   our documents".
4. **Open questions.** List what the requirements leave unclear, for the next customer workshop.
5. **Export.** After approval: a solution design document and a configuration checklist; optionally
   draft tasks in the project tracker.

## Functional requirements

| Id | Requirement | From day |
|---|---|---|
| FR-1 | Accept requirements as text or a document (PDF, DOCX, MD), up to 50 pages | 7, 9 |
| FR-2 | Extract a structured specification: objectives, channels, volumes, routing, IVR, integrations, WEM, reporting, compliance, constraints, open questions | 5, 18 |
| FR-3 | Retrieve from CXone product docs, internal playbooks, design templates and past (anonymised) designs, with citations | 9-11 |
| FR-4 | Read the customer's tenant configuration through read-only tools | 15, 16 |
| FR-5 | Generate one recommendation per requirement: what to configure, why, references, confidence, risks | 18 |
| FR-6 | Validate the design: every requirement addressed, citations exist and support the text, config names valid | 20, 22 |
| FR-7 | Human approval before anything leaves the assistant: approve, reject, or request changes with comments | 14 |
| FR-8 | Sessions: continue a design over several days, see versions | video |
| FR-9 | Export approved designs (Markdown / DOCX) and draft tracker tasks | - |
| FR-10 | Answer "I don't know" when the knowledge base has nothing, instead of guessing | 11 |

## Non-functional requirements

| Area | Target |
|---|---|
| Latency | Chat answer p95 < 8 s; first design draft p95 < 90 s, with progress shown while it runs |
| Availability | 99.5 % in business hours; the assistant degrades (rule-based fallbacks, cached answers) instead of failing |
| Scale | 40 consultants at launch, 200 later; about 20 parallel design runs at peak |
| Quality | >= 90 % of citations support the sentence they are attached to (day 20 groundedness); >= 70 % of recommendations accepted by the reviewer without major changes |
| Security | SSO, role-based access, customer data only visible to that customer's project team, no write to a customer tenant without approval |
| Privacy | PII in requirements and transcripts redacted before it reaches the LLM; data stays in the agreed region |
| Cost | LLM cost per design well under 1 USD; cost per user and per project visible |
| Operability | Every request traceable by request id; traces, metrics and audit log |
| Deployability | Containers, CI with tests and security checks, config per environment |

## Constraints and assumptions

- Hosted LLM API (Groq in the prototypes). Whether customer data may go to a given provider and region
  is a legal/compliance decision, so the LLM sits behind a gateway that can switch provider.
- CXone APIs use OAuth 2; access to a customer tenant needs the customer's consent and is read-only in
  this version. Exact endpoints and scopes to be confirmed in the CXone developer documentation.
- The knowledge base is the main source of truth; the model's general knowledge of CXone may be
  outdated (releases are frequent).
- The consultant stays responsible for the design; the assistant drafts, it does not decide.

## Out of scope (v1)

- Changing a customer's tenant configuration (only draft tasks for a human)
- Talking to the customer directly
- Building Studio scripts automatically (only an outline of the flow)
- Fine-tuning a model

## Success metrics

- Time from requirements to first reviewed design: from days to under one day
- Share of recommendations accepted without major change (reviewer decision in the approval step)
- Citation groundedness and "no answer" accuracy on the golden set (CI regression, day 20 / 25)
- Questions the knowledge base couldn't answer per week (input for knowledge owners)
