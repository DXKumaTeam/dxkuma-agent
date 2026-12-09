"""embedding 端口（实现见 runner/side_llm.AnyLlmEmbedder）。"""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Protocol

METER: ContextVar[list[int] | None] = ContextVar("embed_tokens", default=None)


class Embedder(Protocol):
    async def embed(self, texts: list[str]) -> list[list[float]]: ...


@contextmanager
def embed_meter() -> Generator[list[int]]:
    """收集当前任务内 embedding 的 token 用量，供调用方记账。"""
    sink: list[int] = [0]
    token = METER.set(sink)
    try:
        yield sink
    finally:
        METER.reset(token)


def report_tokens(tokens: int) -> None:
    sink = METER.get()
    if sink is not None and tokens > 0:
        sink[0] += tokens
