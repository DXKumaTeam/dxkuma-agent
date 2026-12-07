"""回合服务：入队、事务、收尾。"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Protocol

from dxkuma_agent.domain import ChatKey, InboundEvent, Scope
from dxkuma_agent.memory.embedding import Embedder
from dxkuma_agent.memory.ingest import embed_commit
from dxkuma_agent.memory.recall import RecallWeights
from dxkuma_agent.memory.sent_log import SentLog
from dxkuma_agent.memory.snapshot import SnapshotData, render_snapshot
from dxkuma_agent.memory.trigger import match
from dxkuma_agent.memory.vectors import VectorStore
from dxkuma_agent.memory.write import write_commit
from dxkuma_agent.ops.audit import AuditSink
from dxkuma_agent.runner.dispatcher import Batch, Dispatcher
from dxkuma_agent.runner.pipeline import Phase, Pipeline
from dxkuma_agent.runner.state import Round, TriggerKind
from dxkuma_agent.runner.transaction import RoundTransaction
from dxkuma_agent.storage.archive import ArchiveEntry, write_archive
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.memory_read import SqlMemory
from dxkuma_agent.storage.tables import event as event_t


class RoundExecutor(Protocol):
    async def execute(
        self,
        round: Round,
        events: list[InboundEvent],
        tx: RoundTransaction,
        note: str | None = None,
        preamble: str = "",
    ) -> None: ...


class RoundStore(Protocol):
    async def create(self, round: Round) -> None: ...

    async def close(self, round: Round) -> None: ...


class RoundService:
    def __init__(
        self,
        executor: RoundExecutor,
        sent_log: SentLog,
        audit: AuditSink,
        *,
        max_sends: int,
        wall_seconds: float,
        concurrency: int,
        queue_limit: int,
        debounce_seconds: float,
        round_store: RoundStore | None = None,
        note_for: Callable[[str], Awaitable[str | None]] | None = None,
        embedder: Embedder | None = None,
        vectors: VectorStore | None = None,
        embedding_collection: str = "episodic",
        embed_batch_limit: int = 16,
        embed_seconds: float = 30.0,
        db: Database | None = None,
        memory: SqlMemory | None = None,
        recall_weights: RecallWeights | None = None,
        recall_top_k: int = 5,
        recall_pool: int = 20,
        snapshot_chars: int = 6000,
        knowledge_limit: int = 5,
        lore: list[tuple[int, str, list[str]]] | None = None,
        recent_event_days: int = 7,
        archive_threshold: int = 3,
    ) -> None:
        self._executor = executor
        self._sent_log = sent_log
        self._audit = audit
        self._wall_seconds = wall_seconds
        self._max_sends = max_sends
        self._round_store = round_store
        self._note_for = note_for
        self._embedder = embedder
        self._vectors = vectors
        self._embedding_collection = embedding_collection
        self._embed_batch_limit = embed_batch_limit
        self._embed_seconds = embed_seconds
        self._db = db
        self._memory = memory
        self._weights = recall_weights or RecallWeights()
        self._recall_top_k = recall_top_k
        self._recall_pool = recall_pool
        self._snapshot_chars = snapshot_chars
        self._knowledge_limit = knowledge_limit
        self._lore = lore or []
        self._recent_event_days = recent_event_days
        self._archive_threshold = archive_threshold
        self._dispatcher = Dispatcher(
            self._handle,
            concurrency=concurrency,
            queue_limit=queue_limit,
            debounce_seconds=debounce_seconds,
        )

    @property
    def sent_log(self) -> SentLog:
        return self._sent_log

    async def submit(self, event: InboundEvent) -> None:
        await self._dispatcher.submit(event)

    async def _assemble(self, batch: Batch, chat: ChatKey, actor_id: str) -> str:
        memory = self._memory
        if memory is None:
            return ""
        senders = list(dict.fromkeys(e.sender_id for e in batch.events))
        data = SnapshotData(
            profiles=await memory.profiles(
                senders,
                chat,
                actor_id,
                threshold=self._weights.profile_threshold,
                half_life_seconds=self._weights.profile_half_life_seconds,
            ),
            axes=await memory.axes(senders),
            edges=[
                e
                for e in await memory.edges(senders, limit=40)
                if e["sensitivity"] != "sensitive"
                or e["source_ctx"] == str(chat)
                or (
                    chat.scope is Scope.PRIVATE
                    and actor_id in (e["user_a"], e["user_b"])
                )
            ][:10],
            intents=await memory.pending_intents(str(chat)),
            recent_events=await memory.recent_events(
                chat,
                actor_id,
                days=self._recent_event_days,
                limit=5,
            ),
            recent_sent=await memory.recent_sent(str(chat)),
        )
        text = "\n".join(e.text or "" for e in batch.events)
        entries = [
            (row.importance, row.canonical_meaning, list(row.trigger_keywords or []))
            for row in await memory.knowledge(str(chat))
        ] + self._lore
        entries.sort(key=lambda x: -x[0])
        data.triggers = match(entries, text, limit=self._knowledge_limit)
        if self._embedder:
            try:
                query = "\n".join(e.text or "" for e in batch.events[-3:])[:400]
                if query.strip():
                    vector = (await self._embedder.embed([query]))[0]
                    data.recalled = await memory.recall(
                        chat,
                        actor_id,
                        vector,
                        limit=self._recall_top_k,
                        pool=self._recall_pool,
                        weights=self._weights,
                        current_mood=await memory.current_mood(str(chat)),
                        exclude={e.id for e in data.recent_events},
                    )
            except Exception as exc:
                await self._audit.write(
                    "recall_failed", chat_id=str(chat), error=type(exc).__name__
                )
        return render_snapshot(data, self._snapshot_chars)

    async def _handle(self, batch: Batch) -> None:
        pipeline = Pipeline()
        pipeline.enter(Phase.ASSEMBLE)
        round = Round(chat_id=batch.chat_id, trigger=TriggerKind.MESSAGE)
        tx = RoundTransaction(
            round, self._sent_log, self._audit, max_sends=self._max_sends
        )
        if self._round_store:
            await self._round_store.create(round)
        await tx.ack()
        round.start(self._wall_seconds)
        note = await self._note_for(batch.chat_id) if self._note_for else None
        preamble = await self._assemble(
            batch, batch.events[0].chat, batch.events[-1].sender_id
        )
        pipeline.enter(Phase.SDK)
        try:
            async with asyncio.timeout(self._wall_seconds):
                await self._executor.execute(round, batch.events, tx, note, preamble)
        except TimeoutError:
            await tx.degrade("wall_clock")
        except Exception as exc:
            await tx.degrade(f"executor:{type(exc).__name__}")
        pipeline.enter(Phase.COMMIT)
        written = False
        if round.committed and tx.payload and self._db:
            try:
                await write_commit(
                    self._db,
                    tx.payload,
                    round.chat_id,
                    round_id=round.id,
                    senders=[(e.sender_id, e.sender_name) for e in batch.events],
                )
                written = True
            except Exception as exc:
                await tx.degrade(f"write:{type(exc).__name__}")
        pipeline.enter(Phase.EMBED)
        if (
            round.committed
            and written
            and tx.payload
            and self._embedder
            and self._vectors
        ):
            try:
                async with asyncio.timeout(self._embed_seconds):
                    n = await embed_commit(
                        tx.payload,
                        round_id=round.id,
                        chat_id=round.chat_id,
                        vectors=self._vectors,
                        embedder=self._embedder,
                        collection=self._embedding_collection,
                        batch_limit=self._embed_batch_limit,
                    )
                if n and self._db:
                    async with self._db.session() as s:
                        await s.execute(
                            event_t.update()
                            .where(
                                event_t.c.id.in_([e.id for e in tx.payload.events[:n]])
                            )
                            .values(embedded=True)
                        )
            except Exception as exc:
                await tx.degrade(f"embed:{type(exc).__name__}")
        pipeline.enter(Phase.ARCHIVE)
        if self._db and self._vectors and self._embedder:
            chat = batch.events[0].chat
            entries = [
                ArchiveEntry(
                    chat_id=str(chat),
                    role="user",
                    sender_id=e.sender_id,
                    content=e.text or "[非文本]",
                    occurred_at=datetime.fromtimestamp(e.at, UTC),
                    round_id=round.id,
                    kind="turn",
                    seq=i,
                )
                for i, e in enumerate(batch.events)
            ] + [
                ArchiveEntry(
                    chat_id=str(chat),
                    role="assistant",
                    content=s.content,
                    occurred_at=s.sent_at,
                    round_id=round.id,
                    kind="sent",
                    seq=i,
                )
                for i, s in enumerate(tx.payload.sent if tx.payload else [])
            ]
            try:
                await write_archive(
                    self._db,
                    entries,
                    vectors=self._vectors,
                    embedder=self._embedder,
                    threshold=self._archive_threshold,
                )
            except Exception as exc:
                await tx.degrade(f"archive:{type(exc).__name__}")
        await tx.close(braked=round.braked)
        if self._round_store:
            await self._round_store.close(round)

    async def close(self) -> None:
        await self._dispatcher.close()
