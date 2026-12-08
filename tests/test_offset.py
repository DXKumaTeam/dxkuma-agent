from collections.abc import AsyncGenerator

import pytest

from dxkuma_agent.reflection.offset import DEFAULTS, decay, hit_rate, on_outcome
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.offset import SqlOffset


def test_asymmetric_steps_and_bounds() -> None:
    assert on_outcome(0.0, landed=False) == pytest.approx(DEFAULTS["up"])
    assert on_outcome(0.0, landed=True) == pytest.approx(-DEFAULTS["down"])
    assert on_outcome(0.29, landed=False) == pytest.approx(0.3)
    assert on_outcome(-0.19, landed=True) == pytest.approx(-0.2)


def test_decay_toward_zero() -> None:
    assert decay(0.2, hours=1, per_hour=0.1) == pytest.approx(0.1)
    assert decay(-0.2, hours=1, per_hour=0.1) == pytest.approx(-0.1)
    assert decay(0.05, hours=1, per_hour=0.1) == 0.0
    assert decay(0.2, hours=0) == 0.2


def test_hit_rate() -> None:
    assert hit_rate([]) is None
    assert hit_rate(["landed", "fell_flat", "annoyed", None]) == pytest.approx(1 / 3)


@pytest.fixture
async def offsets() -> AsyncGenerator[SqlOffset]:
    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    yield SqlOffset(db)
    await db.dispose()


async def test_store_roundtrip(offsets: SqlOffset) -> None:
    assert await offsets.get("c") == 0.0
    await offsets.set("c", 0.1)
    assert await offsets.get("c") == pytest.approx(0.1)
    await offsets.set("c", -0.05)
    assert [dict(r) for r in await offsets.all()] == [
        {"chat_id": "c", "offset": pytest.approx(-0.05)}
    ]
