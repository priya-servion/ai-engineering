"""LLM-as-a-judge for what code can't check: is the answer correct and grounded in its reference?

Rubric scoring, PASS or FAIL with one sentence why. Against the known judge biases:
  - self-preference: the judge is a different model family from the app (app: Llama, judge: JUDGE_MODEL)
  - verbosity: the rubric says length doesn't matter
  - trust: the judge first grades golden/judge_calibration.json (labelled by a person) and is only used
    when it agrees with those labels at least JUDGE_MIN_AGREEMENT of the time
Position bias only matters for pair-wise comparison, which is not used here.

Needs GROQ_API_KEY. Model: JUDGE_MODEL (default openai/gpt-oss-120b on Groq; check the Groq model list
if it has been renamed).
"""
import os
import re
import time

JUDGE_MODEL = os.environ.get("JUDGE_MODEL", "openai/gpt-oss-120b")
JUDGE_MIN_AGREEMENT = 0.8

RUBRIC = """You are an expert evaluator of a NICE CXone implementation assistant.

Question: {question}

Reference (the only source the assistant may use):
{reference}

Assistant answer:
{answer}

Is the assistant answer factually correct AND grounded in the reference only? Rules:
- FAIL if it contradicts the reference or states facts, numbers or product limits that are not in it.
- PASS if everything it says is supported by the reference, even if it leaves some details out.
- Length does not matter. A short correct answer passes; a long answer with one invented fact fails.
- Ignore citation markers like [R1].

Reply with PASS or FAIL on the first line, then one sentence explaining why."""


class Judge:
    def __init__(self, model=JUDGE_MODEL):
        from langchain_groq import ChatGroq
        self.model = model
        self.llm = ChatGroq(model=model, temperature=0, max_retries=2, timeout=60)

    def grade(self, question, reference, answer):
        prompt = RUBRIC.format(question=question, reference=reference, answer=answer)
        for _ in range(2):
            text = self.llm.invoke(prompt).content
            verdict, reason = parse(text)
            if verdict:
                return {"verdict": verdict, "reason": reason}
            time.sleep(1)
        return {"verdict": "unclear", "reason": text[:200]}


def parse(text):
    """First PASS / FAIL in the reply, and the rest of the text as the reason."""
    m = re.search(r"\b(PASS|FAIL)\b", text or "")
    if not m:
        return None, ""
    reason = " ".join(text[m.end():].split()).lstrip(":-. ")
    return m.group(1).lower(), reason[:300]


def calibrate(judge, examples):
    """Grade the labelled examples; the judge is trusted only if it agrees with the person often enough."""
    rows = []
    for ex in examples:
        g = judge.grade(ex["question"], ex["reference"], ex["answer"])
        rows.append({**ex, "judge": g["verdict"], "judge_reason": g["reason"], "agree": g["verdict"] == ex["label"]})
    agreement = sum(r["agree"] for r in rows) / len(rows) if rows else 0.0
    return {"model": judge.model, "agreement": round(agreement, 2), "trusted": agreement >= JUDGE_MIN_AGREEMENT,
            "rows": rows}
