"""Stop calling a service that keeps failing, and try again after a pause.

  closed     normal; consecutive service failures are counted
  open       after `failure_threshold` failures: calls fail at once with CircuitOpen (-> fallback)
  half_open  after `reset_after` seconds: one trial call; success closes it, failure opens it again

Without this, every request would spend its full retry budget (1 + 2 + 4 seconds) on a service
that is down, and the provider gets hammered while it tries to recover."""
import threading
import time

from reliability import tracking
from reliability.errors import CircuitOpen


class CircuitBreaker:
    def __init__(self, name, failure_threshold=5, reset_after=30.0, clock=time.monotonic):
        self.name, self.failure_threshold, self.reset_after, self.clock = name, failure_threshold, reset_after, clock
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        self.state, self.failures, self.opened_at, self.trial_running = "closed", 0, 0.0, False

    def before_call(self):
        with self.lock:
            if self.state == "open":
                left = self.reset_after - (self.clock() - self.opened_at)
                if left > 0:
                    raise CircuitOpen(f"{self.name} paused for {left:.0f}s after repeated failures")
                self.state = "half_open"
                tracking.event("circuit", f"{self.name} half-open, trying one call")
            if self.state == "half_open":
                if self.trial_running:
                    raise CircuitOpen(f"{self.name} is being tested with one call")
                self.trial_running = True

    def record_success(self):
        with self.lock:
            if self.state != "closed":
                tracking.event("circuit", f"{self.name} closed again")
            self.reset()

    def release(self):
        """The call failed for a reason that says nothing about the service (e.g. our own rate limiter)."""
        with self.lock:
            self.trial_running = False

    def record_failure(self):
        with self.lock:
            self.failures += 1
            self.trial_running = False
            if self.state == "half_open" or (self.state == "closed" and self.failures >= self.failure_threshold):
                self.state, self.opened_at = "open", self.clock()
                tracking.event("circuit", f"{self.name} opened after {self.failures} failure(s)")
