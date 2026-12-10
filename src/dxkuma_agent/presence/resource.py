"""宿主资源态：pressure 采样与 energy 下推（ADR-0005）。"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class ResourceSample:
    pressure: float
    cpu: float
    memory: float


def pressure(cpu: float, memory: float) -> float:
    """CPU 六成、内存四成的综合压力，夹在 [0,1]。"""
    return max(0.0, min(1.0, 0.6 * cpu + 0.4 * memory))


def energy_delta(
    sample: ResourceSample, *, baseline: float = 0.5, scale: float = 0.2
) -> float:
    """只向下推：超过基线才产生负 delta，贴着基线不奖励。"""
    return -max(0.0, sample.pressure - baseline) * scale


class ResourceProbe(Protocol):
    async def sample(self) -> ResourceSample | None: ...


def _read_psutil() -> ResourceSample:
    import psutil

    cpu = psutil.cpu_percent(interval=None) / 100.0
    memory = psutil.virtual_memory().percent / 100.0
    return ResourceSample(pressure(cpu, memory), cpu, memory)


class HostResourceProbe:
    """宿主采样；按间隔缓存，失败也缓存空值避免连打。"""

    def __init__(
        self,
        *,
        interval_seconds: float = 30.0,
        reader: Callable[[], ResourceSample] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._interval = interval_seconds
        self._reader = reader or _read_psutil
        self._clock = clock
        self._cached: tuple[float, ResourceSample | None] | None = None

    async def sample(self) -> ResourceSample | None:
        now = self._clock()
        if self._cached is not None and now - self._cached[0] < self._interval:
            return self._cached[1]
        try:
            value = await asyncio.to_thread(self._reader)
        except Exception:
            value = None
        self._cached = (now, value)
        return value
