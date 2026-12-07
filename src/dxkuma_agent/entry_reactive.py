"""nonebot 入口：归一化事件 → 回合服务。"""

from __future__ import annotations

from typing import Any

from nonebot import get_driver, on_message
from nonebot.adapters import Event

from dxkuma_agent.adapters.onebot12 import normalize
from dxkuma_agent.config import SETTINGS
from dxkuma_agent.memory.vectors import QdrantStore
from dxkuma_agent.runner.executor_noop import EventOnlyExecutor
from dxkuma_agent.runner.service import RoundService
from dxkuma_agent.storage.audit import SqlAudit
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.sent_log import SqlSentLog

driver = get_driver()
_service: RoundService | None = None
_db: Database | None = None
_vectors: QdrantStore | None = None


@driver.on_startup
async def _start() -> None:
    global _service, _db, _vectors
    _db = Database(SETTINGS.pg_dsn)
    _vectors = QdrantStore(
        SETTINGS.qdrant_url,
        episodic=SETTINGS.episodic_collection,
        checkpoint=SETTINGS.checkpoint_collection,
        dim=SETTINGS.embedding_dim,
    )
    await _vectors.ensure_collections()
    _service = RoundService(
        EventOnlyExecutor(),
        SqlSentLog(_db),
        SqlAudit(_db),
        max_sends=SETTINGS.max_sends_per_turn,
        wall_seconds=SETTINGS.round_wall_seconds,
        concurrency=SETTINGS.max_concurrency,
        queue_limit=SETTINGS.queue_limit,
        debounce_seconds=SETTINGS.debounce_seconds,
    )


@driver.on_shutdown
async def _stop() -> None:
    if _service:
        await _service.close()
    if _vectors:
        await _vectors.close()
    if _db:
        await _db.dispose()


matcher = on_message(priority=10)


def to_onebot12(event: Event) -> dict[str, Any]:
    raw = event.model_dump()
    detail = "group" if raw.get("group_id") else "private"
    raw.setdefault("detail_type", detail)
    return raw


@matcher.handle()
async def _on_message(event: Event) -> None:
    if _service is None:
        return
    inbound = normalize(to_onebot12(event))
    if inbound is not None:
        await _service.submit(inbound)
