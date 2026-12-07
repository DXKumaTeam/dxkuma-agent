"""回合服务：入队、事务、收尾。"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Protocol

from dxkuma_agent.domain import InboundEvent
from dxkuma_agent.memory.embedding import Embedder
from dxkuma_agent.memory.ingest import embed_commit
from dxkuma_agent.memory.sent_log import SentLog
from dxkuma_agent.memory.vectors import VectorStore
from dxkuma_agent.ops.audit import AuditSink
from dxkuma_agent.runner.dispatcher import Batch, Dispatcher
from dxkuma_agent.runner.pipeline import Phase, Pipeline
from dxkuma_agent.runner.state import Round, TriggerKind
from dxkuma_agent.runner.transaction import RoundTransaction


class RoundExecutor(Protocol):
    async def execute(
        self,
        round: Round,
        events: list[InboundEvent],
        tx: RoundTransaction,
        note: str | None = None,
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
        pipeline.enter(Phase.SDK)
        try:
            async with asyncio.timeout(self._wall_seconds):
                await self._executor.execute(round, batch.events, tx, note)
        except TimeoutError:
            await tx.degrade("wall_clock")
        except Exception as exc:
            await tx.degrade(f"executor:{type(exc).__name__}")
        pipeline.enter(Phase.EMBED)
        if round.committed and tx.payload and self._embedder and self._vectors:
            try:
                async with asyncio.timeout(self._embed_seconds):
                    await embed_commit(
                        tx.payload,
                        round_id=round.id,
                        chat_id=round.chat_id,
                        vectors=self._vectors,
                        embedder=self._embedder,
                        collection=self._embedding_collection,
                        batch_limit=self._embed_batch_limit,
                    )
            except Exception as exc:
                await tx.degrade(f"embed:{type(exc).__name__}")
        pipeline.enter(Phase.ARCHIVE)
        await tx.close(braked=round.braked)
        if self._round_store:
            await self._round_store.close(round)

    async def close(self) -> None:
        await self._dispatcher.close()
