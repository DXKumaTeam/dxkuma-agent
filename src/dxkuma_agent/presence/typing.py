"""打字节奏：分段、延迟与 typing。"""

from __future__ import annotations

import random
import re
from collections.abc import Awaitable, Callable

_SPLIT = re.compile(r"(?<=[。！？!?…\n])")


def split_text(text: str, *, hard: int = 60) -> list[str]:
    out: list[str] = []
    for part in _SPLIT.split(text):
        while len(part) > hard:
            out.append(part[:hard])
            part = part[hard:]
        if part:
            out.append(part)
    return out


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


async def type_segment(
    text: str,
    *,
    energy: float,
    typing: Callable[[], Awaitable[None]] | None,
    sleep: Callable[[float], Awaitable[None]],
    gap_ms: int = 150,
    **kw,
) -> None:
    for i, seg in enumerate(split_text(text)):
        delay = segment_delay_ms(len(seg), energy=energy, **kw)
        if typing is not None and delay >= 500:
            await typing()
        await sleep(delay / 1000)
        if i and gap_ms:
            await sleep(gap_ms / 1000)
