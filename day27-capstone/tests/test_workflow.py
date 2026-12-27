import pytest
from conftest import FakeTools
from reliability.errors import ReliabilityError

from app.schemas import Recommendation, SolutionDraft
from app.workflow import Workflow, area_of, delivery_plan, rule_based_spec

RETAIL = ("We are a retail company with 120 agents handling about 60k calls per month. Calls must be routed by "
          "topic and VIP customers should reach an agent faster. When the wait is long, callers should be offered a "
          "callback. Agents work in Salesforce and need a screen pop. Card numbers must not be recorded. "
          "Go-live is planned within 4 months.")


class OfflineLLM:
    offline = True


class FailingLLM:
    offline = False

    def structured(self, op, schema, system, user, small=False):
        raise ReliabilityError("RATE_LIMIT", f"llm:{op}", "429", "req-test", 3, "all 3 attempts failed")


class BadRefsLLM:
    """Real-LLM path with a model that cites a reference that doesn't exist, then fixes it."""
    offline = False

    def __init__(self):
        self.drafts = 0

    def structured(self, op, schema, system, user, small=False):
        if op == "analyze":
            return rule_based_spec(RETAIL)
        self.drafts += 1
        spec = rule_based_spec(RETAIL)
        refs = ["R99"] if self.drafts == 1 else ["R1"]
        return SolutionDraft(overview="o", recommendations=[
            Recommendation(requirement_ids=[r.id], area=r.area, recommendation="do it", references=refs)
            for r in spec.requirements])


def test_areas():
    assert area_of("offer a callback when the wait is long") == "callback"
    assert area_of("screen pop in Salesforce") == "crm_integration"
    assert area_of("card numbers must not be recorded") == "security_compliance"
    assert area_of("the weather is nice") == "other"


def test_rule_based_spec():
    spec = rule_based_spec(RETAIL)
    areas = {r.area for r in spec.requirements}
    assert {"callback", "crm_integration", "security_compliance"} <= areas
    assert any("4 months" in c for c in spec.constraints)
    assert [r.id for r in spec.requirements] == [f"REQ-{i}" for i in range(1, len(spec.requirements) + 1)]


def test_vague_request_has_no_requirements():
    spec = rule_based_spec("We want to use AI to make our contact centre better and cheaper.")
    assert spec.requirements == [] and spec.open_questions


def test_delivery_plan_only_when_there_is_an_ai_or_integration_part():
    assert delivery_plan(rule_based_spec(RETAIL), RETAIL)[0][1]["project_type"] == "api"
    ivr = rule_based_spec("We need an IVR menu for billing and outages. Outside opening hours play a closed "
                          "message. Spanish callers go to Spanish speaking agents.")
    assert delivery_plan(ivr, "") == []


def test_offline_run_end_to_end(services):
    tools = FakeTools()
    state = Workflow(services["kb"], OfflineLLM(), tools).run(RETAIL)
    assert state["status"] == "completed"
    covered = {i for r in state["draft"].recommendations for i in r.requirement_ids}
    assert covered == {r.id for r in state["spec"].requirements}
    assert state["checklist"]["project_type"] == "api"
    assert {r["origin"] for r in state["references"]} == {"cxone_kb", "delivery_guides"}
    assert [t["step"] for t in state["trace"]] == ["analyze", "gather", "draft", "validate", "finalize"]


def test_vague_request_stops_after_analysis(services):
    state = Workflow(services["kb"], OfflineLLM(), FakeTools()).run("We want AI to make our contact centre better.")
    assert state["status"] == "needs_clarification"
    assert [t["step"] for t in state["trace"]] == ["analyze", "finalize"]


def test_tools_unavailable_gives_partial_proposal(services):
    state = Workflow(services["kb"], OfflineLLM(), FakeTools(fail=True)).run(RETAIL)
    assert state["status"] == "partial" and state["checklist"] is None
    assert any("delivery tools unavailable" in w for w in state["warnings"])
    assert state["draft"].recommendations


def test_llm_failure_uses_rule_based_fallbacks(services):
    state = Workflow(services["kb"], FailingLLM(), FakeTools()).run(RETAIL)
    assert state["status"] == "partial"
    assert any("rule-based spec" in f for f in state["fallbacks"])
    assert any("template draft" in f for f in state["fallbacks"])


def test_made_up_reference_is_removed_and_draft_revised_once(services):
    llm = BadRefsLLM()
    state = Workflow(services["kb"], llm, FakeTools()).run(RETAIL)
    assert llm.drafts == 2
    assert all("R99" not in r.references for r in state["draft"].recommendations)
    assert state["status"] == "completed"


@pytest.mark.parametrize("text", ["", "   "])
def test_empty_text_has_no_requirements(text):
    assert rule_based_spec(text).requirements == []
