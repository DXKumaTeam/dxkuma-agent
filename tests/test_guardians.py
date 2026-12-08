import pytest

from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.guardian import SqlGuardians


@pytest.fixture
async def store():
    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    yield db, SqlGuardians(db)
    await db.dispose()


async def test_add_exists_remove(store) -> None:
    _db, guardians = store
    assert await guardians.exists("1") is False
    await guardians.add("1")
    await guardians.add("1")
    assert await guardians.exists("1") is True
    assert await guardians.all() == ["1"]
    assert await guardians.remove("1") is True
    assert await guardians.remove("1") is False


async def test_seed_only_when_empty(store) -> None:
    _db, guardians = store
    assert await guardians.seed(["1", "2", "1", ""]) == 2
    assert await guardians.all() == ["1", "2"]
    assert await guardians.seed(["3"]) == 0


async def test_is_admin_open_until_first_add(monkeypatch) -> None:
    import dxkuma_agent.entry_reactive as er

    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    guardians = SqlGuardians(db)
    monkeypatch.setattr(er, "_guardians", guardians)
    try:
        assert await er._is_admin("any") is True
        await guardians.add("100")
        assert await er._is_admin("100") is True
        assert await er._is_admin("any") is False
        assert await guardians.remove("100") is True
        assert await er._is_admin("any") is True
    finally:
        await db.dispose()
