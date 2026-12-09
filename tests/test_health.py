from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import insert

from dxkuma_agent.ops.health import collect, render
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.tables import archive as archive_t
from dxkuma_agent.storage.tables import event as event_t
from dxkuma_agent.storage.tables import fact as fact_t
from dxkuma_agent.storage.tables import relationship_axes as axes_t

CFG = {
    "high_importance_days": 7,
    "high_importance_threshold": 2,
    "tentative_ratio": 0.5,
    "tentative_min": 2,
    "axes_stale_days": 14,
    "axes_threshold": 2,
    "embedding_backlog_hours": 24,
    "embedding_backlog_threshold": 3,
    "embedding_model_stale_threshold": 1,
}


@pytest.fixture
async def db() -> AsyncGenerator[Database]:
    database = Database("sqlite+aiosqlite://")
    await database.create_all()
    yield database
    await database.dispose()


async def seed(db: Database) -> None:
    now = datetime.now(UTC)
    old = now - timedelta(days=30)
    async with db.session() as s:
        for i in range(3):
            await s.execute(
                insert(event_t).values(
                    id=f"e{i}",
                    chat_id="g:1",
                    participants=["u1"],
                    description="d",
                    importance=9,
                    source_ctx="g:1",
                    occurred_at=old,
                    embedded=False,
                    created_at=old,
                )
            )
        for i in range(3):
            await s.execute(
                insert(fact_t).values(
                    id=f"f{i}",
                    user_id="u1",
                    scope="user",
                    scope_id="u1",
                    key=f"k{i}",
                    value="v",
                    status="tentative",
                    promotion_count=0,
                )
            )
        for i in range(2):
            await s.execute(insert(axes_t).values(persona="default", user_id=f"u{i}"))
        await s.execute(
            insert(archive_t).values(
                id="a1",
                chat_id="g:1",
                role="user",
                content="x",
                occurred_at=old,
                embedded=False,
                created_at=old,
            )
        )
    async with db.session() as s:
        for i in range(2):
            await s.execute(
                axes_t.update()
                .where(axes_t.c.user_id == f"u{i}")
                .values(updated_at=old)
            )


async def test_empty_db_all_clear(db: Database) -> None:
    signals = await collect(db, CFG)
    assert not any(s.triggered for s in signals)
    assert "全部在阈值内" in render(signals)


async def test_seeded_thresholds_trigger(db: Database) -> None:
    await seed(db)
    signals = await collect(db, CFG)
    triggered = {s.name for s in signals if s.triggered}
    assert triggered == {
        "high_importance_backlog",
        "tentative_unpromoted",
        "axes_unbacked",
        "embedding_backlog",
    }
    out = render(signals)
    assert "high_importance_backlog：3" in out
    assert "tentative_unpromoted：100%" in out


async def test_ratio_needs_min_samples(db: Database) -> None:
    async with db.session() as s:
        await s.execute(
            insert(fact_t).values(
                id="f1",
                user_id="u1",
                scope="user",
                scope_id="u1",
                key="k",
                value="v",
                status="tentative",
                promotion_count=0,
            )
        )
    signals = await collect(db, CFG)
    sig = next(s for s in signals if s.name == "tentative_unpromoted")
    assert sig.value == 1.0 and not sig.triggered


async def test_skill_index_signals(db: Database, tmp_path) -> None:
    from dxkuma_agent.memory.vectors import SqliteVecStore
    from dxkuma_agent.storage.skills import SqlSkills

    store = SqliteVecStore(str(tmp_path / "v.db"), episodic="e", checkpoint="c", dim=2)
    await store.ensure_collections()
    skills = SqlSkills(db)
    try:
        await skills.upsert("缺索引", "甲")  # PG 有、索引无
        stale_id = await skills.upsert("陈旧", "乙")
        await store.upsert("skill", stale_id, [1.0, 0.0], {"skill_id": stale_id})
        await skills.delete(stale_id)  # 索引有、PG 无
        cfg = CFG | {
            "skill_index_missing_threshold": 1,
            "skill_index_stale_threshold": 1,
        }
        signals = await collect(db, cfg, skills=skills, vectors=store)
    finally:
        await store.close()
    by_name = {s.name: s for s in signals}
    assert by_name["skill_index_missing"].triggered
    assert by_name["skill_index_stale"].triggered


async def test_skill_signals_absent_without_vectors(db: Database) -> None:
    signals = await collect(db, CFG)
    assert not any(s.name.startswith("skill_index_") for s in signals)


async def test_embedding_model_stale_signal(db: Database) -> None:
    now = datetime.now(UTC)
    async with db.session() as s:
        await s.execute(
            insert(event_t).values(
                id="e1",
                chat_id="g:1",
                participants=["u1"],
                description="d",
                source_ctx="g:1",
                occurred_at=now,
                embedded=True,
                embed_model="old-model",
            )
        )
    assert not any(s.name == "embedding_model_stale" for s in await collect(db, CFG))
    by_name = {s.name: s for s in await collect(db, CFG, embedding_model="new-model")}
    assert by_name["embedding_model_stale"].value == 1
    assert by_name["embedding_model_stale"].triggered
