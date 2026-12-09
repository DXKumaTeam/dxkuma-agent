"""跨平台资料拉取：自发候选、隔离后台任务、drift 后写画像。"""

from __future__ import annotations

import asyncio
import json
import re
from datetime import UTC, datetime, timedelta
from typing import Protocol

from dxkuma_agent.domain import ChatKey
from dxkuma_agent.memory.write import write_profile
from dxkuma_agent.reflection.drift import DriftCandidate, DriftGuard
from dxkuma_agent.reflection.parse import strip_fence
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.memory_read import FactRow
from dxkuma_agent.storage.pull import SqlPull

PLATFORM_RE = re.compile(
    r"telegram|twitter|x\.com|github|bilibili|微博|空间|朋友圈|@[A-Za-z0-9_]{3,}", re.I
)
PULL_PROMPT = """你是跨平台资料采集子任务。用工具查看用户在其它平台的公开资料/动态，
只输出 JSON：{"facts":[{"key":"平台","value":"..."}],"summary":"一句话"}
只写公开可见且与人设理解相关的内容，最多 5 条。"""


class ProfileSource(Protocol):
    async def profiles(
        self,
        user_ids: list[str],
        chat: ChatKey,
        actor_id: str,
        *,
        threshold: float,
        half_life_seconds: float,
    ) -> list[FactRow]: ...


class Puller:
    def __init__(
        self,
        db: Database,
        store: SqlPull,
        memory: ProfileSource,
        run,
        reflector,
        persona: str,
        *,
        interval_seconds: float = 86400.0,
        preemptible: bool = True,
        cost=None,
        decisions=None,
        audit=None,
        cap: int = 0,
        busy=None,
    ) -> None:
        self._db = db
        self._store = store
        self._memory = memory
        self._run = run
        self._guard = DriftGuard(
            reflector,
            persona,
            decisions=decisions,
            audit=audit,
            cost=cost,
        )
        self._interval = interval_seconds
        self.preemptible = preemptible
        self._tasks: dict[str, asyncio.Task] = {}
        self._cost = cost
        self._cap = cap
        self._is_busy = busy

    def busy(self, user_id: str) -> bool:
        task = self._tasks.get(user_id)
        return task is not None and not task.done()

    async def platforms(self, user_id: str, chat: ChatKey) -> str:
        profiles = await self._memory.profiles(
            [user_id], chat, user_id, threshold=0.0, half_life_seconds=86400 * 30
        )
        hits = [
            f"{p.key}: {p.value}"
            for p in profiles
            if PLATFORM_RE.search(f"{p.key} {p.value}")
        ]
        return "\n".join(hits[:10])

    async def maybe_start(self, chat: ChatKey, user_id: str) -> bool:
        if not await self._store.enabled(user_id) or self.busy(user_id):
            return False
        if self._is_busy is not None and self._is_busy(str(chat)):
            return False
        if self._cost is not None and await self._cost.over("delegate", self._cap):
            return False
        last = await self._store.last(user_id)
        now = datetime.now(UTC)
        if last is not None:
            if last.tzinfo is None:
                last = last.replace(tzinfo=UTC)
            if now - last < timedelta(seconds=self._interval):
                return False
        hints = await self.platforms(user_id, chat)
        if not hints:
            return False
        if self._cost is not None:
            await self._cost.add("delegate", chat_id=str(chat))
        self._tasks[user_id] = asyncio.create_task(self._work(chat, user_id, hints))
        self._tasks[user_id].add_done_callback(
            lambda _t: self._tasks.pop(user_id, None)
        )
        return True

    async def preempt(self, user_id: str) -> bool:
        if not self.preemptible:
            return False
        task = self._tasks.pop(user_id, None)
        if task is None or task.done():
            return False
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        return True

    async def _work(self, chat: ChatKey, user_id: str, hints: str) -> None:
        try:
            raw = await self._run(
                f"用户（{user_id}）在其他平台的可达信息：\n{hints}\n"
                f"请拉取其公开资料并输出 JSON。",
                str(chat),
            )
            data = json.loads(strip_fence(raw))
            facts = data.get("facts") or []
            summary = str(data.get("summary", "")).strip()
            if self._cost is not None and getattr(raw, "tokens", 0):
                await self._cost.add(
                    "delegate",
                    amount=0.0,
                    tokens=getattr(raw, "tokens", 0),
                    chat_id=str(chat),
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            return
        await asyncio.shield(self._persist(chat, user_id, facts, hints, summary))

    async def _persist(
        self, chat: ChatKey, user_id: str, facts: list, hints: str, summary: str
    ) -> None:
        picked = []
        for fact in facts[:5]:
            key = str(fact.get("key", "")).strip()
            value = str(fact.get("value", "")).strip()
            if key and value:
                picked.append((key, value))
        known = [
            f"{p.key}: {p.value}"
            for p in await self._memory.profiles(
                [user_id], chat, user_id, threshold=0.0, half_life_seconds=86400 * 30
            )
        ]
        allowed = await self._guard.screen(
            str(chat),
            [DriftCandidate("profile", key, value) for key, value in picked],
            known=known,
            provenance=(
                f"其他平台公开资料；入口线索：{hints}；抓取摘要：{summary or '无'}"
            ),
        )
        for (key, value), ok in zip(picked, allowed, strict=True):
            if not ok:
                continue
            await write_profile(
                self._db,
                user_id=user_id,
                key=key,
                value=value,
                chat_id=str(chat),
                round_id="pull",
            )
        await self._store.mark(user_id)
