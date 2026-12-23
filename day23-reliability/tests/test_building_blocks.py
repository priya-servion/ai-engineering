import threading

import pytest

from reliability import tracking
from reliability.cache import TTLCache, make_key
from reliability.circuit_breaker import CircuitBreaker
from reliability.errors import CircuitOpen, LocalRateLimit, SimulatedHTTPError
from reliability.fault_injection import INVALID, FaultPlan
from reliability.rate_limiter import RateLimiter
from reliability.timeouts import run_with_timeout


# ---------- cache ----------
def test_cache_hit_miss_and_ttl(clock):
    cache = TTLCache(maxsize=10, ttl=60, clock=clock)
    key = make_key("search", "On-Prem  hosting", top_k=2)
    assert cache.get(key) == (False, None)
    cache.set(key, [{"source": "a"}])
    assert cache.get(make_key("search", "on-prem hosting", top_k=2)) == (True, [{"source": "a"}])  # same query
    clock.now += 61
    assert cache.get(key) == (False, None)
    assert cache.stats() == {"size": 0, "hits": 1, "misses": 2}


def test_cache_returns_copies():
    cache = TTLCache()
    cache.set("k", [{"source": "a"}])
    cache.get("k")[1][0]["source"] = "changed by a caller"
    assert cache.get("k")[1] == [{"source": "a"}]


def test_cache_drops_least_recently_used():
    cache = TTLCache(maxsize=2)
    cache.set("a", 1)
    cache.set("b", 2)
    cache.get("a")
    cache.set("c", 3)
    assert cache.get("b") == (False, None) and cache.get("a") == (True, 1)


def test_cache_key_depends_on_arguments():
    assert make_key("search", "x", top_k=2) != make_key("search", "x", top_k=3)


# ---------- rate limiter ----------
def test_rate_limiter_burst_then_wait(clock):
    limiter = RateLimiter(per_minute=60, burst=2, max_wait=5, clock=clock, sleep=clock.sleep)
    assert limiter.acquire() == 0 and limiter.acquire() == 0
    assert limiter.acquire() == pytest.approx(1.0)    # 1 token per second
    assert clock.slept == [pytest.approx(1.0)]


def test_rate_limiter_refuses_long_waits(clock):
    limiter = RateLimiter(per_minute=6, burst=1, max_wait=5, clock=clock, sleep=clock.sleep)
    limiter.acquire()
    with pytest.raises(LocalRateLimit):
        limiter.acquire()                             # next token in 10s


# ---------- circuit breaker ----------
def test_circuit_opens_half_opens_and_closes(clock):
    breaker = CircuitBreaker("svc", failure_threshold=3, reset_after=30, clock=clock)
    for _ in range(3):
        breaker.before_call()
        breaker.record_failure()
    assert breaker.state == "open"
    with pytest.raises(CircuitOpen):
        breaker.before_call()
    clock.now += 31
    breaker.before_call()                             # the one trial call
    assert breaker.state == "half_open"
    with pytest.raises(CircuitOpen):
        breaker.before_call()                         # only one trial at a time
    breaker.record_success()
    assert breaker.state == "closed"


def test_failed_trial_opens_again(clock):
    breaker = CircuitBreaker("svc", failure_threshold=1, reset_after=10, clock=clock)
    breaker.record_failure()
    clock.now += 11
    breaker.before_call()
    breaker.record_failure()
    assert breaker.state == "open"


def test_success_resets_the_count(clock):
    breaker = CircuitBreaker("svc", failure_threshold=3, clock=clock)
    breaker.record_failure()
    breaker.record_failure()
    breaker.record_success()
    breaker.record_failure()
    assert breaker.state == "closed"


# ---------- timeouts + request ids ----------
def test_timeout_raises_timeout_error():
    import time
    with pytest.raises(TimeoutError):
        run_with_timeout(lambda: time.sleep(0.5), 0.05)


def test_request_id_reaches_worker_thread():
    with tracking.request("req-abc12345"):
        seen = run_with_timeout(tracking.request_id, 1)
    assert seen == "req-abc12345" and tracking.request_id() is None


def test_events_are_written_as_jsonl(tmp_path):
    import json
    with tracking.request("req-00000001"):
        with tracking.agent_scope("knowledge_retriever"):
            tracking.event("attempt_failed", "ConnectionError: reset", op="tool:knowledge_search", kind="NETWORK")
    lines = (tracking.LOG_DIR / "errors.jsonl").read_text().splitlines()
    record = json.loads(lines[0])
    assert record["request_id"] == "req-00000001" and record["agent"] == "knowledge_retriever"


def test_request_ids_are_unique():
    assert len({tracking.new_request_id() for _ in range(1000)}) == 1000


def test_parallel_requests_keep_their_own_id():
    seen = {}

    def work(name):
        with tracking.request(f"req-{name}"):
            seen[name] = run_with_timeout(tracking.request_id, 1)
    threads = [threading.Thread(target=work, args=(n,)) for n in ("aaaa", "bbbb", "cccc")]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert seen == {"aaaa": "req-aaaa", "bbbb": "req-bbbb", "cccc": "req-cccc"}


# ---------- fault injection ----------
def test_fault_plan_order_and_repeat():
    plan = FaultPlan({"llm:designer": ["invalid"], "llm": ["rate_limit:2", "down*"]})
    assert plan.inject("llm:designer", "llm") is INVALID           # specific key first
    with pytest.raises(SimulatedHTTPError) as exc:
        plan.inject("llm:designer", "llm")
    assert exc.value.status_code == 429 and exc.value.headers == {"retry-after": "2.0"}
    for _ in range(3):
        with pytest.raises(ConnectionError):
            plan.inject("llm")
    assert plan.inject("knowledge_search") is None
