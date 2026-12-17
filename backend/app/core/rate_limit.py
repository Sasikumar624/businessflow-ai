"""Small bounded in-process rate limits for the single-worker demo deployment."""

import time
from collections import OrderedDict


class WindowRateLimiter:
    """Count requests per key in a fixed window while bounding retained keys."""

    def __init__(self, limit: int, window_seconds: int, max_keys: int = 2048) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._buckets: OrderedDict[str, tuple[float, int]] = OrderedDict()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        bucket = self._buckets.get(key)
        if bucket is None or now - bucket[0] >= self.window_seconds:
            self._buckets.pop(key, None)
            if len(self._buckets) >= self.max_keys:
                self._buckets.popitem(last=False)
            self._buckets[key] = (now, 1)
            return True
        if bucket[1] >= self.limit:
            return False
        self._buckets.move_to_end(key)
        self._buckets[key] = (bucket[0], bucket[1] + 1)
        return True
