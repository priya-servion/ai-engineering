import json

from reliability.errors import (CircuitOpen, InvalidResponse, ReliabilityError, SimulatedHTTPError, classify,
                                retry_after_of, safe_text)


class FakeResponse:
    def __init__(self, status_code, headers=None):
        self.status_code, self.headers = status_code, headers or {}


class RateLimitError(Exception):
    """Named like the groq / openai SDK error, which carries the HTTP response."""

    def __init__(self, response):
        super().__init__("rate limited")
        self.response = response


def test_classify_by_status_code():
    assert classify(SimulatedHTTPError(429)) == "RATE_LIMIT"
    assert classify(SimulatedHTTPError(503)) == "SERVER"
    assert classify(SimulatedHTTPError(401)) == "AUTH"
    assert classify(SimulatedHTTPError(400)) == "BAD_REQUEST"
    assert classify(SimulatedHTTPError(408)) == "TIMEOUT"
    assert classify(SimulatedHTTPError(400, "Error code: 400 - {'code': 'tool_use_failed'}")) == "INVALID_RESPONSE"


def test_classify_python_errors():
    assert classify(ConnectionError()) == "NETWORK"
    assert classify(TimeoutError()) == "TIMEOUT"
    assert classify(InvalidResponse()) == "INVALID_RESPONSE"
    assert classify(CircuitOpen()) == "UNAVAILABLE"
    assert classify(json.JSONDecodeError("x", "", 0)) == "INVALID_RESPONSE"
    assert classify(KeyError("bug")) == "UNKNOWN"


def test_sdk_style_error_with_response_headers():
    err = RateLimitError(FakeResponse(429, {"retry-after": "7"}))
    assert classify(err) == "RATE_LIMIT"
    assert retry_after_of(err) == 7.0


def test_retry_after_missing_or_bad():
    assert retry_after_of(SimulatedHTTPError(429)) is None
    assert retry_after_of(RateLimitError(FakeResponse(429, {"retry-after": "soon"}))) is None


def test_safe_text_hides_keys():
    text = safe_text("401: invalid api_key=gsk_abcdefghijklmnop1234 for Bearer xyz.123")
    assert "gsk_" not in text and "xyz.123" not in text


def test_reliability_error_safe_message_has_request_id_only():
    err = ReliabilityError("TIMEOUT", "llm:requirement_analyst", "read timed out", "req-1234abcd", 4, "all 4 attempts failed")
    assert "req-1234abcd" in err.safe_message()
    assert "read timed out" not in err.safe_message()
    assert err.to_dict()["attempts"] == 4
