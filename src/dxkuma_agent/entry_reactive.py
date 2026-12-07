"""nonebot 入口：门控 → 归一化 → 回合服务。"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from nonebot import get_driver, on_command, on_message
from nonebot.adapters import Event
from nonebot.adapters.onebot.v11 import Bot

from dxkuma_agent.adapters.onebot11 import OneBot11Sender
from dxkuma_agent.adapters.onebot12 import normalize
from dxkuma_agent.config import SETTINGS
from dxkuma_agent.domain import Scope
from dxkuma_agent.gating.minimal import MinimalGate
from dxkuma_agent.memory.embedding import HttpEmbedder
from dxkuma_agent.memory.recall import RecallWeights
from dxkuma_agent.memory.vectors import QdrantStore
from dxkuma_agent.runner.executor_sdk import SdkRoundExecutor
from dxkuma_agent.runner.recovery import recover_stale
from dxkuma_agent.runner.service import RoundService
from dxkuma_agent.storage.audit import SqlAudit
from dxkuma_agent.storage.cleanup import cleanup, forget_chat
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.ingest import SqlIngestJobs
from dxkuma_agent.storage.memory_read import SqlMemory
from dxkuma_agent.storage.rounds import SqlRoundStore
from dxkuma_agent.storage.sent_log import SqlSentLog

driver = get_driver()
_service: RoundService | None = None
_db: Database | None = None
_vectors: QdrantStore | None = None
_embedder: HttpEmbedder | None = None
_gate: MinimalGate | None = None
_cleanup_task: asyncio.Task | None = None


@driver.on_startup
async def _start() -> None:
    global _service, _db, _vectors, _embedder, _cleanup_task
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
    memory = SqlMemory(_db, _vectors)
    weights = RecallWeights(
        recency=SETTINGS.recall_weight_recency,
        importance=SETTINGS.recall_weight_importance,
        relevance=SETTINGS.recall_weight_relevance,
        mood=SETTINGS.recall_weight_mood,
        mood_negative_scale=SETTINGS.recall_mood_negative_scale,
        half_life_seconds=SETTINGS.recall_half_life_seconds,
        profile_threshold=SETTINGS.profile_retention_threshold,
        profile_half_life_seconds=SETTINGS.profile_retention_half_life_seconds,
    )
    executor = SdkRoundExecutor(
        lambda bot: OneBot11Sender(bot),
        cc_bin=SETTINGS.cc_bin,
        model=SETTINGS.model,
        wall_seconds=SETTINGS.round_wall_seconds,
        max_turns=SETTINGS.max_turns_safety,
        persona_path=Path(SETTINGS.persona_path) if SETTINGS.persona_path else None,
        sandbox=SETTINGS.sandbox,
        memory=memory,
        embedder=_embedder,
        recall_weights=weights,
        search_pool=SETTINGS.search_memory_pool,
        search_chars=SETTINGS.search_memory_chars,
        db=_db,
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
        db=_db,
        memory=memory,
        recall_weights=weights,
        recall_top_k=SETTINGS.recall_top_k,
        recall_pool=SETTINGS.recall_candidate_pool,
        snapshot_chars=SETTINGS.snapshot_max_chars,
        knowledge_limit=SETTINGS.knowledge_max_per_turn,
        recent_event_days=SETTINGS.recent_event_days,
        archive_threshold=SETTINGS.archive_failure_threshold,
        lore=[
            (
                int(item.get("priority", 8)),
                str(item.get("content", "")),
                [str(x) for x in item.get("trigger_keywords", [])],
            )
            for item in SETTINGS.persona_lore
        ],
    )
    await recover_stale(_db, audit)

    async def _cleanup_loop() -> None:
        while True:
            try:
                await cleanup(_db, _vectors, SETTINGS.retention_days)
            except Exception:
                pass
            await asyncio.sleep(86400)

    _cleanup_task = asyncio.create_task(_cleanup_loop())


@driver.on_shutdown
async def _stop() -> None:
    if _cleanup_task:
        _cleanup_task.cancel()
    if _service:
        await _service.close()
    if _vectors:
        await _vectors.close()
    if _embedder:
        await _embedder.close()
    if _db:
        await _db.dispose()


matcher = on_message(priority=10)
forget_cmd = on_command("forget", priority=5)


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


@forget_cmd.handle()
async def _on_forget(bot: Bot, event: Event) -> None:
    inbound = normalize(to_onebot12(event))
    if inbound is None:
        return
    if inbound.chat.scope is not Scope.PRIVATE:
        await forget_cmd.finish("私聊里发 /forget 才有效。")
    if _db is None or _vectors is None:
        await forget_cmd.finish("还没准备好。")
    await forget_chat(_db, _vectors, str(inbound.chat))
    await forget_cmd.finish(
        "清掉了本会话的短期上下文；画像和长期记忆只是降权，不物理删除。"
    )


@matcher.handle()
async def _on_message(bot: Bot, event: Event) -> None:
    if _service is None:
        return
    if event.get_plaintext().strip().startswith("/forget"):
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
