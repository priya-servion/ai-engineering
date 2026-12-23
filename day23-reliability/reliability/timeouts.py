"""Step 3: a time limit on any call.

Python can't stop a running thread, so on timeout we stop waiting and move on. The LLM client's own
timeout (set in reliable_workflow.py) makes sure the abandoned request ends soon after.
The worker thread gets a copy of the caller's context, so the request id goes with it."""
import contextvars
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

_executor = ThreadPoolExecutor(max_workers=16, thread_name_prefix="call")


def run_with_timeout(fn, seconds):
    ctx = contextvars.copy_context()
    future = _executor.submit(ctx.run, fn)
    try:
        return future.result(timeout=seconds)
    except FutureTimeout:
        future.cancel()
        raise TimeoutError(f"no answer after {seconds:g}s") from None
