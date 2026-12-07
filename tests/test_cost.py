import pytest

from dxkuma_agent.ops.cost import render
from dxkuma_agent.storage.cost import POOLS, SqlCost
from dxkuma_agent.storage.engine import Database


@pytest.fixture
async def cost() -> SqlCost:
    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    yield SqlCost(db)
    await db.dispose()


async def test_add_used_and_summary(cost: SqlCost) -> None:
    await cost.add("reply", amount=2)
    await cost.add("delegate")
    summary = await cost.summary()
    assert summary["reply"] == pytest.approx(2)
    assert summary["delegate"] == pytest.approx(1)
    assert summary["embedding"] == 0


async def test_over_ignores_zero_cap(cost: SqlCost) -> None:
    await cost.add("delegate")
    assert await cost.over("delegate", 0) is False
    assert await cost.over("delegate", 1) is True
    assert await cost.over("reply", 1) is False


def test_render() -> None:
    text = render({p: 0 for p in POOLS} | {"delegate": 3}, {"delegate": 5})
    assert "委托：3 / 上限 5" in text
    assert "回复：0（无上限）" in text
