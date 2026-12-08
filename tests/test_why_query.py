from datetime import UTC, datetime
from typing import cast

import pytest

from dxkuma_agent.domain import ChatKey, Scope
from dxkuma_agent.memory.recall import RecallWeights
from dxkuma_agent.memory.vectors import VectorStore
from dxkuma_agent.ops.why_query import render, render_offline
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.memory_read import SqlMemory


class Vectors:
    def __init__(self, scores):
        self.scores = scores

    async def search(self, collection, vector, limit=20):
        class Hit:
            def __init__(self, i, s):
                self.payload = {"id": i}
                self.score = s

        return [Hit(i, s) for i, s in self.scores.items()]


def test_render() -> None:
    text = render(
        [
            {
                "id": "e1",
                "description": "聊了成绩",
                "dimensions": {
                    "recency": 1,
                    "importance": 0.5,
                    "relevance": 0.8,
                    "mood": 0.2,
                },
                "total": 2.5,
            }
        ]
    )
    assert "[e1]" in text and "1.00/0.50/0.80/0.20" in text and "2.50" in text
    assert render([]) == "没有候选。"


def test_render_offline() -> None:
    text = render_offline(
        [
            {
                "id": "e1",
                "description": "聊了成绩",
                "occurred_at": datetime(2026, 1, 1, tzinfo=UTC),
            }
        ]
    )
    assert "[e1]" in text and "聊了成绩" in text and "字面匹配" in text
    assert render_offline([]) == "没有候选项（离线字面匹配）。"


@pytest.fixture
async def env():
    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    yield db
    await db.dispose()


async def test_search_text_literal_fallback(env) -> None:
    from sqlalchemy import insert

    from dxkuma_agent.storage.tables import event

    now = datetime.now(UTC)
    async with env.session() as s:
        for eid, desc in (("e1", "聊了成绩"), ("e2", "聊了天气")):
            await s.execute(
                insert(event).values(
                    id=eid,
                    chat_id="p:private:u",
                    participants=["u"],
                    description=desc,
                    quotes=[],
                    importance=5,
                    sensitivity="normal",
                    source_ctx="p:private:u",
                    occurred_at=now,
                )
            )
    mem = SqlMemory(env, cast(VectorStore, Vectors({})))
    rows = await mem.search_text(ChatKey("p", Scope.PRIVATE, "u"), "u", "成绩")
    assert [r["id"] for r in rows] == ["e1"]
    assert await mem.search_text(ChatKey("p", Scope.PRIVATE, "u"), "u", " ") == []


async def test_explain_recall_dimensions(env) -> None:
    from sqlalchemy import insert

    from dxkuma_agent.storage.tables import event

    now = datetime.now(UTC)
    async with env.session() as s:
        await s.execute(
            insert(event).values(
                id="e1",
                chat_id="p:private:u",
                participants=["u"],
                description="x",
                quotes=[],
                importance=10,
                sensitivity="normal",
                source_ctx="p:private:u",
                occurred_at=now,
                mood=[1.0, 1.0],
            )
        )
    mem = SqlMemory(env, cast(VectorStore, Vectors({"e1": 1.0})))
    rows = await mem.explain_recall(
        ChatKey("p", Scope.PRIVATE, "u"),
        "u",
        [1.0, 0.0],
        pool=5,
        weights=RecallWeights(mood=1.0),
        current_mood=(1.0, 1.0),
        now=now,
    )
    assert len(rows) == 1
    d = rows[0]["dimensions"]
    assert d["importance"] == pytest.approx(1.0)
    assert d["relevance"] == pytest.approx(1.0)
    assert d["mood"] == pytest.approx(1.0)
    assert d["recency"] == pytest.approx(1.0)
