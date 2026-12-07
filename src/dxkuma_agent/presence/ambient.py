"""tier-1 氛围速率 EMA 与情感 nudge（纯函数）。"""

from __future__ import annotations


def instant_rate(seconds_since_last: float) -> float:
    if seconds_since_last <= 0:
        return 1.0
    return min(1.0, 1.0 / seconds_since_last)


def ema(previous: float, instant: float, *, alpha: float = 0.1) -> float:
    return alpha * instant + (1.0 - alpha) * previous


def nudge(
    rate: float, *, baseline: float = 0.05, gain: float = 0.3, limit: float = 0.02
) -> float:
    return max(-limit, min(limit, (rate - baseline) * gain))
