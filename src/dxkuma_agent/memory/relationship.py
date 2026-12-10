"""关系轴纯函数：tension 自然衰减（ADR-0008，防记仇）。"""

from __future__ import annotations

from datetime import UTC, datetime

TENSION_HALF_LIFE_SECONDS = 7 * 86400.0


def decayed_tension(
    tension: float,
    updated_at: datetime | None,
    *,
    now: datetime,
    half_life_seconds: float = TENSION_HALF_LIFE_SECONDS,
) -> float:
    """按距上次冲突的半衰期把 tension 往 0 折；没有时间戳不衰减。"""
    if updated_at is None:
        return tension
    if updated_at.tzinfo is None:
        updated_at = updated_at.replace(tzinfo=UTC)
    age = max(0.0, (now - updated_at).total_seconds())
    return tension * 0.5 ** (age / half_life_seconds)
