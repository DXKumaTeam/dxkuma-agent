"""收集 SDK 响应里的文本块。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any


async def collect_text(messages: AsyncIterator[Any]) -> str:
    parts: list[str] = []
    async for message in messages:
        for block in getattr(message, "content", None) or []:
            text = getattr(block, "text", None)
            if text:
                parts.append(text)
    return "".join(parts)
