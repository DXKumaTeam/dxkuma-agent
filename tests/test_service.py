from datetime import datetime

from sqlalchemy import select

from dxkuma_agent.domain import ChatKey, InboundEvent, Scope
from dxkuma_agent.memory.commit import CommitPayload, EventEntry, SentEntry
from dxkuma_agent.memory.sent_log import InMemorySentLog
from dxkuma_agent.ops.audit import MemoryAudit
from dxkuma_agent.runner.service import RoundService
from dxkuma_agent.runner.state import Round
from dxkuma_agent.runner.transaction import RoundTransaction
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import event as event_t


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
        self,
        round: Round,
        events: list[InboundEvent],
        tx: RoundTransaction,
        note: str | None = None,
        preamble: str = "",
    ) -> None:
        key = await tx.send("hey")
        await tx.sent(key, "out1")
        await tx.commit(
            CommitPayload(
                events=[
                    EventEntry(
                        participants=["u1"],
                        description="hey",
                        occurred_at=datetime.now(),
                    )
                ],
                sent=[
                    SentEntry(
                        message_id="out1",
                        content="hey",
                        chat_id=round.chat_id,
                        sent_at=datetime.now(),
                    )
                ],
            )
        )


class Slow:
    async def execute(
        self,
        round: Round,
        events: list[InboundEvent],
        tx: RoundTransaction,
        note: str | None = None,
        preamble: str = "",
    ) -> None:
        import asyncio

        await asyncio.sleep(5)


class FakeEmbedder:
    def __init__(self, dim: int = 4, *, fail: bool = False) -> None:
        self.dim = dim
        self.fail = fail
        self.calls: list[list[str]] = []

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if self.fail:
            raise RuntimeError("down")
        self.calls.append(texts)
        return [[float(len(t))] * self.dim for t in texts]


class FakeVectors:
    def __init__(self) -> None:
        self.rows: list[tuple[str, str, list[float], dict]] = []

    async def upsert(
        self, collection: str, id: str, vector: list[float], payload: dict
    ) -> None:
        self.rows.append((collection, id, vector, payload))


def service(
    executor,
    *,
    wall: float = 5,
    embedder=None,
    vectors=None,
    db=None,
) -> tuple[RoundService, MemoryAudit]:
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
            embedder=embedder,
            vectors=vectors,
            embed_batch_limit=2,
            db=db,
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


async def test_commit_embeds_then_archives() -> None:
    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    emb, vec = FakeEmbedder(), FakeVectors()
    svc, audit = service(Committer(), embedder=emb, vectors=vec, db=db)
    try:
        await svc.submit(event())
        await svc._dispatcher.join()
        async with db.session() as s:
            embedded = (await s.execute(select(event_t.c.embedded))).scalar_one()
    finally:
        await db.dispose()
    assert embedded is True
    assert emb.calls[0] == ["hey"]
    episodic = [r for r in vec.rows if r[0] == "episodic"]
    assert episodic and episodic[0][1].endswith(":event:0")
    assert episodic[0][3]["kind"] == "event"
    assert any(r[0] == "checkpoint" for r in vec.rows)
    assert audit.rows[-1]["kind"] == "round_archived"


async def test_embed_failure_degrades_but_archives() -> None:
    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    svc, audit = service(
        Committer(), embedder=FakeEmbedder(fail=True), vectors=FakeVectors(), db=db
    )
    try:
        await svc.submit(event())
        await svc._dispatcher.join()
    finally:
        await db.dispose()
    kinds = [r["kind"] for r in audit.rows]
    assert "ingest_degraded" in kinds
    assert kinds[-1] == "round_archived"
