from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from dxkuma_agent.domain import ChatKey, Scope
from dxkuma_agent.memory.commit import CommitPayload, EventEntry, FactEntry
from dxkuma_agent.memory.sent_log import InMemorySentLog
from dxkuma_agent.memory.write import write_commit, write_profile
from dxkuma_agent.ops.audit import MemoryAudit
from dxkuma_agent.runner.state import Round, TriggerKind
from dxkuma_agent.runner.transaction import RoundTransaction
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import affect_fast as affect_t
from dxkuma_agent.storage.tables import event as event_t
from dxkuma_agent.storage.tables import fact as fact_t


@pytest.fixture
async def db() -> AsyncGenerator[Database]:
    database = Database("sqlite+aiosqlite://")
    await database.create_all()
    yield database
    await database.dispose()


def payload() -> CommitPayload:
    return CommitPayload(
        events=[
            EventEntry(
                participants=["u1"],
                description="d",
                occurred_at=datetime.now(UTC),
            )
        ],
        facts=[
            FactEntry(
                user_id="u1",
                key="名字",
                value="甲",
                resolved_subject="u1",
            )
        ],
        interaction_polarity=0.5,
    )


async def count(db: Database, table) -> int:
    async with db.session() as s:
        return (await s.execute(select(func.count()).select_from(table))).scalar_one()


async def test_profile_failure_rolls_back_commit(db: Database) -> None:
    with pytest.raises(ValueError, match="主体未解析"):
        async with db.transaction() as s:
            await write_commit(db, payload(), "c", round_id="r", session=s)
            await write_profile(
                db,
                session=s,
                user_id="他",
                key="k",
                value="v",
                chat_id="c",
                round_id="r",
            )
    assert await count(db, event_t) == 0
    assert await count(db, fact_t) == 0
    assert await count(db, affect_t) == 0


async def test_commit_and_profile_share_one_commit(db: Database) -> None:
    async with db.transaction() as s:
        await write_commit(db, payload(), "c", round_id="r", session=s)
        await write_profile(
            db,
            session=s,
            user_id="u1",
            key="昵称",
            value="阿甲",
            chat_id="c",
            round_id="r",
        )
    async with db.session() as s:
        fact = (
            await s.execute(select(fact_t.c.value).where(fact_t.c.key == "昵称"))
        ).scalar_one()
    assert fact == "阿甲"
    assert await count(db, event_t) == 1
    assert await count(db, affect_t) == 1


async def test_profile_defaults_to_own_transaction(db: Database) -> None:
    await write_profile(db, user_id="u1", key="k", value="v", chat_id="c", round_id="r")
    assert await count(db, fact_t) == 1


def test_queue_profile_holds_fields_until_commit() -> None:
    tx = RoundTransaction(
        Round(
            chat_id=str(ChatKey("onebot11", Scope.PRIVATE, "1")),
            trigger=TriggerKind.MESSAGE,
        ),
        InMemorySentLog(),
        MemoryAudit(),
    )
    tx.queue_profile(user_id="u1", key="k", value="v")
    assert tx.profiles == [{"user_id": "u1", "key": "k", "value": "v"}]
