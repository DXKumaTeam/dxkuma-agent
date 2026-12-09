"""共享测试夹具。"""

from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest

from dxkuma_agent.storage.engine import Database


@pytest.fixture
async def db() -> AsyncGenerator[Database]:
    database = Database("sqlite+aiosqlite://")
    await database.create_all()
    yield database
    await database.dispose()
