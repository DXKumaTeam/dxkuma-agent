"""proactivity offset：有界、不对称步长、朝向基线衰减。"""

from __future__ import annotations

DEFAULTS = {"floor": -0.2, "ceiling": 0.3, "up": 0.04, "down": 0.02}


def _clamp(value: float, floor: float, ceiling: float) -> float:
    return max(floor, min(ceiling, value))


def on_outcome(
    offset: float,
    *,
    landed: bool,
    floor: float = DEFAULTS["floor"],
    ceiling: float = DEFAULTS["ceiling"],
    up_step: float = DEFAULTS["up"],
    down_step: float = DEFAULTS["down"],
) -> float:
    """landed 降阈值（更敢说，步长小）；落空/烦 抬阈值（更安静，步长大）。"""
    return _clamp(
        offset + (-down_step if landed else up_step),
        floor,
        ceiling,
    )


def decay(
    offset: float,
    *,
    hours: float,
    per_hour: float = 0.01,
    floor: float = DEFAULTS["floor"],
    ceiling: float = DEFAULTS["ceiling"],
) -> float:
    if hours <= 0:
        return offset
    if offset > 0:
        return _clamp(offset - per_hour * hours, 0.0, ceiling)
    return _clamp(offset + per_hour * hours, floor, 0.0)


def hit_rate(outcomes: list[str | None]) -> float | None:
    considered = [o for o in outcomes if o in ("landed", "fell_flat", "annoyed")]
    if not considered:
        return None
    return sum(1 for o in considered if o == "landed") / len(considered)
