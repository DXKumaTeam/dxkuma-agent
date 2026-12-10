from datetime import UTC, datetime, timedelta
from itertools import pairwise

import pytest

from dxkuma_agent.config import affect_params_from_env
from dxkuma_agent.memory.affect import (
    AffectParams,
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


def test_params_defaults_match_conservative_constants() -> None:
    p = AffectParams()
    assert (p.lock_start, p.lock_factor, p.compression_floor) == (0.7, 0.5, 0.02)
    assert p.slow_rate == 0.02
    assert p.outcome_delta["landed"] == 0.12


def test_params_rejects_out_of_range() -> None:
    with pytest.raises(ValueError, match="LOCK_START"):
        AffectParams(lock_start=1.2)
    with pytest.raises(ValueError, match="LOCK_FACTOR"):
        AffectParams(lock_factor=-0.1)
    with pytest.raises(ValueError, match="COMPRESSION_FLOOR"):
        AffectParams(compression_floor=2.0)


def test_params_from_env_partial_merge(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DXKUMA_AFFECT_LOCK_START", "0.5")
    monkeypatch.setenv("DXKUMA_AFFECT_LOCK_FACTOR", "0.25")
    monkeypatch.setenv("DXKUMA_AFFECT_COMPRESSION_FLOOR", "0.1")
    monkeypatch.setenv("DXKUMA_AFFECT_RATES", '{"k_energy": 0.4}')
    monkeypatch.setenv("DXKUMA_AFFECT_OUTCOME_DELTA", '{"landed": 0.2}')
    monkeypatch.setenv("DXKUMA_AFFECT_SLOW_RATE", "0.05")
    p = affect_params_from_env()
    assert p.lock_start == 0.5 and p.lock_factor == 0.25
    assert p.compression_floor == 0.1 and p.slow_rate == 0.05
    assert p.rates.k_energy == 0.4 and p.rates.k_dominance == 0.1
    assert p.outcome_delta["landed"] == 0.2 and p.outcome_delta["annoyed"] == -0.15
    # 阈值随 config 走：默认参数下 0.6 未进锁定区，改成 0.5 后进。
    assert apply_bounded_delta(0.6, -0.2) == pytest.approx(0.52)
    assert apply_bounded_delta(0.6, -0.2, params=p) == pytest.approx(0.58)


def test_params_from_env_rejects_unknown_rate_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DXKUMA_AFFECT_RATES", '{"k_bogus": 1}')
    with pytest.raises(ValueError, match="k_bogus"):
        affect_params_from_env()


def test_outcome_delta_follows_params() -> None:
    p = AffectParams(outcome_delta={"landed": 0.3})
    st = update_fast(AffectState(), slow=AffectState(), outcome="landed", params=p)
    # 压缩 1.0，再按 k_dominance=0.1 向 0 衰减。
    assert st.dominance == pytest.approx(0.27)


def test_bounded_delta_compresses_near_edge() -> None:
    assert apply_bounded_delta(0.0, 0.2) == pytest.approx(0.2)
    assert apply_bounded_delta(0.8, 0.2) == pytest.approx(0.84)
    assert apply_bounded_delta(0.99, 0.5) == pytest.approx(1.0)
    assert apply_bounded_delta(0.5, -2) == -0.5


def test_lock_zone_suppresses_counter_shocks() -> None:
    # 反向冲击位移减半：0.2 压缩再乘锁定系数
    assert apply_bounded_delta(0.8, -0.5) == pytest.approx(0.75)
    # 低位得喜同理
    assert apply_bounded_delta(-0.8, 0.5) == pytest.approx(-0.75)
    # 同向冲击不受锁定影响
    assert apply_bounded_delta(0.8, 0.5) == pytest.approx(0.9)


def test_edge_stays_recoverable() -> None:
    assert apply_bounded_delta(-1.0, 0.5) > -1.0
    assert apply_bounded_delta(1.0, -0.5) < 1.0


def test_low_valence_composite_recovery_is_monotone() -> None:
    """锁定 + 负性偏差叠加：持续正向输入能从谷底单调爬出，不振荡越界。"""
    st = AffectState(-0.9, 0, 0)
    values = []
    for _ in range(400):
        st = update_fast(st, slow=AffectState(), valence_delta=0.05, rates=R)
        values.append(st.valence)
    assert all(b >= a for a, b in pairwise(values))
    assert st.valence > 0.2


def test_bound_state_recovers_when_slow_also_at_bound() -> None:
    """快慢同处 -1 时不是吸收态：正向输入必须能把它拉回来。"""
    fast, slow = AffectState(-1, 0, 0), AffectState(-1, 0, 0)
    for _ in range(300):
        fast = update_fast(fast, slow=slow, valence_delta=0.1, rates=R)
        slow = update_slow_group(slow, fast=fast, k_slow=0.1)
    assert fast.valence > -0.9


def test_high_valence_survives_a_shock_burst() -> None:
    st = AffectState(0.9, 0, 0)
    for _ in range(3):
        st = update_fast(st, slow=AffectState(0, 0, 0), valence_delta=-0.1, rates=R)
    assert st.valence > 0.6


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
