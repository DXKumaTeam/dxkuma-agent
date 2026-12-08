"""收集 SDK 响应里的文本块与 token 用量。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

USAGE_KEYS = (
    "input_tokens",
    "output_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
)


class RunText(str):
    """携带本次调用 token 用量的文本，仍是 str。"""

    tokens: int

    def __new__(cls, text: str, tokens: int = 0) -> RunText:
        obj = super().__new__(cls, text)
        obj.tokens = tokens
        return obj


def usage_tokens(message: Any) -> int:
    usage = getattr(message, "usage", None) or {}
    total = 0
    for key in USAGE_KEYS:
        value = usage.get(key)
        if isinstance(value, (int, float)):
            total += int(value)
    return total


async def collect_text(messages: AsyncIterator[Any]) -> RunText:
    parts: list[str] = []
    tokens = 0
    async for message in messages:
        tokens += usage_tokens(message)
        for block in getattr(message, "content", None) or []:
            text = getattr(block, "text", None)
            if text:
                parts.append(text)
    return RunText("".join(parts), tokens)
