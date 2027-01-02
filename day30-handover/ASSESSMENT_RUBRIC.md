# Assessment rubric (Steps 1 and 6)

Used for the individual assessment and the capability scorecard. Each capability is scored 1-4 on the
evidence in the repository and in the demo, not on attendance.

## Levels

| Level | Name | Meaning |
|---|---|---|
| 1 | Aware | Can explain the concept; followed a tutorial |
| 2 | Practised | Built it in an exercise that runs, with help or a template |
| 3 | Applied | Built it into a working application, made design choices, tested it, handled failures |
| 4 | Independent | Can design, build, test, deploy and maintain it on a new project without guidance, and review others' work |

## Criteria (weights for the overall score)

| Criterion | Weight | Level 3 looks like |
|---|---|---|
| Technical knowledge | 25 % | Explains how and why (embeddings, graph state, MCP transport, injection risks), not only what |
| Implementation quality | 30 % | Code that runs, is tested, readable, handles errors; secrets kept out |
| Problem solving | 20 % | Finds the cause of a failure, compares options, records the trade-off |
| Testing and validation | 15 % | Tests properties of LLM output, golden sets, regression, honest results |
| Communication and demo | 10 % | Explains the business problem, the architecture and the limits clearly in time |

## Capabilities assessed

LLM fundamentals and structured output, context engineering, RAG (ingestion, retrieval, evaluation,
hardening), agents and LangGraph, human in the loop, MCP, multi-agent orchestration, observability,
evaluation and regression testing, AI security and guardrails, reliability, Docker and CI, system design,
integration, validation, demonstration.

## How to score

1. Read the evidence column in `CAPABILITY_SCORECARD.md` and open the folders it points to.
2. Self-score first, then the mentor scores; discuss where they differ by more than one level.
3. Overall = sum of (criterion level x weight). 3.0 or more means ready for project work with normal review.
