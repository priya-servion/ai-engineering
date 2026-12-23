"""Step 8: a small TTL + LRU cache for read-only lookups (knowledge search).

Only read-only, deterministic operations are cached, and only successful results. Values are copied on
the way in and out, so a caller changing a result can't change the cache. LLM answers are not cached
(see RELIABILITY.md)."""
import copy
import json
import threading
import time
from collections import OrderedDict


def make_key(op, *args, **kwargs):
    def norm(v):
        return " ".join(v.lower().split()) if isinstance(v, str) else v
    return json.dumps([op, [norm(a) for a in args], {k: norm(v) for k, v in sorted(kwargs.items())}], default=str)


class TTLCache:
    def __init__(self, maxsize=512, ttl=600.0, clock=time.monotonic):
        self.maxsize, self.ttl, self.clock = maxsize, ttl, clock
        self.data = OrderedDict()
        self.hits = self.misses = 0
        self.lock = threading.Lock()

    def get(self, key):
        """(found, value)"""
        with self.lock:
            item = self.data.get(key)
            if item is None or self.clock() - item[0] > self.ttl:
                self.data.pop(key, None)
                self.misses += 1
                return False, None
            self.data.move_to_end(key)
            self.hits += 1
            return True, copy.deepcopy(item[1])

    def set(self, key, value):
        with self.lock:
            self.data[key] = (self.clock(), copy.deepcopy(value))
            self.data.move_to_end(key)
            while len(self.data) > self.maxsize:
                self.data.popitem(last=False)

    def clear(self):
        with self.lock:
            self.data.clear()
            self.hits = self.misses = 0

    def stats(self):
        return {"size": len(self.data), "hits": self.hits, "misses": self.misses}
