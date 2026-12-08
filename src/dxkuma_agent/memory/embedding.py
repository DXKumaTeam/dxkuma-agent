"""embedding 端口（实现见 runner/side_llm.AnyLlmEmbedder）。"""

from __future__ import annotations

from typing import Protocol


class Embedder(Protocol):
    async def embed(self, texts: list[str]) -> list[list[float]]: ...
