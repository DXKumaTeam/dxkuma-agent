from datetime import UTC, datetime, timedelta

from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.status import SqlTyping


async def test_typing_ttl() -> None:
    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    status = SqlTyping(db)
    now = datetime(2026, 1, 1, tzinfo=UTC)
    try:
        await status.touch("u1", now=now)
        assert await status.active("u1", ttl_seconds=10, now=now)
        assert not await status.active(
            "u1", ttl_seconds=10, now=now + timedelta(seconds=11)
        )
        assert not await status.active("u2", ttl_seconds=10, now=now)
    finally:
        await db.dispose()
