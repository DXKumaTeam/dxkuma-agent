"""关系轴纯函数：tension 与 familiarity 的自然衰减（ADR-0008）。

trust/affinity 明确不衰减：前者是披露门槛、要粘，后者是长期排序键、靠累积
移动（2026-12-10 裁定，见 ADR-0008）。
"""

from __future__ import annotations

from datetime import UTC, date, datetime

TENSION_HALF_LIFE_SECONDS = 7 * 86400.0
FAMILIARITY_HALF_LIFE_DAYS = 90.0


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


def decayed_familiarity(
    familiarity: float,
    last_date: date | None,
    *,
    today: date,
    half_life_days: float = FAMILIARITY_HALF_LIFE_DAYS,
) -> float:
    """按距最后互动日的半衰期把 familiarity 往 0 折；没有日期不衰减。"""
    if last_date is None:
        return familiarity
    age = max(0, (today - last_date).days)
    return familiarity * 0.5 ** (age / half_life_days)
