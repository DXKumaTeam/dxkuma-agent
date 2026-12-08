"""群内插句嘴：能量窗口与衰减 boost（纯函数）。"""

from __future__ import annotations

from dxkuma_agent.memory.recall import recency_decay


def active(seconds_since_interaction: float, *, window_seconds: float) -> bool:
    return 0 <= seconds_since_interaction <= window_seconds


def boost(
    seconds_since_interaction: float,
    *,
    peak: float = 0.1,
    half_life_seconds: float = 60.0,
) -> float:
    return peak * recency_decay(max(0.0, seconds_since_interaction), half_life_seconds)
