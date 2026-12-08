from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from dxkuma_agent.memory.recall import (
    RecallWeights,
    age_seconds,
    mood_congruence,
    recency_decay,
    retention_weight,
    score,
    visible,
)

W = RecallWeights(recency=0.3, importance=0.3, relevance=0.4, half_life_seconds=100)


def test_recency_decay() -> None:
    assert recency_decay(0, 100) == 1.0
    assert recency_decay(-5, 100) == 1.0
    assert recency_decay(100, 100) == 0.5
    assert recency_decay(200, 100) == 0.25
    assert recency_decay(10, 0) == pytest.approx(0.0, abs=1e-6)


def test_score_exact() -> None:
    assert score(
        age_seconds=100,
        importance=5,
        relevance=0.5,
        current_mood=None,
        tagged_mood=None,
        weights=W,
    ) == pytest.approx(0.3 * 0.5 + 0.3 * 0.5 + 0.4 * 0.5)


def test_score_orders_importance_and_relevance() -> None:
    def s(imp: int, rel: float) -> float:
        return score(
            age_seconds=0,
            importance=imp,
            relevance=rel,
            current_mood=None,
            tagged_mood=None,
            weights=W,
        )

    assert s(10, 0.1) > s(5, 0.1)
    assert s(5, 0.9) > s(5, 0.1)


def test_mood_congruence_and_negative_guard() -> None:
    assert mood_congruence((1, 0), (1, 0)) == pytest.approx(1.0)
    assert mood_congruence((1, 0), (-1, 0)) == pytest.approx(0.0)
    assert mood_congruence(None, (1, 0)) == 0.0
    weights = RecallWeights(
        recency=0, importance=0, relevance=0, mood=1.0, mood_negative_scale=0.3
    )
    args: dict[str, Any] = dict(
        age_seconds=0,
        importance=0,
        relevance=0,
        tagged_mood=(1, 1),
        weights=weights,
    )
    assert score(current_mood=(1, 1), **args) == pytest.approx(1.0)
    assert score(current_mood=(-1, 1), **args) == pytest.approx(0.5 * 0.3)


def test_age() -> None:
    now = datetime.now(UTC)
    assert age_seconds(now - timedelta(seconds=3), now) == pytest.approx(3)
    assert age_seconds(now.replace(tzinfo=None), now) >= 0


def test_visible_matrix() -> None:
    base: dict[str, Any] = dict(
        sensitivity="normal",
        source_chat_id="g:1",
        participants=["u1"],
        current_chat_id="g:2",
        actor_id="u1",
    )
    assert visible(**base, current_scope="group")
    sensitive: dict[str, Any] = {**base, "sensitivity": "sensitive"}
    assert not visible(**sensitive, current_scope="group")
    base["sensitivity"] = "sensitive"
    base["current_chat_id"] = "g:1"
    assert visible(**base, current_scope="group")
    base["current_chat_id"] = "p:2"
    assert visible(**base, current_scope="private")
    base["actor_id"] = "u9"
    assert not visible(**base, current_scope="private")


def test_retention() -> None:
    assert retention_weight(age=10**9, importance=None, half_life_seconds=100) == 1.0
    assert retention_weight(
        age=1000, importance=10, half_life_seconds=100
    ) > retention_weight(age=1000, importance=1, half_life_seconds=100)
    assert retention_weight(
        age=0, importance=1, half_life_seconds=100
    ) == pytest.approx(1.1)
