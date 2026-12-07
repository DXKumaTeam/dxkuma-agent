"""linger（回合后短暂停留在话题里的余韵）纯函数。

linger 是"说完之后还可能再补一句"的倾向：energy 越高越可能、间隔越短。
是否真的再开口仍由周期两级门决定，linger 只负责排一个可撤销的延迟作业。
"""

from __future__ import annotations

from collections.abc import Callable


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def linger_probability(energy: float) -> float:
    return _clamp(0.15 + 0.35 * (energy + 1.0) / 2.0)


def linger_delay_seconds(
    energy: float,
    *,
    base: float = 8.0,
    span: float = 16.0,
    rng: Callable[[], float] | None = None,
) -> float:
    rng = rng or (lambda: 0.5)
    high_energy = _clamp((energy + 1.0) / 2.0)
    return base + span * (1.0 - high_energy) * (0.5 + 0.5 * rng())
