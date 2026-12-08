import asyncio

import pytest

from dxkuma_agent.runner.delegator import Delegator
from dxkuma_agent.storage.callbacks import SqlCallbacks
from dxkuma_agent.storage.delegate import SqlDelegate
from dxkuma_agent.storage.engine import Database


@pytest.fixture
async def env():
    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    calls = SqlCallbacks(db)
    yield db, SqlDelegate(db), calls
    await db.dispose()


async def drain(d: Delegator) -> None:
    while d._tasks:
        await asyncio.gather(*d._tasks.values(), return_exceptions=True)


async def test_success_creates_callback(env) -> None:
    _db, store, calls = env

    async def run(prompt: str, chat_id: str) -> str:
        return f"结果:{prompt}"

    d = Delegator(store, calls, run)
    task_id = await d.start("c", "查成绩")
    await drain(d)
    assert task_id is not None
    row = await store.by_id(task_id)
    assert row is not None and row["state"] == "done" and row["result"] == "结果:查成绩"
    from datetime import UTC, datetime, timedelta

    due = await calls.due(datetime.now(UTC) + timedelta(seconds=1))
    assert due and due[0]["payload"]["content"] == "结果:查成绩"


async def test_one_per_chat_and_cancel(env) -> None:
    _, store, calls = env
    gate = asyncio.Event()

    async def run(prompt: str, chat_id: str) -> str:
        await gate.wait()
        return "ok"

    d = Delegator(store, calls, run)
    first = await d.start("c", "a")
    assert first is not None
    assert await d.start("c", "b") is None
    assert await d.cancel("c") is True
    gate.set()
    await drain(d)
    row = await store.by_id(first)
    assert row is not None and row["state"] == "cancelled"
    assert (
        await calls.due(__import__("datetime").datetime.now(__import__("datetime").UTC))
        == []
    )
    assert await d.cancel("c") is False


async def test_failure_notifies(env) -> None:
    _, store, calls = env

    async def run(prompt: str, chat_id: str) -> str:
        raise RuntimeError("down")

    d = Delegator(store, calls, run)
    await d.start("c", "a")
    await drain(d)
    from datetime import UTC, datetime, timedelta

    due = await calls.due(datetime.now(UTC) + timedelta(seconds=1))
    assert due and "深挖失败" in due[0]["payload"]["content"]
