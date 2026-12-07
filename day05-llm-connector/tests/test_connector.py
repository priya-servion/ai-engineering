"""Tests use a fake provider, so they run without any LLM or network."""
import pytest

from llm_connector import LLMConnector, LLMOutputError, LLMProvider
from llm_connector.connector import extract_json
from schemas import TicketAnalysis

GOOD = '{"category": "billing", "urgency": "high", "sentiment": "negative", "summary": "Customer was charged twice.", "order_id": "A-10452"}'


class FakeProvider(LLMProvider):
    """Returns canned replies in order and remembers what it was sent."""

    name = "fake"
    model = "fake-model"

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def chat(self, messages, **kwargs):
        self.calls.append(list(messages))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def test_valid_json_first_try():
    provider = FakeProvider([GOOD])
    result = LLMConnector(provider).generate("ticket", TicketAnalysis)
    assert result.category == "billing"
    assert result.order_id == "A-10452"
    assert len(provider.calls) == 1


def test_retries_after_broken_json():
    provider = FakeProvider(["Sure! Here is the JSON: {category: billing", GOOD])
    connector = LLMConnector(provider)
    result = connector.generate("ticket", TicketAnalysis)
    assert result.urgency == "high"
    assert len(connector.last_attempts) == 2


def test_retries_after_schema_error_and_sends_error_back():
    wrong = GOOD.replace('"high"', '"urgent"')  # not an allowed urgency value
    provider = FakeProvider([wrong, GOOD])
    LLMConnector(provider).generate("ticket", TicketAnalysis)
    retry_messages = provider.calls[1]
    assert retry_messages[-2] == {"role": "assistant", "content": wrong}
    assert "urgency" in retry_messages[-1]["content"]


def test_custom_validator_triggers_retry():
    long_summary = GOOD.replace("Customer was charged twice.", "word " * 30)
    provider = FakeProvider([long_summary, GOOD])
    connector = LLMConnector(provider)
    connector.generate("ticket", TicketAnalysis)
    assert "25 words or fewer" in connector.last_attempts[0]["error"]


def test_gives_up_after_max_retries():
    provider = FakeProvider(["not json"] * 3)
    with pytest.raises(LLMOutputError) as err:
        LLMConnector(provider, max_retries=3).generate("ticket", TicketAnalysis)
    assert len(err.value.attempts) == 3


def test_provider_error_is_retried(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    provider = FakeProvider([ConnectionError("server down"), GOOD])
    result = LLMConnector(provider).generate("ticket", TicketAnalysis)
    assert result.sentiment == "negative"


def test_extract_json_handles_code_fences():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Here you go: {"a": 1} hope that helps') == {"a": 1}
