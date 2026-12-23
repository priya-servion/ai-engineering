"""Step 4 (our side): a token bucket so we don't send more requests than the provider allows.

Groq's free tier allows about 30 requests per minute for the 70B model. Sending fewer is cheaper than
getting 429s back. If a call would have to wait longer than `max_wait`, it fails with LocalRateLimit
instead of blocking the whole workflow."""
import threading
import time

from reliability.errors import LocalRateLimit


class RateLimiter:
    def __init__(self, per_minute, burst=None, max_wait=10.0, clock=time.monotonic, sleep=time.sleep):
        self.rate = per_minute / 60.0
        self.capacity = burst or max(1, per_minute // 6)
        self.tokens = float(self.capacity)
        self.max_wait = max_wait
        self.clock, self.sleep = clock, sleep
        self.updated = clock()
        self.lock = threading.Lock()

    def _refill(self):
        now = self.clock()
        self.tokens = min(self.capacity, self.tokens + (now - self.updated) * self.rate)
        self.updated = now

    def acquire(self):
        """Take one token, waiting if needed. Returns the seconds waited."""
        waited = 0.0
        while True:
            with self.lock:
                self._refill()
                if self.tokens >= 1:
                    self.tokens -= 1
                    return waited
                wait = (1 - self.tokens) / self.rate
            if waited + wait > self.max_wait:
                raise LocalRateLimit(f"would wait {waited + wait:.1f}s for a request slot (limit {self.max_wait:g}s)")
            self.sleep(wait)
            waited += wait

    def reset(self):
        with self.lock:
            self.tokens, self.updated = float(self.capacity), self.clock()
