"""情感态纯函数：三轴、双层、抗溢出/抗刷/负性偏差/非对称锁定。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

AXIS_BOUND = 1.0
# 非对称锁定区（ADR-0005 2026-07-08）：高位抑制负向冲击、低位抑制正向冲击。
LOCK_START = 0.7
LOCK_FACTOR = 0.5
# 贴边时压缩趋零，留一点底线防"快慢同处边界"变成吸收态。
COMPRESSION_FLOOR = 0.02


@dataclass(frozen=True, slots=True)
class AffectState:
    valence: float = 0.0
    energy: float = 0.0
    dominance: float = 0.0


@dataclass(frozen=True, slots=True)
class FastRates:
    k_valence_positive: float = 0.1
    k_valence_negative: float = 0.05
    k_energy: float = 0.2
    k_dominance: float = 0.1

    def __post_init__(self) -> None:
        if self.k_valence_negative > self.k_valence_positive:
            raise ValueError("负性偏差：k_valence_negative 须 ≤ k_valence_positive")


OUTCOME_DELTA = {"landed": 0.12, "fell_flat": -0.05, "annoyed": -0.15}


def apply_bounded_delta(
    value: float, delta: float, *, bound: float = AXIS_BOUND
) -> float:
    compression = max(COMPRESSION_FLOOR, 1.0 - abs(value) / bound)
    if (delta < 0 and value >= LOCK_START) or (delta > 0 and value <= -LOCK_START):
        compression *= LOCK_FACTOR
    return max(-bound, min(bound, value + delta * compression))


def decay_toward(value: float, target: float, *, rate: float) -> float:
    return value - rate * (value - target)


def is_repeat(
    label: str,
    *,
    last_label: str | None,
    last_time: datetime | None,
    now: datetime,
    window_seconds: float,
) -> bool:
    if last_label != label or last_time is None:
        return False
    return (now - last_time).total_seconds() <= window_seconds


def dampen(delta: float, *, repeat: bool, factor: float) -> float:
    return delta * factor if repeat else delta


def update_fast(
    current: AffectState,
    *,
    slow: AffectState,
    valence_delta: float = 0.0,
    energy_delta: float = 0.0,
    outcome: str | None = None,
    rates: FastRates = FastRates(),
) -> AffectState:
    v = apply_bounded_delta(current.valence, valence_delta)
    rate = rates.k_valence_negative if v < 0 else rates.k_valence_positive
    valence = decay_toward(v, slow.valence, rate=rate)
    energy = decay_toward(
        apply_bounded_delta(current.energy, energy_delta),
        slow.energy,
        rate=rates.k_energy,
    )
    dominance = decay_toward(
        apply_bounded_delta(current.dominance, OUTCOME_DELTA.get(outcome or "", 0.0)),
        slow.dominance,
        rate=rates.k_dominance,
    )
    return AffectState(
        max(-1.0, min(1.0, valence)),
        max(-1.0, min(1.0, energy)),
        max(-1.0, min(1.0, dominance)),
    )


def update_slow_group(
    current: AffectState, *, fast: AffectState, k_slow: float = 0.02
) -> AffectState:
    return AffectState(
        decay_toward(current.valence, fast.valence, rate=k_slow),
        decay_toward(current.energy, fast.energy, rate=k_slow),
        decay_toward(current.dominance, fast.dominance, rate=k_slow),
    )


def update_slow_user(
    current: AffectState,
    *,
    valence_delta: float = 0.0,
    energy_delta: float = 0.0,
    outcome: str | None = None,
    k_slow: float = 0.02,
) -> AffectState:
    return AffectState(
        decay_toward(
            apply_bounded_delta(current.valence, valence_delta), 0.0, rate=k_slow
        ),
        decay_toward(
            apply_bounded_delta(current.energy, energy_delta), 0.0, rate=k_slow
        ),
        decay_toward(
            apply_bounded_delta(
                current.dominance, OUTCOME_DELTA.get(outcome or "", 0.0)
            ),
            0.0,
            rate=k_slow,
        ),
    )


def circadian_nudge(
    hour: int, *, start_hour: int, end_hour: int, amount: float
) -> float:
    if start_hour <= end_hour:
        inside = start_hour <= hour < end_hour
    else:
        inside = hour >= start_hour or hour < end_hour
    return amount if inside else 0.0
