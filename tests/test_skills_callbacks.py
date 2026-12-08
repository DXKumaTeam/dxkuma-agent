from datetime import UTC, datetime, timedelta

import pytest

from dxkuma_agent.storage.callbacks import SqlCallbacks
from dxkuma_agent.storage.drive import SqlDrive
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.skills import SqlSkills


@pytest.fixture
async def db():
    database = Database("sqlite+aiosqlite://")
    await database.create_all()
    yield database
    await database.dispose()


async def test_skills_search_and_get(db: Database) -> None:
    skills = SqlSkills(db)
    await skills.upsert("打招呼", "先看气氛，短句问候")
    await skills.upsert("道歉", "别过度解释，直接认错")
    assert [n for n, _ in await skills.search("气氛")] == ["打招呼"]
    assert {n for n, _ in await skills.search("")} == {"道歉", "打招呼"}
    assert await skills.get("道歉") == "别过度解释，直接认错"
    assert await skills.get("不存在") is None


async def test_callback_cancel_and_due(db: Database) -> None:
    callbacks = SqlCallbacks(db)
    now = datetime.now(UTC)
    later = await callbacks.add(
        "c", content="晚点", source="reminder", fire_at=now + timedelta(hours=1)
    )
    due = await callbacks.add(
        "c", content="现在", source="reminder", fire_at=now - timedelta(seconds=1)
    )
    rows = await callbacks.due(now)
    assert [r["id"] for r in rows] == [due]
    assert await callbacks.cancel(later)
    assert not await callbacks.cancel(later)
    assert [r["id"] for r in await callbacks.due(now + timedelta(hours=2))] == [due]


async def test_note_intent_due(db: Database) -> None:
    drive = SqlDrive(db)
    now = datetime.now(UTC)
    intent = await drive.note_intent(
        "c", "跟进", fire_at=now - timedelta(seconds=1), context_mode=True
    )
    rows = await drive.due_intents("c", now)
    assert [r["id"] for r in rows] == [intent]
    assert rows[0]["context_mode"] == 1
    await drive.take_intent(intent)
    assert await drive.due_intents("c", now) == []
