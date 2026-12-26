"""Connects the API to the day 18 workflow with the day 23 reliability layer.

In the image the folders sit side by side like in the repo:
    /app/day18-agent-orchestration   /app/day23-reliability   /app/day24-docker/app (this file)
"""
import sys
import threading
from pathlib import Path

DAYS = Path(__file__).resolve().parent.parent.parent
for folder in ("day23-reliability", "day18-agent-orchestration"):
    if str(DAYS / folder) not in sys.path:
        sys.path.append(str(DAYS / folder))

import knowledge_search  # noqa: E402
import reliable_workflow as rw  # noqa: E402
from reliability import tracking  # noqa: E402

# Day 23 writes one JSON line per event into day23-reliability/logs. In a container the logs go to
# stdout instead (docker logs), so the files are off.
tracking.write_to_disk = False

# reliable_workflow.run() swaps a few day 18 functions while it runs, so two runs in the same process
# must not overlap. One run at a time per worker; more parallel runs = more gunicorn workers.
_run_lock = threading.Lock()


class Busy(Exception):
    pass


def run_proposal(text, request_id, offline, wait_s):
    if not _run_lock.acquire(timeout=wait_s):
        raise Busy()
    try:
        return rw.run(text, offline=offline, request_id=request_id)
    finally:
        _run_lock.release()


def search(query, top_k):
    return knowledge_search.search(query, top_k=top_k)


def knowledge_sections():
    return len(knowledge_search.load_sections())
