"""nonebot 入口：门控 → 归一化 → 回合服务。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from nonebot import get_driver, on_message
from nonebot.adapters import Event
from nonebot.adapters.onebot.v11 import Bot

from dxkuma_agent.adapters.onebot11 import OneBot11Sender
from dxkuma_agent.adapters.onebot12 import normalize
from dxkuma_agent.config import SETTINGS
from dxkuma_agent.gating.minimal import MinimalGate
from dxkuma_agent.memory.embedding import HttpEmbedder
from dxkuma_agent.memory.vectors import QdrantStore
from dxkuma_agent.runner.executor_sdk import SdkRoundExecutor
from dxkuma_agent.runner.recovery import recover_stale
from dxkuma_agent.runner.service import RoundService
from dxkuma_agent.storage.audit import SqlAudit
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.ingest import SqlIngestJobs
from dxkuma_agent.storage.rounds import SqlRoundStore
from dxkuma_agent.storage.sent_log import SqlSentLog

driver = get_driver()
_service: RoundService | None = None
_db: Database | None = None
_vectors: QdrantStore | None = None
_embedder: HttpEmbedder | None = None
_gate: MinimalGate | None = None


@driver.on_startup
async def _start() -> None:
    global _service, _db, _vectors, _embedder
    _db = Database(SETTINGS.pg_dsn)
    _vectors = QdrantStore(
        SETTINGS.qdrant_url,
        episodic=SETTINGS.episodic_collection,
        checkpoint=SETTINGS.checkpoint_collection,
        dim=SETTINGS.embedding_dim,
    )
    await _vectors.ensure_collections()
    if SETTINGS.embedding_url:
        _embedder = HttpEmbedder(
            SETTINGS.embedding_url,
            SETTINGS.embedding_model,
            api_key=SETTINGS.embedding_api_key,
            timeout=SETTINGS.embedding_timeout,
        )
    audit = SqlAudit(_db)
    jobs = SqlIngestJobs(_db)
    executor = SdkRoundExecutor(
        lambda bot: OneBot11Sender(bot),
        cc_bin=SETTINGS.cc_bin,
        model=SETTINGS.model,
        wall_seconds=SETTINGS.round_wall_seconds,
        max_turns=SETTINGS.max_turns_safety,
        persona_path=Path(SETTINGS.persona_path) if SETTINGS.persona_path else None,
        sandbox=SETTINGS.sandbox,
    )
    _service = RoundService(
        executor,
        SqlSentLog(_db),
        audit,
        max_sends=SETTINGS.max_sends_per_turn,
        wall_seconds=SETTINGS.round_wall_seconds,
        concurrency=SETTINGS.max_concurrency,
        queue_limit=SETTINGS.queue_limit,
        debounce_seconds=SETTINGS.debounce_seconds,
        round_store=SqlRoundStore(_db),
        note_for=jobs.take_note,
        embedder=_embedder,
        vectors=_vectors,
        embedding_collection=SETTINGS.episodic_collection,
        embed_batch_limit=SETTINGS.embedding_batch_limit,
        embed_seconds=SETTINGS.embedding_timeout,
    )
    await recover_stale(_db, audit)


@driver.on_shutdown
async def _stop() -> None:
    if _service:
        await _service.close()
    if _vectors:
        await _vectors.close()
    if _embedder:
        await _embedder.close()
    if _db:
        await _db.dispose()


matcher = on_message(priority=10)


def to_onebot12(event: Event) -> dict[str, Any]:
    raw = event.model_dump()
    detail = "group" if raw.get("group_id") else "private"
    raw.setdefault("detail_type", detail)
    return raw


def _ensure_gate(self_id: str) -> MinimalGate:
    global _gate
    if _gate is None or _gate.self_id != self_id:
        _gate = MinimalGate(self_id)
    return _gate


@matcher.handle()
async def _on_message(bot: Bot, event: Event) -> None:
    if _service is None:
        return
    inbound = normalize(to_onebot12(event))
    if inbound is None:
        return
    gate = _ensure_gate(bot.self_id)
    decision = await gate.check(inbound, _service.sent_log)
    if not decision.passed:
        return
    inbound.transport = bot
    await _service.submit(inbound)
