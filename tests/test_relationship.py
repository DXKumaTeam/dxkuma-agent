from datetime import UTC, date, datetime, timedelta

import pytest

from dxkuma_agent.memory.relationship import decayed_familiarity, decayed_tension

NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)
TODAY = date(2026, 12, 10)


def test_no_timestamp_keeps_value() -> None:
    assert decayed_tension(0.8, None, now=NOW) == 0.8


def test_halves_each_half_life() -> None:
    assert decayed_tension(0.8, NOW - timedelta(days=7), now=NOW) == pytest.approx(0.4)
    assert decayed_tension(0.8, NOW - timedelta(days=14), now=NOW) == pytest.approx(0.2)


def test_future_timestamp_counts_as_age_zero() -> None:
    assert decayed_tension(0.8, NOW + timedelta(hours=1), now=NOW) == 0.8


def test_naive_timestamp_treated_as_utc() -> None:
    naive = datetime(2026, 12, 3, 12)
    assert decayed_tension(0.8, naive, now=NOW) == pytest.approx(0.4)


def test_half_life_is_configurable() -> None:
    assert decayed_tension(
        0.8, NOW - timedelta(days=1), now=NOW, half_life_seconds=86400
    ) == pytest.approx(0.4)


def test_familiarity_no_date_keeps_value() -> None:
    assert decayed_familiarity(0.6, None, today=TODAY) == 0.6


def test_familiarity_halves_each_half_life() -> None:
    assert decayed_familiarity(
        0.6, TODAY - timedelta(days=90), today=TODAY
    ) == pytest.approx(0.3)
    assert decayed_familiarity(
        0.6, TODAY - timedelta(days=180), today=TODAY
    ) == pytest.approx(0.15)


def test_familiarity_today_and_future_do_not_decay() -> None:
    assert decayed_familiarity(0.6, TODAY, today=TODAY) == 0.6
    assert decayed_familiarity(0.6, TODAY + timedelta(days=1), today=TODAY) == 0.6


def test_familiarity_half_life_is_configurable() -> None:
    assert decayed_familiarity(
        0.6, TODAY - timedelta(days=30), today=TODAY, half_life_days=30
    ) == pytest.approx(0.3)
