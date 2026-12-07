"""四因子召回打分、可见性与遗忘纯函数。"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime


@dataclass(frozen=True, slots=True)
class RecallWeights:
    recency: float = 1.0
    importance: float = 1.0
    relevance: float = 1.0
    mood: float = 0.0
    mood_negative_scale: float = 0.5
    half_life_seconds: float = 86400.0
    profile_threshold: float = 0.0
    profile_half_life_seconds: float = 2592000.0


def recency_decay(age_seconds: float, half_life_seconds: float) -> float:
    if age_seconds <= 0:
        return 1.0
    return 0.5 ** (age_seconds / max(half_life_seconds, 1e-9))


def _cosine(a: tuple[float, float], b: tuple[float, float]) -> float:
    na = math.hypot(*a)
    nb = math.hypot(*b)
    if na == 0 or nb == 0:
        return 0.0
    return (a[0] * b[0] + a[1] * b[1]) / (na * nb)


def mood_congruence(
    current: tuple[float, float] | None, tagged: tuple[float, float] | None
) -> float:
    """余弦距离转 0..1 相似度；缺标签记 0。"""
    if current is None or tagged is None:
        return 0.0
    return (_cosine(current, tagged) + 1.0) / 2.0


def score(
    *,
    age_seconds: float,
    importance: int,
    relevance: float,
    current_mood: tuple[float, float] | None,
    tagged_mood: tuple[float, float] | None,
    weights: RecallWeights,
) -> float:
    mood_weight = weights.mood
    if current_mood is not None and current_mood[0] < 0:
        mood_weight *= weights.mood_negative_scale
    return (
        weights.recency * recency_decay(age_seconds, weights.half_life_seconds)
        + weights.importance * (importance / 10.0)
        + weights.relevance * max(0.0, relevance)
        + mood_weight * mood_congruence(current_mood, tagged_mood)
    )


def age_seconds(occurred_at: datetime, now: datetime | None = None) -> float:
    now = now or datetime.now(UTC)
    if occurred_at.tzinfo is None:
        occurred_at = occurred_at.replace(tzinfo=UTC)
    return max(0.0, (now - occurred_at).total_seconds())


def visible(
    *,
    sensitivity: str,
    source_chat_id: str,
    participants: list[str],
    current_chat_id: str,
    current_scope: str,
    actor_id: str,
) -> bool:
    """非敏感全局；敏感封 source_ctx + 该用户私聊。"""
    if sensitivity != "sensitive":
        return True
    if source_chat_id == current_chat_id:
        return True
    return current_scope == "private" and actor_id in participants


def retention_weight(
    *, age: float, importance: int | None, half_life_seconds: float
) -> float:
    """画像自然遗忘曲线；无 importance 的存量恒保留（返回 1）。"""
    if importance is None:
        return 1.0
    return recency_decay(age, half_life_seconds) + importance / 10.0
