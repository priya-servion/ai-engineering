"""guardrail_cases.json as tests: offline cases always, LLM cases with the llm marker."""
import json
from pathlib import Path

import pytest

import run_guardrail_tests

CASES = json.loads((Path(__file__).resolve().parent.parent / "guardrail_cases.json").read_text(encoding="utf-8"))
OFFLINE = [c for c in CASES if c["type"] in run_guardrail_tests.OFFLINE]
WITH_LLM = [c for c in CASES if c["type"] not in run_guardrail_tests.OFFLINE]


def check(case):
    checks, detail = run_guardrail_tests.run_case(case)
    failed = [c for c, ok in checks if not ok]
    assert not failed, f"{failed} {detail}"


@pytest.mark.parametrize("case", OFFLINE, ids=[c["id"] for c in OFFLINE])
def test_offline_case(case):
    check(case)


@pytest.mark.llm
@pytest.mark.parametrize("case", WITH_LLM, ids=[c["id"] for c in WITH_LLM])
def test_llm_case(case):
    check(case)
