"""运行配置（env 驱动，无 IO）。"""

from __future__ import annotations

import os
from dataclasses import dataclass


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


def _float(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


@dataclass(frozen=True, slots=True)
class Settings:
    cc_bin: str = os.environ.get("DXKUMA_CC_BIN", "claude")
    model: str | None = os.environ.get("DXKUMA_MODEL") or None
    max_concurrency: int = _int("DXKUMA_MAX_CONCURRENCY", 64)
    target_concurrency: int = _int("DXKUMA_TARGET_CONCURRENCY", 50)
    queue_limit: int = _int("DXKUMA_QUEUE_LIMIT", 200)
    queue_wait_seconds: float = _float("DXKUMA_QUEUE_WAIT_SECONDS", 60.0)
    round_wall_seconds: float = _float("DXKUMA_ROUND_WALL_SECONDS", 120.0)
    max_sends_per_round: int = _int("DXKUMA_MAX_SENDS_PER_ROUND", 4)
    brake_layer1: int = _int("DXKUMA_BRAKE_LAYER1", 6)
    brake_layer2: int = _int("DXKUMA_BRAKE_LAYER2", 10)
    max_turns_safety: int = _int("DXKUMA_MAX_TURNS_SAFETY", 50)
    debounce_seconds: float = _float("DXKUMA_DEBOUNCE_SECONDS", 0.8)
    retention_days: int = _int("DXKUMA_RETENTION_DAYS", 30)
    embedding_batch_limit: int = _int("DXKUMA_EMBEDDING_BATCH_LIMIT", 16)
    delegate_concurrency: int = _int("DXKUMA_DELEGATE_CONCURRENCY", 8)
    pg_dsn: str = os.environ.get(
        "DXKUMA_PG_DSN",
        "postgresql+asyncpg://dxkuma:dxkuma@localhost:5432/dxkuma",
    )
    qdrant_url: str = os.environ.get("DXKUMA_QDRANT_URL", "http://localhost:6333")
    episodic_collection: str = os.environ.get("DXKUMA_EPISODIC_COLLECTION", "episodic")
    checkpoint_collection: str = os.environ.get(
        "DXKUMA_CHECKPOINT_COLLECTION", "checkpoint"
    )
    embedding_dim: int = _int("DXKUMA_EMBEDDING_DIM", 1024)


SETTINGS = Settings()
