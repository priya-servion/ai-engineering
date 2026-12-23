"""Step 9: make calls fail on purpose, to see what the retries, timeouts and fallbacks do.

A plan says what the next calls of an operation do, one entry per call:

    {"llm": ["network", "network"]}         first two LLM calls lose the connection, then normal
    {"llm:solution_designer": ["invalid"]}  only the designer's next call gets a wrong-format answer
    {"llm": ["rate_limit:3"]}               one 429 with Retry-After: 3
    {"llm": ["slow:5"]}                     hangs 5 s (longer than the call timeout)
    {"knowledge_search": ["down*"]}         a '*' repeats the fault for every call

Faults: network, timeout, slow:N, rate_limit[:N], server, auth, bad_request, invalid, down.
Only the code here raises the errors; the real services are never touched."""
import threading
import time

from reliability.errors import SimulatedHTTPError

INVALID = object()   # returned by inject(): the caller should hand back a wrong-format answer


class FaultPlan:
    def __init__(self, plan=None):
        self.queues = {op: list(faults) for op, faults in (plan or {}).items()}
        self.injected = []           # (op, fault) in the order they happened
        self.lock = threading.Lock()

    def next_fault(self, *ops):
        """The next fault of the first op in `ops` that still has one planned."""
        with self.lock:
            op = next((o for o in ops if self.queues.get(o)), None)
            if op is None:
                return None
            queue = self.queues[op]
            fault = queue[0]
            if fault.endswith("*"):
                fault = fault[:-1]
            else:
                queue.pop(0)
            self.injected.append((op, fault))
            return fault

    def inject(self, *ops):
        """Call at the start of the real call, most specific op first ("llm:solution_designer", "llm").
        Raises the planned error, returns INVALID, or None (no fault)."""
        fault = self.next_fault(*ops)
        if fault is None:
            return None
        name, _, arg = fault.partition(":")
        if name == "network":
            raise ConnectionError("simulated: connection reset by peer")
        if name == "down":
            raise ConnectionError("simulated: connection refused, service is down")
        if name == "timeout":
            raise TimeoutError("simulated: read timed out")
        if name == "slow":
            time.sleep(float(arg or 5))
            raise TimeoutError("simulated: slow call finished after nobody was waiting")
        if name == "rate_limit":
            raise SimulatedHTTPError(429, "simulated: rate limit reached", retry_after=float(arg) if arg else None)
        if name == "server":
            raise SimulatedHTTPError(503, "simulated: service unavailable")
        if name == "auth":
            raise SimulatedHTTPError(401, "simulated: invalid API key")
        if name == "bad_request":
            raise SimulatedHTTPError(400, "simulated: bad request")
        if name == "invalid":
            return INVALID
        raise ValueError(f"unknown fault '{fault}'")


NO_FAULTS = FaultPlan()
