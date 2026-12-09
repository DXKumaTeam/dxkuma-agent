"""回合服务调参（与运行时依赖分开）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from dxkuma_agent.memory.recall import RecallWeights


@dataclass(frozen=True, slots=True)
class RoundConfig:
    embedding_collection: str = "episodic"
    embed_model: str = ""
    embed_batch_limit: int = 16
    embed_seconds: float = 30.0
    recall_weights: RecallWeights = field(default_factory=RecallWeights)
    recall_top_k: int = 5
    recall_pool: int = 20
    archive_recall_top_k: int = 3
    snapshot_chars: int = 6000
    knowledge_limit: int = 5
    knowledge_date_window_days: int = 3
    lore: list[tuple[int, str, list[str], date | None]] = field(default_factory=list)
    recent_event_days: int = 7
    archive_threshold: int = 3
    profile_promotion_days: int = 2
    silence_capacity: float = 3.0
    silence_refill: float = 1 / 900
    interrupt_budget_capacity: float = 2.0
    interrupt_budget_refill: float = 1 / 1800
    unlock_floor_scale: float = 0.3
    read_delay_base: float = 0.0
    read_delay_ceiling_private: float = 6.0
    read_delay_ceiling_group: float = 20.0
    read_delay_ceiling_cold: float = 5.0
    circadian_start_hour: int = 0
    circadian_end_hour: int = 6
    circadian_amount: float = -0.15
    recall_unlock_threshold: float = 0.25
    relations_unlock_threshold: float = 0.4
    linger_base: float = 8.0
    linger_span: float = 16.0
    reconnect_base: float = 900.0
    reconnect_partial_ratio: float = 0.5
    override_seconds: float = 120.0
    time_since_min: float = 1800.0
    offset_floor: float = -0.2
    offset_ceiling: float = 0.3
    offset_up: float = 0.04
    offset_down: float = 0.02
    slow_peak_boost: float = 0.1
    slow_half_life: float = 60.0
    slow_window: float = 120.0
    slow_max_per_window: int = 3
    typing_ttl: float = 10.0
    online_ratio: float = 0.2
    cap_reply: int = 0
    cap_proactive: int = 0
    cap_reflection: int = 0
    cap_multimodal: int = 0
    cap_embedding: int = 0
    cap_delegate: int = 0
