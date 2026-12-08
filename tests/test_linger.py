from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

import pytest

from dxkuma_agent.presence.linger import linger_delay_seconds, linger_probability
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.schedule import SqlSchedule


def test_probability_rises_with_energy() -> None:
    assert linger_probability(-1) == pytest.approx(0.15)
    assert linger_probability(0) == pytest.approx(0.325)
    assert linger_probability(1) == pytest.approx(0.5)
    assert linger_probability(5) == pytest.approx(1.0)


def test_delay_shorter_with_energy() -> None:
    low = linger_delay_seconds(-1, rng=lambda: 1.0)
    high = linger_delay_seconds(1, rng=lambda: 1.0)
    assert low == pytest.approx(8 + 16)
    assert high == pytest.approx(8)
    mid = linger_delay_seconds(0, rng=lambda: 0.0)
    assert mid == pytest.approx(8 + 16 * 0.5 * 0.5)


@pytest.fixture
async def sch() -> AsyncGenerator[SqlSchedule]:
    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    yield SqlSchedule(db)
    await db.dispose()


async def test_schedule_replaces_pending(sch: SqlSchedule) -> None:
    fire = datetime.now(UTC) + timedelta(seconds=5)
    first = await sch.schedule_linger("c", fire_at=fire, payload={"x": 1})
    jobs = await sch.due(fire + timedelta(seconds=1))
    assert [j["id"] for j in jobs] == [first]
    second = await sch.schedule_linger("c", fire_at=fire, payload={"x": 2})
    jobs = await sch.due(fire + timedelta(seconds=1))
    assert [j["id"] for j in jobs] == [second]


async def test_cancel_and_finish(sch: SqlSchedule) -> None:
    fire = datetime.now(UTC) + timedelta(seconds=5)
    await sch.schedule_linger("c", fire_at=fire, payload={})
    assert await sch.cancel("c") == 1
    assert await sch.due(fire + timedelta(seconds=1)) == []
    job = await sch.schedule_linger("c", fire_at=fire, payload={})
    await sch.finish(job)
    assert await sch.due(fire + timedelta(seconds=1)) == []


async def test_due_respects_fire_at(sch: SqlSchedule) -> None:
    now = datetime.now(UTC)
    await sch.schedule_linger("c", fire_at=now + timedelta(seconds=9), payload={})
    assert await sch.due(now) == []
    assert len(await sch.due(now + timedelta(seconds=10))) == 1
