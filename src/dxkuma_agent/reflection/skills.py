"""技能写入查重：向量相近即精炼原条目，否则新建；写后维护索引。"""

from __future__ import annotations

from dxkuma_agent.memory.embedding import Embedder
from dxkuma_agent.memory.vectors import VectorStore
from dxkuma_agent.storage.skills import SqlSkills


def merge_skill(existing: str, new: str) -> str:
    """机械融合：新内容已被覆盖则不重复追加。"""
    new = new.strip()
    if not new or new in existing:
        return existing
    return f"{existing.rstrip()}\n{new}"


def skill_text(name: str, content: str) -> str:
    return f"{name}\n{content}"


class SkillWriter:
    """按向量相似度去重写入；无 embedder/向量库时退回按名 upsert。"""

    def __init__(
        self,
        skills: SqlSkills,
        vectors: VectorStore,
        embedder: Embedder,
        *,
        collection: str = "skill",
        threshold: float = 0.85,
    ) -> None:
        self._skills = skills
        self._vectors = vectors
        self._embedder = embedder
        self._collection = collection
        self._threshold = threshold

    async def _embed(self, text: str) -> list[float] | None:
        try:
            return (await self._embedder.embed([text]))[0]
        except Exception:
            return None

    async def write(self, name: str, content: str) -> str:
        vector = await self._embed(skill_text(name, content))
        if vector is None:
            await self._skills.upsert(name, content)
            return name
        try:
            hits = await self._vectors.search(self._collection, vector, limit=1)
        except Exception:
            hits = []
        target = None
        if hits and hits[0].score >= self._threshold:
            target = await self._skills.get_by_id(hits[0].id)
        if target is None:
            skill_id = await self._skills.upsert(name, content)
            await self._index(skill_id, name, content)
            return name
        existing_name, existing_content = target
        merged = merge_skill(existing_content, content)
        await self._skills.update_by_id(hits[0].id, merged)
        await self._index(hits[0].id, existing_name, merged)
        return existing_name

    async def _index(self, skill_id: str, name: str, content: str) -> None:
        vector = await self._embed(skill_text(name, content))
        if vector is None:
            return
        try:
            await self._vectors.upsert(
                self._collection,
                skill_id,
                vector,
                {"skill_id": skill_id, "name": name},
            )
        except Exception:
            pass

    async def backfill(self) -> int:
        """给尚无向量的技能补索引；返回补写条数。"""
        count = 0
        for skill_id, name, content in await self._skills.all():
            await self._index(skill_id, name, content)
            count += 1
        return count
