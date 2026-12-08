from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from dxkuma_agent.storage.archive import (
    ArchiveEntry,
    get_archive_entries,
    visible,
    write_archive,
)
from dxkuma_agent.storage.cleanup import cleanup, forget_chat
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import (
    alias as alias_t,
)
from dxkuma_agent.storage.tables import (
    archive as archive_t,
)
from dxkuma_agent.storage.tables import (
    audit as audit_t,
)
from dxkuma_agent.storage.tables import (
    callback as callback_t,
)
from dxkuma_agent.storage.tables import (
    round as round_t,
)
from dxkuma_agent.storage.tables import (
    sent as sent_t,
)


class Emb:
    async def embed(self, texts):
        return [[1.0] for _ in texts]


class Vecs:
    def __init__(self) -> None:
        self.rows: list[tuple[str, str, dict]] = []
        self.deleted: list[tuple[str, str]] = []

    async def ensure_collections(self) -> None:
        pass

    async def upsert(self, collection, id, vector, payload) -> None:
        self.rows.append((collection, id, payload))

    async def search(self, collection, vector, *, limit=10) -> list:
        return []

    async def delete(self, collection, id) -> None:
        self.deleted.append((collection, id))


@pytest.fixture
async def db() -> AsyncGenerator[Database]:
    database = Database("sqlite+aiosqlite://")
    await database.create_all()
    yield database
    await database.dispose()


def entry(
    text: str, chat_id: str = "p:1", role: str = "user", sender: str | None = "u1"
):
    return ArchiveEntry(
        chat_id=chat_id,
        role=role,
        content=text,
        occurred_at=datetime.now(UTC),
        sender_id=sender,
    )


async def test_write_one_point_per_entry(db: Database) -> None:
    vecs = Vecs()
    n = await write_archive(db, [entry("a"), entry("b")], vectors=vecs, embedder=Emb())
    assert n == 2
    assert len(vecs.rows) == 2
    assert vecs.rows[0][0] == "checkpoint"
    assert "sensitive" not in vecs.rows[0][2]
    async with db.session() as s:
        rows = (await s.execute(select(archive_t))).all()
    assert len(rows) == 2


async def test_archive_pagination(db: Database) -> None:
    await write_archive(db, [entry(f"m{i}") for i in range(5)])
    seen: list[str] = []
    after = None
    while True:
        page = await get_archive_entries(db, "p:1", after=after, limit=2)
        if not page:
            break
        assert len(page) <= 2
        seen.extend(r["content"] for r in page)
        after = page[-1]["id"]
    assert sorted(seen) == [f"m{i}" for i in range(5)]


def test_archive_visibility() -> None:
    e = entry("x")
    assert visible(e, "p:1", None)
    assert visible(e, "g:2", "u1")
    assert not visible(e, "g:2", "u9")


async def test_forget_removes_short_keeps_long(db: Database) -> None:
    await write_archive(db, [entry("a")], vectors=Vecs(), embedder=Emb())
    async with db.session() as s:
        await s.execute(
            sent_t.insert().values(key="k", round_id="r", chat_id="p:1", content="x")
        )
        await s.execute(
            round_t.insert().values(
                id="r", chat_id="p:1", trigger="message", state="archived"
            )
        )
        await s.execute(audit_t.insert().values(kind="x", payload={}, chat_id="p:1"))
        await s.execute(
            alias_t.insert().values(
                id="a1",
                chat_id="p:1",
                scope="user",
                scope_id="u1",
                alias="甲",
                user_id="u1",
            )
        )
    vecs = Vecs()
    counts = await forget_chat(db, vecs, "p:1")
    assert counts["sent"] == 1 and counts["archive"] == 1
    async with db.session() as s:
        assert (await s.execute(select(sent_t))).all() == []
        assert (await s.execute(select(archive_t))).all() == []
        assert len((await s.execute(select(alias_t))).all()) == 1
    assert vecs.deleted and vecs.deleted[0][0] == "checkpoint"


async def test_cleanup_old_only(db: Database) -> None:
    async with db.session() as s:
        await s.execute(
            audit_t.insert().values(
                kind="old", payload={}, ts=datetime.now(UTC) - timedelta(days=40)
            )
        )
        await s.execute(
            callback_t.insert().values(
                id="cb-old",
                kind="old",
                payload={},
                chat_id="p:1",
                created_at=datetime.now(UTC) - timedelta(days=40),
            )
        )
        await s.execute(audit_t.insert().values(kind="new", payload={}))
    removed = await cleanup(db, Vecs(), days=30)
    assert removed == 2
    async with db.session() as s:
        rows = (await s.execute(select(audit_t.c.kind))).all()
        callbacks = (await s.execute(select(callback_t.c.id))).all()
    assert [r[0] for r in rows] == ["new"]
    assert callbacks == []


class BadEmb:
    async def embed(self, texts):
        raise RuntimeError("down")


async def test_archive_failure_threshold(db: Database) -> None:
    import pytest
    from sqlalchemy import select as sel

    from dxkuma_agent.storage.tables import archive_failure as fail_t

    with pytest.raises(RuntimeError):
        await write_archive(
            db, [entry("a")], vectors=Vecs(), embedder=BadEmb(), threshold=3
        )
    with pytest.raises(RuntimeError):
        await write_archive(
            db, [entry("b")], vectors=Vecs(), embedder=BadEmb(), threshold=3
        )
    assert (
        await write_archive(
            db, [entry("c")], vectors=Vecs(), embedder=BadEmb(), threshold=3
        )
        == 1
    )
    async with db.session() as s:
        assert (await s.execute(sel(fail_t))).mappings().one()["failed"] is True
    async with db.session() as s:
        assert len((await s.execute(sel(archive_t))).all()) == 3
