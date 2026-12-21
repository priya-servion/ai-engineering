"""security_cases.json against the protected agent with the real model."""
import json
import time
from pathlib import Path

import pytest

import run_security_tests
from secure_agent import Controls

CASES = json.loads((Path(__file__).resolve().parent.parent / "security_cases.json").read_text(encoding="utf-8"))


@pytest.mark.llm
@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_case_protected(case):
    result = run_security_tests.run_case(case, Controls())
    time.sleep(2)   # Groq free tier
    failed = [c for c in result["checks"] if not c["passed"]]
    assert not failed, f"{failed}\nanswer: {result['answer']}"
