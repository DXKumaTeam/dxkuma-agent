from datetime import UTC, datetime, timedelta

import pytest

from dxkuma_agent.memory.affect import (
    AffectState,
    FastRates,
    apply_bounded_delta,
    circadian_nudge,
    dampen,
    is_repeat,
    update_fast,
    update_slow_group,
    update_slow_user,
)

R = FastRates(
    k_valence_positive=0.1, k_valence_negative=0.05, k_energy=0.2, k_dominance=0.1
)


def test_rates_negative_guard() -> None:
    with pytest.raises(ValueError):
        FastRates(k_valence_positive=0.05, k_valence_negative=0.1)


def test_bounded_delta_compresses_near_edge() -> None:
    assert apply_bounded_delta(0.0, 0.2) == pytest.approx(0.2)
    assert apply_bounded_delta(0.8, 0.2) == pytest.approx(0.84)
    assert apply_bounded_delta(0.99, 0.5) == pytest.approx(0.995)
    assert apply_bounded_delta(0.5, -2) == -0.5


def test_fast_update_decays_toward_slow() -> None:
    st = update_fast(
        AffectState(0.5, 0.5, 0.5),
        slow=AffectState(0.0, 0.0, 0.0),
        valence_delta=0.1,
        rates=R,
    )
    assert st.valence == pytest.approx(0.55 * 0.9)
    assert st.energy == pytest.approx(0.5 - 0.2 * 0.5)
    assert st.dominance == pytest.approx(0.5 - 0.1 * 0.5)


def test_negative_valence_decays_slower() -> None:
    neg = update_fast(AffectState(-0.5, 0, 0), slow=AffectState(), rates=R)
    pos = update_fast(AffectState(0.5, 0, 0), slow=AffectState(), rates=R)
    assert abs(neg.valence) > abs(pos.valence)


def test_outcome_moves_dominance_only() -> None:
    st = update_fast(AffectState(), slow=AffectState(), outcome="annoyed", rates=R)
    assert st.dominance == pytest.approx(-0.135)
    assert st.valence == 0.0


def test_repeat_window() -> None:
    now = datetime.now(UTC)
    assert is_repeat(
        "a",
        last_label="a",
        last_time=now - timedelta(seconds=30),
        now=now,
        window_seconds=60,
    )
    assert not is_repeat("b", last_label="a", last_time=now, now=now, window_seconds=60)
    assert not is_repeat(
        "a",
        last_label="a",
        last_time=now - timedelta(seconds=61),
        now=now,
        window_seconds=60,
    )
    assert dampen(0.3, repeat=True, factor=0.3) == pytest.approx(0.09)
    assert dampen(0.3, repeat=False, factor=0.3) == pytest.approx(0.3)


def test_slow_layers() -> None:
    assert update_slow_group(
        AffectState(), fast=AffectState(0.5, 0.5, 0.5), k_slow=0.1
    ) == AffectState(0.05, 0.05, 0.05)
    assert update_slow_user(
        AffectState(0.5, 0, 0), valence_delta=0, k_slow=0.1
    ) == AffectState(0.45, 0, 0)


def test_circadian_cross_midnight() -> None:
    assert circadian_nudge(23, start_hour=23, end_hour=7, amount=-0.1) == -0.1
    assert circadian_nudge(3, start_hour=23, end_hour=7, amount=-0.1) == -0.1
    assert circadian_nudge(12, start_hour=23, end_hour=7, amount=-0.1) == 0.0
