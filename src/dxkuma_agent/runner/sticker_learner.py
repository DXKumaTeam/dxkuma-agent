"""贴纸学习：识别 → 漂移判断 → 去重落库（后台 fire-and-forget）。"""

from __future__ import annotations

import asyncio
import json
import time
from collections import deque

from dxkuma_agent.memory.media import StickerRef
from dxkuma_agent.reflection.parse import strip_fence
from dxkuma_agent.storage.stickers import SqlStickers


def describe_prompt(url: str) -> str:
    return f"""看这张 QQ 贴纸并给出一句中文含义描述，只输出 JSON：
{{"meaning": "开心地打滚"}}
贴纸地址：{url}"""


class StickerLearner:
    def __init__(
        self,
        store: SqlStickers,
        reflector,
        persona: str,
        *,
        cost=None,
        concurrency: int = 2,
        per_minute: int = 20,
        cap: int = 0,
    ) -> None:
        self._store = store
        self._reflector = reflector
        self._persona = persona
        self._cost = cost
        self._sem = asyncio.Semaphore(max(1, concurrency))
        self._per_minute = per_minute
        self._cap = cap
        self._recent: deque[float] = deque()
        self._tasks: set[asyncio.Task] = set()

    def _allow(self) -> bool:
        if self._per_minute <= 0:
            return True
        now = time.monotonic()
        while self._recent and now - self._recent[0] >= 60:
            self._recent.popleft()
        if len(self._recent) >= self._per_minute:
            return False
        self._recent.append(now)
        return True

    def submit(self, chat_id: str, refs: list[StickerRef]) -> None:
        for ref in refs:
            if not self._allow():
                return
            task = asyncio.create_task(self._learn(chat_id, ref))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

    async def _learn(self, chat_id: str, ref: StickerRef) -> None:
        async with self._sem:
            await self._learn_one(chat_id, ref)

    async def _learn_one(self, chat_id: str, ref: StickerRef) -> None:
        try:
            if not await self._store.enabled(chat_id):
                return
            if await self._store.known(chat_id, ref.key):
                return
            if self._cost is not None and await self._cost.over(
                "multimodal", self._cap
            ):
                return
            analyze_image = getattr(self._reflector, "analyze_image", None)
            tokens = 0
            if analyze_image is not None and (ref.url or ref.data_base64):
                raw = await analyze_image(
                    describe_prompt(ref.url or ref.key),
                    ref.url,
                    data_base64=ref.data_base64,
                    mime_type=ref.mime_type,
                )
            else:
                raw = await self._reflector.analyze(describe_prompt(ref.key))
            tokens += getattr(raw, "tokens", 0)
            if self._cost is not None:
                await self._cost.add("multimodal", tokens=tokens, chat_id=chat_id)
            meaning = str(json.loads(strip_fence(raw)).get("meaning", "")).strip()
            if not meaning:
                return
            judge_raw = await self._reflector.judge(
                f"人设：{self._persona}\n候选贴纸含义：{meaning}\n"
                '是否与人设冲突？只输出 {"conflict": bool, "reason": "..."}'
            )
            if self._cost is not None and getattr(judge_raw, "tokens", 0):
                await self._cost.add(
                    "multimodal",
                    amount=0.0,
                    tokens=getattr(judge_raw, "tokens", 0),
                    chat_id=chat_id,
                )
            verdict = json.loads(strip_fence(judge_raw))
            if verdict.get("conflict"):
                return
            await self._store.learn(chat_id, ref.key, meaning)
        except Exception:
            return
