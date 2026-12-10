import asyncio
import json
from datetime import datetime

import pytest
from sqlalchemy import select

from dxkuma_agent.domain import ChatKey, Scope
from dxkuma_agent.runner.puller import Puller
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.memory_read import FactRow
from dxkuma_agent.storage.pull import SqlPull
from dxkuma_agent.storage.tables import fact


class FakeMemory:
    def __init__(self, hints, key="telegram"):
        self.hints = hints
        self.key = key

    async def profiles(self, *a, **kw):
        return [
            FactRow(
                key=self.key,
                value=self.hints,
                status="confirmed",
                importance=10,
                sensitivity="normal",
                source_ctx=None,
                scope_id="u",
                updated_at=datetime.now(),
            )
        ]


class FakeReflector:
    def __init__(self, conflict=False):
        self.conflict = conflict

    async def judge(self, prompt):
        return json.dumps(
            {"verdicts": [{"index": 0, "conflict": self.conflict, "reason": "r"}]}
        )


@pytest.fixture
async def env():
    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    yield db, SqlPull(db)
    await db.dispose()


async def drain(p: Puller) -> None:
    while p._tasks:
        await asyncio.gather(*p._tasks.values(), return_exceptions=True)


def chat() -> ChatKey:
    return ChatKey("p", Scope.PRIVATE, "u")


async def build(env, conflict=False, fail=False, gate=None, decisions=None):
    db, store = env

    async def run(prompt: str, chat_id: str) -> str:
        if gate is not None:
            await gate.wait()
        if fail:
            raise RuntimeError("x")
        return json.dumps({"facts": [{"key": "twitter", "value": "@xyz"}]})

    return Puller(
        db,
        store,
        FakeMemory("@tghandle"),
        run,
        FakeReflector(conflict),
        "猫娘",
        decisions=decisions,
    )


async def test_consent_roundtrip(env) -> None:
    _, store = env
    assert await store.enabled("u") is False
    await store.set("u", True)
    assert await store.enabled("u") is True
    await store.set("u", False)
    assert await store.enabled("u") is False


async def test_revoking_keeps_the_last_pull_time(env) -> None:
    _, store = env
    await store.set("u", True)
    await store.mark("u")
    before = await store.last("u")
    assert before is not None
    await store.set("u", False)
    assert await store.enabled("u") is False
    assert await store.last("u") == before


async def test_start_writes_profile_and_throttles(env) -> None:
    await env[1].set("u", True)
    p = await build(env)
    assert await p.maybe_start(chat(), "u") is True
    await drain(p)
    async with env[0].session() as s:
        row = (await s.execute(select(fact))).mappings().one()
    assert row["key"] == "twitter" and row["scope"] == "user"
    assert await env[1].last("u") is not None
    assert await p.maybe_start(chat(), "u") is False


async def test_no_consent_or_hint(env) -> None:
    p = await build(env)
    assert await p.maybe_start(chat(), "u") is False
    await env[1].set("u", True)
    p2 = Puller(
        env[0],
        env[1],
        FakeMemory("无平台", key="游戏"),
        p._run,
        FakeReflector(),
        "猫娘",
    )
    assert await p2.maybe_start(chat(), "u") is False


async def test_conflict_skips_write_and_leaves_trace(env) -> None:
    from dxkuma_agent.storage.decision import SqlDecisions
    from dxkuma_agent.storage.tables import decision

    await env[1].set("u", True)
    p = await build(env, conflict=True, decisions=SqlDecisions(env[0]))
    await p.maybe_start(chat(), "u")
    await drain(p)
    async with env[0].session() as s:
        rows = (await s.execute(select(fact))).mappings().all()
        veto = (await s.execute(select(decision))).mappings().one()
    assert rows == []
    assert veto["payload"]["lesson"] == "profile"
    assert veto["payload"]["name"] == "twitter"


async def test_preempt_cancels(env) -> None:
    await env[1].set("u", True)
    gate = asyncio.Event()
    p = await build(env, gate=gate)
    await p.maybe_start(chat(), "u")
    assert await p.preempt("u") is True
    assert await p.preempt("u") is False
