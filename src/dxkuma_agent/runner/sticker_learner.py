"""贴纸学习：识别 → 漂移判断 → 去重落库（后台 fire-and-forget）。"""

from __future__ import annotations

import asyncio
import json

from dxkuma_agent.reflection.parse import strip_fence
from dxkuma_agent.storage.stickers import SqlStickers


def describe_prompt(url: str) -> str:
    return f"""看这张 QQ 贴纸并给出一句中文含义描述，只输出 JSON：
{{"meaning": "开心地打滚"}}
贴纸地址：{url}"""


class StickerLearner:
    def __init__(
        self, store: SqlStickers, reflector, persona: str, *, cost=None
    ) -> None:
        self._store = store
        self._reflector = reflector
        self._persona = persona
        self._cost = cost
        self._tasks: set[asyncio.Task] = set()

    def submit(self, chat_id: str, refs: list[str]) -> None:
        for ref in refs:
            task = asyncio.create_task(self._learn(chat_id, ref))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

    async def _learn(self, chat_id: str, ref: str) -> None:
        try:
            if not await self._store.enabled(chat_id):
                return
            if await self._store.known(chat_id, ref):
                return
            analyze_image = getattr(self._reflector, "analyze_image", None)
            if analyze_image is not None and ref.startswith(("http://", "https://")):
                raw = await analyze_image(describe_prompt(ref), ref)
            else:
                raw = await self._reflector.analyze(describe_prompt(ref))
            if self._cost is not None:
                await self._cost.add("multimodal", chat_id=chat_id)
            meaning = str(json.loads(strip_fence(raw)).get("meaning", "")).strip()
            if not meaning:
                return
            verdict = json.loads(
                strip_fence(
                    await self._reflector.judge(
                        f"人设：{self._persona}\n候选贴纸含义：{meaning}\n"
                        '是否与人设冲突？只输出 {"conflict": bool, "reason": "..."}'
                    )
                )
            )
            if verdict.get("conflict"):
                return
            await self._store.learn(chat_id, ref, meaning)
        except Exception:
            return
