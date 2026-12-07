"""未获回应阶梯。"""

from __future__ import annotations

from datetime import datetime

STAGE_SECONDS = (1800.0, 3600.0, 7200.0)
STAGE_DELTA = ((-0.05, -0.03), (-0.08, -0.05), (-0.12, -0.08))


def crossed(
    sent_at: datetime, stage: int, now: datetime
) -> list[tuple[int, float, float]]:
    out: list[tuple[int, float, float]] = []
    age = (now - sent_at).total_seconds()
    for idx, threshold in enumerate(STAGE_SECONDS[stage:], start=stage):
        if age >= threshold:
            dv, de = STAGE_DELTA[idx]
            out.append((idx + 1, dv, de))
    return out
