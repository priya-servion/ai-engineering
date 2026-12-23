"""Steps 1, 2 and 4: retries with exponential backoff, and rate-limit handling.

With the defaults a call is tried up to 4 times and waits 1s, 2s and 4s in between (plus a little
jitter so parallel callers don't retry at the same moment). A 429 waits at least the Retry-After the
provider sent; if that is longer than `max_retry_after` we don't wait at all and go to the fallback.
Nothing is retried when there is no time left in the stage, or when the error will not go away
(bad key, bad request, circuit open)."""
import random
import time
from dataclasses import dataclass

from reliability import tracking
from reliability.errors import (RETRYABLE, SERVICE_FAILURES, CircuitOpen, ReliabilityError, classify,
                                retry_after_of, safe_text)
from reliability.timeouts import run_with_timeout


@dataclass
class RetryPolicy:
    max_attempts: int = 4            # first try + 3 retries
    initial_delay: float = 1.0
    backoff: float = 2.0
    max_delay: float = 8.0
    jitter: float = 0.1              # +-10 %
    max_retry_after: float = 20.0    # longer Retry-After than this: give up and use the fallback
    invalid_attempts: int = 2        # a wrong-format answer is asked again only once

    def delay(self, retry_no):
        """Wait before retry number `retry_no` (1, 2, 3 ...): 1, 2, 4, 8, 8 ..."""
        base = min(self.max_delay, self.initial_delay * self.backoff ** (retry_no - 1))
        if self.jitter:
            base *= 1 + random.uniform(-self.jitter, self.jitter)
        return round(base, 2)


def call_with_retry(op, fn, policy=None, timeout=None, breaker=None, limiter=None, validate=None,
                    deadline=None, sleep=time.sleep, clock=time.monotonic):
    """Run fn() until it works or there is no point trying again. Raises ReliabilityError at the end.

    op        name for the logs, e.g. "llm:requirement_analyst" or "tool:knowledge_search"
    timeout   seconds for one attempt
    deadline  clock() value after which we stop retrying (end of the stage)
    validate  validate(result) raises InvalidResponse if the result is not usable
    """
    policy = policy or RetryPolicy()
    attempt = 0
    while True:
        attempt += 1
        call_id = tracking.next_call_id()
        started = clock()
        try:
            if breaker:
                breaker.before_call()
            if limiter:
                waited = limiter.acquire()
                if waited:
                    tracking.event("throttled", f"waited {waited:.1f}s for a request slot", op=op, call_id=call_id)
            limit = timeout
            if deadline is not None:
                left = deadline - clock()
                if left <= 0:
                    raise TimeoutError("stage deadline already passed")
                limit = min(limit, left) if limit else left
            result = run_with_timeout(fn, limit) if limit else fn()
            if validate:
                validate(result)
        except Exception as e:  # noqa: BLE001 - every failure is classified below
            kind = classify(e)
            took = round(clock() - started, 2)
            if isinstance(e, CircuitOpen):
                tracking.event("gave_up", str(e), op=op, call_id=call_id, kind=kind, attempt=attempt)
                raise ReliabilityError(kind, op, str(e), tracking.request_id(), attempt - 1, "circuit open") from None
            if breaker and kind in SERVICE_FAILURES:
                breaker.record_failure()
            elif breaker:
                breaker.release()
            tracking.event("attempt_failed", f"{type(e).__name__}: {e}", op=op, call_id=call_id, kind=kind,
                           attempt=attempt, seconds=took)

            reason = _stop_reason(kind, attempt, policy)
            wait = 0.0
            if not reason:
                wait = policy.delay(attempt)
                retry_after = retry_after_of(e) if kind == "RATE_LIMIT" else None
                if retry_after is not None:
                    if retry_after > policy.max_retry_after:
                        reason = f"Retry-After {retry_after:g}s is longer than {policy.max_retry_after:g}s"
                    wait = max(wait, retry_after)
                if not reason and deadline is not None and clock() + wait >= deadline:
                    reason = "no time left in this stage for another try"
            if reason:
                tracking.event("gave_up", reason, op=op, call_id=call_id, kind=kind, attempt=attempt)
                raise ReliabilityError(kind, op, safe_text(e), tracking.request_id(), attempt, reason) from None
            tracking.event("retry", f"retry {attempt} in {wait:.2f}s", op=op, call_id=call_id, kind=kind,
                           attempt=attempt, wait=wait)
            sleep(wait)
            continue

        if breaker:
            breaker.record_success()
        tracking.event("ok", "", op=op, call_id=call_id, attempt=attempt, seconds=round(clock() - started, 2))
        return result


def _stop_reason(kind, attempt, policy):
    if kind not in RETRYABLE:
        return f"{kind} is not temporary, retrying will not help"
    if kind == "INVALID_RESPONSE" and attempt >= policy.invalid_attempts:
        return f"wrong format {attempt} times"
    if attempt >= policy.max_attempts:
        return f"all {policy.max_attempts} attempts failed"
    return ""
