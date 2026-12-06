import pytest
from sqlalchemy import select

from dxkuma_agent.memory.sent_log import DuplicateSend
from dxkuma_agent.storage.audit import SqlAudit
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.sent_log import SqlSentLog
from dxkuma_agent.storage.tables import audit


@pytest.fixture
async def db() -> Database:
    database = Database("sqlite+aiosqlite://")
    await database.create_all()
    yield database
    await database.dispose()


async def test_reserve_and_duplicate(db: Database) -> None:
    log = SqlSentLog(db)
    await log.reserve("k1", round_id="r1", chat_id="g:1", content="hi")
    with pytest.raises(DuplicateSend):
        await log.reserve("k1", round_id="r1", chat_id="g:1", content="hi")


async def test_commit_and_lookup(db: Database) -> None:
    log = SqlSentLog(db)
    await log.reserve("k1", round_id="r1", chat_id="g:1", content="hi")
    await log.commit("k1", "m1")
    rec = await log.by_message("m1")
    assert rec is not None and rec.content == "hi"
    assert [r.key for r in await log.by_round("r1")] == ["k1"]


async def test_release(db: Database) -> None:
    log = SqlSentLog(db)
    await log.reserve("k1", round_id="r1", chat_id="g:1", content="hi")
    await log.release("k1")
    assert await log.by_round("r1") == []


async def test_audit_persists(db: Database) -> None:
    await SqlAudit(db).write("round_ack", round_id="r1")
    async with db.session() as s:
        rows = (await s.execute(select(audit))).mappings().all()
    assert rows[0]["kind"] == "round_ack"
    assert rows[0]["payload"] == {"round_id": "r1"}
