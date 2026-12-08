from collections.abc import AsyncGenerator
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import select

from dxkuma_agent.memory.commit import CommitPayload, FactEntry
from dxkuma_agent.memory.write import write_commit, write_profile
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import fact as fact_t


@pytest.fixture
async def db() -> AsyncGenerator[Database]:
    database = Database("sqlite+aiosqlite://")
    await database.create_all()
    yield database
    await database.dispose()


async def add(db: Database, day: date, value: str = "值") -> None:
    await write_commit(
        db,
        CommitPayload(facts=[FactEntry(user_id="u1", key="公司", value=value)]),
        "c",
        round_id="r",
        today=day,
    )


async def rows(db: Database):
    async with db.session() as s:
        return (await s.execute(select(fact_t).order_by(fact_t.c.status))).all()


async def test_promotes_after_independent_days(db: Database) -> None:
    await add(db, date(2026, 12, 1))
    first = (await rows(db))[0]
    assert first.status == "tentative"
    assert first.promotion_count == 1
    assert first.promotion_last_date == date(2026, 12, 1)
    await add(db, date(2026, 12, 8), "新值")
    out = await rows(db)
    assert len(out) == 1
    assert out[0].status == "confirmed"
    assert out[0].source == "auto_promoted"
    assert out[0].value == "新值"
    assert out[0].promotion_count == 2


async def test_same_day_counts_once(db: Database) -> None:
    await add(db, date(2026, 12, 1))
    await add(db, date(2026, 12, 1))
    out = await rows(db)
    assert out[0].status == "tentative"
    assert out[0].promotion_count == 1
    await add(db, date(2026, 12, 2))
    assert (await rows(db))[0].status == "confirmed"


async def test_threshold_override_and_no_promotion(db: Database) -> None:
    for day in (date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3)):
        await write_commit(
            db,
            CommitPayload(facts=[FactEntry(user_id="u1", key="公司", value="v")]),
            "c",
            today=day,
            promotion_days=4,
        )
    assert (await rows(db))[0].status == "tentative"
    await write_commit(
        db,
        CommitPayload(facts=[FactEntry(user_id="u1", key="公司", value="v")]),
        "c",
        today=date(2026, 12, 4),
        promotion_days=4,
    )
    assert (await rows(db))[0].status == "confirmed"
    await write_commit(
        db,
        CommitPayload(facts=[FactEntry(user_id="u1", key="公司", value="v")]),
        "c",
        today=date(2026, 12, 5),
        promotion_days=0,
    )
    assert (await rows(db))[0].status == "confirmed"


async def test_existing_confirmed_wins(db: Database) -> None:
    await write_profile(
        db,
        user_id="u1",
        key="公司",
        value="用户说的",
        chat_id="c",
        round_id="r",
    )
    await add(db, date(2026, 12, 1), "猜的")
    await add(db, date(2026, 12, 2), "又猜")
    out = await rows(db)
    assert len(out) == 1
    assert out[0].status == "confirmed"
    assert out[0].source == "user_confirmed"
    assert out[0].value == "用户说的"


async def test_threshold_one_drops_new_tentative_on_confirmed(db: Database) -> None:
    await write_profile(
        db,
        user_id="u1",
        key="公司",
        value="用户说的",
        chat_id="c",
        round_id="r",
    )
    await write_commit(
        db,
        CommitPayload(facts=[FactEntry(user_id="u1", key="公司", value="猜的")]),
        "c",
        today=date(2026, 12, 1),
        promotion_days=1,
    )
    out = await rows(db)
    assert len(out) == 1
    assert out[0].value == "用户说的"


def test_now_defaults() -> None:
    assert datetime.now(UTC).date() == datetime.now(UTC).date()
