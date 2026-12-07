"""已读延迟纯函数（不读墙钟）。"""

from __future__ import annotations

AXIS_BOUND = 1.0


def delay_for_energy(energy: float, base_seconds: float) -> float:
    return base_seconds * (AXIS_BOUND - energy) / (2 * AXIS_BOUND)


def read_delay(energy: float, *, base_seconds: float, ceiling_seconds: float) -> float:
    return max(0.0, min(delay_for_energy(energy, base_seconds), ceiling_seconds))
