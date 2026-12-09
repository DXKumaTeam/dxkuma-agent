from pathlib import Path
from typing import cast

import pytest
from sqlalchemy import select

from dxkuma_agent.memory.vectors import SqliteVecStore, VectorStore
from dxkuma_agent.reflection.parse import Lesson
from dxkuma_agent.reflection.skills import SkillWriter, merge_skill
from dxkuma_agent.runner.executor_sdk import ExecutorConfig, SdkRoundExecutor
from dxkuma_agent.runner.reflection import ReflectionLoop
from dxkuma_agent.storage.decision import SqlDecisions
from dxkuma_agent.storage.drive import SqlDrive
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.memory_read import SqlMemory
from dxkuma_agent.storage.offset import SqlOffset
from dxkuma_agent.storage.skills import SqlSkills
from dxkuma_agent.storage.tables import skill


class FakeEmbedder:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.calls = 0

    async def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        if self.fail:
            raise RuntimeError("down")
        return [self._vec(t) for t in texts]

    @staticmethod
    def _vec(text: str) -> list[float]:
        if "少@" in text:
            return [1.0, 0.0]
        if "@全体" in text:
            return [0.98, 0.199]
        return [0.0, 1.0]


@pytest.fixture
async def env(tmp_path: Path):
    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    store = SqliteVecStore(
        str(tmp_path / "vec.db"), episodic="episodic", checkpoint="checkpoint", dim=2
    )
    await store.ensure_collections()
    yield db, SqlSkills(db), store
    await store.close()
    await db.dispose()


def writer(skills, store, embedder, threshold=0.85) -> SkillWriter:
    return SkillWriter(skills, store, embedder, collection="skill", threshold=threshold)


def test_merge_skill_keeps_existing_on_substring() -> None:
    assert merge_skill("先看气氛\n短句", "短句") == "先看气氛\n短句"
    assert merge_skill("先看气氛", "短句") == "先看气氛\n短句"
    assert merge_skill("先看气氛", "  ") == "先看气氛"


async def test_new_skill_indexed(env) -> None:
    _db, skills, store = env
    w = writer(skills, store, FakeEmbedder())
    assert await w.write("少@", "重要才@全体") == "少@"
    assert await skills.get("少@") == "重要才@全体"
    hits = await store.search("skill", [1.0, 0.0], limit=1)
    assert hits[0].payload["name"] == "少@"


async def test_near_skill_merges_into_existing(env) -> None:
    db, skills, store = env
    w = writer(skills, store, FakeEmbedder())
    await w.write("少@", "重要才@全体")
    assert await w.write("别乱@", "@全体只在重要时") == "少@"
    assert await skills.get("少@") == "重要才@全体\n@全体只在重要时"
    async with db.session() as s:
        assert len((await s.execute(select(skill.c.id))).all()) == 1


async def test_merge_is_idempotent(env) -> None:
    _db, skills, store = env
    w = writer(skills, store, FakeEmbedder())
    await w.write("少@", "重要才@全体")
    await w.write("别乱@", "@全体只在重要时")
    await w.write("再@", "@全体只在重要时")
    assert await skills.get("少@") == "重要才@全体\n@全体只在重要时"


async def test_far_skill_creates_new_row(env) -> None:
    db, skills, store = env
    w = writer(skills, store, FakeEmbedder())
    await w.write("少@", "重要才@全体")
    assert await w.write("打招呼", "先看气氛") == "打招呼"
    async with db.session() as s:
        assert len((await s.execute(select(skill.c.id))).all()) == 2


async def test_embed_failure_falls_back_to_upsert(env) -> None:
    _db, skills, store = env
    w = writer(skills, store, FakeEmbedder(fail=True))
    await w.write("少@", "重要才@全体")
    assert await skills.get("少@") == "重要才@全体"


async def test_backfill_indexes_existing(env) -> None:
    _db, skills, store = env
    await skills.upsert("老技能", "旧内容")
    w = writer(skills, store, FakeEmbedder())
    assert await w.backfill() == 1
    hits = await store.search("skill", [0.0, 1.0], limit=1)
    assert hits[0].payload["name"] == "老技能"


async def test_rebuild_removes_stale_and_fills_missing(env) -> None:
    _db, skills, store = env
    w = writer(skills, store, FakeEmbedder())
    await w.write("保留", "甲")
    stale_id = await skills.upsert("陈旧", "乙")
    await w._index(stale_id, "陈旧", "乙")
    await skills.delete(stale_id)
    missing_id = await skills.upsert("缺索引", "丙")
    missing, stale = await w.audit()
    assert stale == {stale_id} and missing == {missing_id}
    assert await w.rebuild() == 2
    assert await w.audit() == (set(), set())
    assert set(await store.list_ids("skill")) == {
        skill_id for skill_id, _, _ in await skills.all()
    }


async def test_reflection_loop_uses_writer(env) -> None:
    db, skills, store = env
    loop = ReflectionLoop(
        db,
        SqlDrive(db),
        SqlMemory(db, cast(VectorStore, object())),
        SqlOffset(db),
        skills,
        SqlDecisions(db),
        reflector=None,
        persona="猫娘",
        vectors=store,
        embedder=FakeEmbedder(),
    )
    await loop._commit("c", Lesson(kind="skill", name="少@", value="重要才@全体"), "r")
    assert await skills.get("少@") == "重要才@全体"
    assert await loop.backfill_skills() == 0


def executor(skills, store, embedder) -> SdkRoundExecutor:
    return SdkRoundExecutor(
        lambda _chat: None,
        config=ExecutorConfig(cc_bin="claude", model=None, wall_seconds=1, max_turns=1),
        skills=skills,
        vectors=store,
        embedder=embedder,
    )


async def test_skill_candidates_prefer_vector(env) -> None:
    _db, skills, store = env
    w = writer(skills, store, FakeEmbedder())
    await w.write("少@", "重要才@全体")
    await w.write("打招呼", "先看气氛")
    rows, used = await executor(skills, store, FakeEmbedder())._skill_candidates("少@")
    assert used is True
    assert rows[0][0] == "少@"


async def test_skill_candidates_fall_back_to_literal(env) -> None:
    _db, skills, store = env
    w = writer(skills, store, FakeEmbedder())
    await w.write("少@", "重要才@全体")
    rows, used = await executor(
        skills, store, FakeEmbedder(fail=True)
    )._skill_candidates("重要才")
    assert used is False
    assert [r[0] for r in rows] == ["少@"]


async def test_skill_candidates_literal_when_embedding_over(env) -> None:
    from dxkuma_agent.storage.cost import SqlCost

    db, skills, store = env
    w = writer(skills, store, FakeEmbedder())
    await w.write("少@", "重要才@全体")
    cost = SqlCost(db)
    await cost.add("embedding", tokens=10)
    ex = executor(skills, store, FakeEmbedder())
    ex._cost, ex._cfg.embedding_cap = cost, 1
    rows, used = await ex._skill_candidates("重要才")
    assert used is False
    assert [r[0] for r in rows] == ["少@"]


async def test_skill_candidates_empty_query_lists_all(env) -> None:
    _db, skills, store = env
    w = writer(skills, store, FakeEmbedder())
    await w.write("少@", "重要才@全体")
    rows, used = await executor(skills, store, FakeEmbedder())._skill_candidates("")
    assert used is False
    assert [r[0] for r in rows] == ["少@"]
