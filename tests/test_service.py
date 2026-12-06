from datetime import datetime

from dxkuma_agent.adapters.base import ChatKey, InboundEvent, Scope
from dxkuma_agent.memory.commit import CommitPayload, SentEntry
from dxkuma_agent.memory.sent_log import InMemorySentLog
from dxkuma_agent.ops.audit import MemoryAudit
from dxkuma_agent.runner.service import RoundService
from dxkuma_agent.runner.state import Round
from dxkuma_agent.runner.transaction import RoundTransaction


def event() -> InboundEvent:
    return InboundEvent(
        message_id="m1",
        chat=ChatKey("test", Scope.PRIVATE, "c1"),
        sender_id="u1",
        sender_name="u",
        text="hi",
    )


class Committer:
    async def execute(
        self, round: Round, events: list[InboundEvent], tx: RoundTransaction
    ) -> None:
        key = await tx.send("hey")
        await tx.sent(key, "out1")
        await tx.commit(
            CommitPayload(
                sent=[
                    SentEntry(
                        message_id="out1",
                        content="hey",
                        chat_id=round.chat_id,
                        sent_at=datetime.now(),
                    )
                ]
            )
        )


class Slow:
    async def execute(
        self, round: Round, events: list[InboundEvent], tx: RoundTransaction
    ) -> None:
        import asyncio

        await asyncio.sleep(5)


def service(executor, *, wall: float = 5) -> tuple[RoundService, MemoryAudit]:
    audit = MemoryAudit()
    return (
        RoundService(
            executor,
            InMemorySentLog(),
            audit,
            max_sends=4,
            wall_seconds=wall,
            concurrency=2,
            queue_limit=10,
            debounce_seconds=0,
        ),
        audit,
    )


async def test_committed_round_archives() -> None:
    svc, audit = service(Committer())
    await svc.submit(event())
    await svc._dispatcher.join()
    kinds = [r["kind"] for r in audit.rows]
    assert kinds[:2] == ["round_ack", "commit"]
    assert kinds[-1] == "round_archived"


async def test_wall_clock_degrades() -> None:
    svc, audit = service(Slow(), wall=0.01)
    await svc.submit(event())
    await svc._dispatcher.join()
    kinds = [r["kind"] for r in audit.rows]
    assert "ingest_degraded" in kinds
    assert kinds[-1] == "round_failed"
