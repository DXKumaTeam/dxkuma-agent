"""自撤/编辑的每窗口速率预算（进程内）。"""

from __future__ import annotations

import time
from collections import defaultdict, deque


class RateBudget:
    """per-key 滑动窗口；limit<=0 视为不限。"""

    def __init__(self, limit: int, *, window_seconds: float = 60.0) -> None:
        self._limit = limit
        self._window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str, *, now: float | None = None) -> bool:
        if self._limit <= 0:
            return True
        ts = time.monotonic() if now is None else now
        hits = self._hits[key]
        while hits and ts - hits[0] >= self._window:
            hits.popleft()
        if len(hits) >= self._limit:
            return False
        hits.append(ts)
        return True
