"""渐进解锁（按 chat 单调）。"""

from __future__ import annotations


def level(
    *,
    events: int,
    facts: int,
    senders: int,
    previous: float = 0.0,
    events_cap: int = 30,
    facts_cap: int = 12,
    senders_cap: int = 6,
) -> float:
    progress = (
        0.6 * min(1.0, events / events_cap)
        + 0.3 * min(1.0, facts / facts_cap)
        + 0.1 * min(1.0, senders / senders_cap)
    )
    return max(previous, max(0.0, min(1.0, progress)))


def is_cold_start(unlock_level: float, threshold: float = 0.25) -> bool:
    return unlock_level < threshold


def recall_unlocked(unlock_level: float, threshold: float = 0.25) -> bool:
    return unlock_level >= threshold


def relations_unlocked(unlock_level: float, threshold: float = 0.4) -> bool:
    return unlock_level >= threshold


def cold_start_notice() -> str:
    return "这是一个新的部署环境，目前积累的互动与了解还很少。"
