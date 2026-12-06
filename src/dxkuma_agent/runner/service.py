"""回合服务骨架：入队、超时、事务收尾（SDK 执行器后接）。"""

from __future__ import annotations

import asyncio
from typing import Protocol

from dxkuma_agent.adapters.base import InboundEvent
from dxkuma_agent.memory.sent_log import SentLog
from dxkuma_agent.ops.audit import AuditSink
from dxkuma_agent.runner.dispatcher import Batch, Dispatcher
from dxkuma_agent.runner.state import Round, TriggerKind
from dxkuma_agent.runner.transaction import RoundTransaction


class RoundExecutor(Protocol):
    async def execute(
        self, round: Round, events: list[InboundEvent], tx: RoundTransaction
    ) -> None: ...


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
    ) -> None:
        self._executor = executor
        self._sent_log = sent_log
        self._audit = audit
        self._wall_seconds = wall_seconds
        self._max_sends = max_sends
        self._dispatcher = Dispatcher(
            self._handle,
            concurrency=concurrency,
            queue_limit=queue_limit,
            debounce_seconds=debounce_seconds,
        )

    async def submit(self, event: InboundEvent) -> None:
        await self._dispatcher.submit(event)

    async def _handle(self, batch: Batch) -> None:
        round = Round(chat_id=batch.chat_id, trigger=TriggerKind.MESSAGE)
        tx = RoundTransaction(
            round, self._sent_log, self._audit, max_sends=self._max_sends
        )
        await tx.ack()
        round.start(self._wall_seconds)
        try:
            async with asyncio.timeout(self._wall_seconds):
                await self._executor.execute(round, batch.events, tx)
        except TimeoutError:
            await tx.degrade("wall_clock")
        except Exception as exc:
            await tx.degrade(f"executor:{type(exc).__name__}")
        await tx.close(braked=round.braked)

    async def close(self) -> None:
        await self._dispatcher.close()
