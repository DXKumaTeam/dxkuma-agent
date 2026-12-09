from datetime import UTC, datetime, timedelta

import pytest

from dxkuma_agent.presence.ambient import ema, instant_rate, nudge
from dxkuma_agent.storage.affect import SqlAffect
from dxkuma_agent.storage.ambient import SqlAmbient
from dxkuma_agent.storage.engine import Database


def test_rate_and_ema() -> None:
    assert instant_rate(0) == 1.0
    assert instant_rate(2) == 0.5
    assert ema(0.0, 1.0, alpha=0.1) == pytest.approx(0.1)
    assert ema(0.1, 0.0, alpha=0.1) == pytest.approx(0.09)


def test_nudge_clamped() -> None:
    assert nudge(0.05) == pytest.approx(0.0)
    assert nudge(1.0, limit=0.02) == pytest.approx(0.02)
    assert nudge(0.0, limit=0.02) == pytest.approx(-0.015)


@pytest.fixture
async def env():
    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    yield db
    await db.dispose()


async def test_beat_warms_then_cools(env) -> None:
    amb = SqlAmbient(env)
    now = datetime(2026, 1, 1, tzinfo=UTC)
    first = await amb.beat("p:group:g", now=now)
    assert first > 0
    quiet = await amb.beat("p:group:g", now=now + timedelta(minutes=5))
    assert quiet < first


async def test_apply_ambient_moves_fast(env) -> None:
    affect = SqlAffect(env)
    await affect.apply_ambient("p:group:g", delta=0.02)
    state = await affect.effective_fast(
        "p:group:g",
        now=datetime(2026, 1, 1, 15, tzinfo=UTC),
        start_hour=12,
        end_hour=13,
    )
    assert state.valence == pytest.approx(0.0) and state.energy > 0
