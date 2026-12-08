"""打字节奏延迟（发送工具消费）。"""

from __future__ import annotations

import random
from collections.abc import Callable


def segment_delay_ms(
    length: int,
    *,
    energy: float,
    base_ms: int = 250,
    per_char_ms: int = 30,
    jitter_ms: int = 300,
    max_ms: int = 6000,
    rng: Callable[[], float] = random.random,
) -> int:
    slow = 1 + 0.25 * (1 - energy)
    jitter = rng() * jitter_ms * (1 - energy)
    return int(max(0, min(max_ms, (base_ms + per_char_ms * length) * slow + jitter)))
