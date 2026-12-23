"""The whole day 18 workflow with the offline stand-in: every failure scenario from run_reliability_tests.py."""
import pytest

import reliable_workflow as rw
import run_reliability_tests as runner


@pytest.mark.parametrize("name", list(runner.SCENARIOS))
def test_scenario(name):
    what, result, seconds, checks = runner.run_scenario(name, offline=True, sleep=lambda s: None)
    failed = [desc for desc, ok in checks if not ok]
    assert not failed, f"{name}: {failed}\n{result['report']}"


def test_every_event_has_the_run_request_id():
    rw.reset()
    result = rw.run(runner.HR, offline=True, sleep=lambda s: None)
    assert result["request_id"].startswith("req-")
    assert {e["request_id"] for e in result["events"]} == {result["request_id"]}
    agents = {e["agent"] for e in result["events"]}
    assert {"requirement_analyst", "knowledge_retriever", "solution_designer"} <= agents


def test_day18_functions_are_restored_after_a_run():
    import knowledge_search
    import orchestrator as wf
    before = (wf.ask, wf.run_with_timeout, knowledge_search.search)
    rw.run(runner.HR, offline=True, sleep=lambda s: None)
    assert (wf.ask, wf.run_with_timeout, knowledge_search.search) == before


@pytest.mark.llm
def test_real_model_baseline():
    rw.reset()
    result = rw.run(runner.HR)
    assert result["status"] in ("completed", "partial")
    assert result["reliability"]["calls_ok"] > 0
