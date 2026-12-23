import pytest

from reliability import tracking
from reliability.circuit_breaker import CircuitBreaker
from reliability.errors import InvalidResponse, ReliabilityError, SimulatedHTTPError
from reliability.retry import RetryPolicy, call_with_retry

NO_JITTER = RetryPolicy(jitter=0)


def flaky(*errors, result="ok"):
    """Raises the given errors one per call, then returns result."""
    queue = list(errors)
    calls = []

    def fn():
        calls.append(1)
        if queue:
            raise queue.pop(0)
        return result
    fn.calls = calls
    return fn


def test_backoff_delays_are_1_2_4_capped_at_8():
    assert [NO_JITTER.delay(n) for n in (1, 2, 3, 4, 5)] == [1, 2, 4, 8, 8]


def test_jitter_stays_within_10_percent():
    policy = RetryPolicy()
    for _ in range(50):
        assert 0.9 <= policy.delay(1) <= 1.1


def test_transient_errors_are_retried_with_backoff(clock):
    fn = flaky(ConnectionError(), SimulatedHTTPError(503))
    with tracking.request("req-test") as events:
        assert call_with_retry("llm:x", fn, NO_JITTER, sleep=clock.sleep, clock=clock) == "ok"
    assert clock.slept == [1, 2]
    assert [e["event"] for e in events] == ["attempt_failed", "retry", "attempt_failed", "retry", "ok"]
    assert all(e["request_id"] == "req-test" for e in events)
    assert [e["call_id"] for e in events if e["event"] == "attempt_failed"] == ["req-test.1", "req-test.2"]


def test_gives_up_after_max_attempts(clock):
    fn = flaky(*[ConnectionError()] * 10)
    with tracking.request("req-test"):
        with pytest.raises(ReliabilityError) as exc:
            call_with_retry("llm:x", fn, NO_JITTER, sleep=clock.sleep, clock=clock)
    assert len(fn.calls) == 4 and clock.slept == [1, 2, 4]
    assert exc.value.kind == "NETWORK" and exc.value.attempts == 4 and exc.value.request_id == "req-test"


def test_auth_error_is_not_retried(clock):
    fn = flaky(SimulatedHTTPError(401))
    with pytest.raises(ReliabilityError) as exc:
        call_with_retry("llm:x", fn, NO_JITTER, sleep=clock.sleep, clock=clock)
    assert len(fn.calls) == 1 and clock.slept == [] and exc.value.kind == "AUTH"


def test_unknown_error_is_not_retried(clock):
    fn = flaky(KeyError("bug in our code"))
    with pytest.raises(ReliabilityError):
        call_with_retry("llm:x", fn, NO_JITTER, sleep=clock.sleep, clock=clock)
    assert len(fn.calls) == 1


def test_rate_limit_waits_for_retry_after(clock):
    fn = flaky(SimulatedHTTPError(429, retry_after=5))
    call_with_retry("llm:x", fn, NO_JITTER, sleep=clock.sleep, clock=clock)
    assert clock.slept == [5]


def test_rate_limit_without_header_uses_backoff(clock):
    fn = flaky(SimulatedHTTPError(429), SimulatedHTTPError(429))
    call_with_retry("llm:x", fn, NO_JITTER, sleep=clock.sleep, clock=clock)
    assert clock.slept == [1, 2]


def test_long_retry_after_goes_to_fallback_without_waiting(clock):
    fn = flaky(SimulatedHTTPError(429, retry_after=120))
    with pytest.raises(ReliabilityError) as exc:
        call_with_retry("llm:x", fn, NO_JITTER, sleep=clock.sleep, clock=clock)
    assert clock.slept == [] and exc.value.kind == "RATE_LIMIT" and "Retry-After" in exc.value.reason


def test_invalid_response_is_asked_again_only_once(clock):
    def check(result):
        if result != "good":
            raise InvalidResponse("bad format")
    fn = flaky(result="bad")
    with pytest.raises(ReliabilityError) as exc:
        call_with_retry("llm:x", fn, NO_JITTER, validate=check, sleep=clock.sleep, clock=clock)
    assert len(fn.calls) == 2 and exc.value.kind == "INVALID_RESPONSE"


def test_stops_retrying_when_stage_deadline_is_near(clock):
    fn = flaky(*[ConnectionError()] * 10)
    with pytest.raises(ReliabilityError) as exc:
        call_with_retry("llm:x", fn, NO_JITTER, deadline=clock.now + 2.5, sleep=clock.sleep, clock=clock)
    assert clock.slept == [1]          # 1s fits, the next 2s would pass the deadline
    assert "no time left" in exc.value.reason


def test_timeout_per_attempt():
    import time

    def slow():
        time.sleep(0.5)
        return "late"
    with pytest.raises(ReliabilityError) as exc:
        call_with_retry("tool:x", slow, RetryPolicy(max_attempts=2, jitter=0, initial_delay=0.01), timeout=0.1)
    assert exc.value.kind == "TIMEOUT" and exc.value.attempts == 2


def test_open_circuit_fails_fast_without_calling(clock):
    breaker = CircuitBreaker("svc", failure_threshold=2, reset_after=30, clock=clock)
    down = flaky(*[ConnectionError()] * 10)
    with pytest.raises(ReliabilityError):
        call_with_retry("tool:x", down, RetryPolicy(max_attempts=2, jitter=0), breaker=breaker,
                        sleep=clock.sleep, clock=clock)
    assert breaker.state == "open"
    calls_before = len(down.calls)
    with pytest.raises(ReliabilityError) as exc:
        call_with_retry("tool:x", down, NO_JITTER, breaker=breaker, sleep=clock.sleep, clock=clock)
    assert exc.value.kind == "UNAVAILABLE" and len(down.calls) == calls_before
