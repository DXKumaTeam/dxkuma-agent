"""情感态纯函数：三轴、双层、抗溢出/抗刷/负性偏差/非对称锁定。"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, replace
from datetime import datetime

AXIS_BOUND = 1.0
# 非对称锁定区（ADR-0005）：高位抑制负向冲击、低位抑制正向冲击。
# 系数走 DXKUMA_AFFECT_* 静态 config（ADR-0011），默认保守，标定后覆盖。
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

_RATE_KEYS = ("k_valence_positive", "k_valence_negative", "k_energy", "k_dominance")
_RATES_ENV = "DXKUMA_AFFECT_RATES"
_DELTA_ENV = "DXKUMA_AFFECT_OUTCOME_DELTA"


def _env_float(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


@dataclass(frozen=True, slots=True)
class AffectParams:
    """方程系数（静态 config，ADR-0011）；默认保守，标定后由 env 覆盖。"""

    lock_start: float = LOCK_START
    lock_factor: float = LOCK_FACTOR
    compression_floor: float = COMPRESSION_FLOOR
    rates: FastRates = field(default_factory=FastRates)
    outcome_delta: dict[str, float] = field(default_factory=lambda: dict(OUTCOME_DELTA))

    def __post_init__(self) -> None:
        if not 0.0 <= self.lock_start <= 1.0:
            raise ValueError("DXKUMA_AFFECT_LOCK_START 须在 [0,1]")
        if not 0.0 <= self.lock_factor <= 1.0:
            raise ValueError("DXKUMA_AFFECT_LOCK_FACTOR 须在 [0,1]")
        if not 0.0 <= self.compression_floor <= 1.0:
            raise ValueError("DXKUMA_AFFECT_COMPRESSION_FLOOR 须在 [0,1]")

    @classmethod
    def from_env(cls) -> AffectParams:
        """读静态 config；env 缺省即保守默认。"""
        rates = FastRates()
        raw = os.environ.get(_RATES_ENV)
        if raw:
            data = json.loads(raw)
            unknown = set(data) - set(_RATE_KEYS)
            if unknown:
                raise ValueError(f"{_RATES_ENV} 含未知键：{sorted(unknown)}")
            rates = FastRates(**{k: float(v) for k, v in data.items()})
        delta = dict(OUTCOME_DELTA)
        raw = os.environ.get(_DELTA_ENV)
        if raw:
            delta.update({str(k): float(v) for k, v in json.loads(raw).items()})
        return cls(
            lock_start=_env_float("DXKUMA_AFFECT_LOCK_START", LOCK_START),
            lock_factor=_env_float("DXKUMA_AFFECT_LOCK_FACTOR", LOCK_FACTOR),
            compression_floor=_env_float(
                "DXKUMA_AFFECT_COMPRESSION_FLOOR", COMPRESSION_FLOOR
            ),
            rates=rates,
            outcome_delta=delta,
        )


DEFAULT_PARAMS = AffectParams()


def apply_bounded_delta(
    value: float,
    delta: float,
    *,
    bound: float = AXIS_BOUND,
    params: AffectParams = DEFAULT_PARAMS,
) -> float:
    compression = max(params.compression_floor, 1.0 - abs(value) / bound)
    if (delta < 0 and value >= params.lock_start) or (
        delta > 0 and value <= -params.lock_start
    ):
        compression *= params.lock_factor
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
    params: AffectParams = DEFAULT_PARAMS,
    rates: FastRates | None = None,
) -> AffectState:
    if rates is not None:
        params = replace(params, rates=rates)
    v = apply_bounded_delta(current.valence, valence_delta, params=params)
    rate = params.rates.k_valence_negative if v < 0 else params.rates.k_valence_positive
    valence = decay_toward(v, slow.valence, rate=rate)
    energy = decay_toward(
        apply_bounded_delta(current.energy, energy_delta, params=params),
        slow.energy,
        rate=params.rates.k_energy,
    )
    dominance = decay_toward(
        apply_bounded_delta(
            current.dominance,
            params.outcome_delta.get(outcome or "", 0.0),
            params=params,
        ),
        slow.dominance,
        rate=params.rates.k_dominance,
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
    params: AffectParams = DEFAULT_PARAMS,
) -> AffectState:
    return AffectState(
        decay_toward(
            apply_bounded_delta(current.valence, valence_delta, params=params),
            0.0,
            rate=k_slow,
        ),
        decay_toward(
            apply_bounded_delta(current.energy, energy_delta, params=params),
            0.0,
            rate=k_slow,
        ),
        decay_toward(
            apply_bounded_delta(
                current.dominance,
                params.outcome_delta.get(outcome or "", 0.0),
                params=params,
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
