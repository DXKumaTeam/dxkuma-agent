"""embedding 端口与 OpenAI 兼容 HTTP 实现。"""

from __future__ import annotations

from typing import Any, Protocol

import httpx2


class Embedder(Protocol):
    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class EmbedError(RuntimeError):
    pass


class HttpEmbedder:
    def __init__(
        self,
        url: str,
        model: str,
        *,
        api_key: str | None = None,
        timeout: float = 20.0,
    ) -> None:
        self._url = url.rstrip("/")
        self._model = model
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = httpx2.AsyncClient(timeout=timeout)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        resp = await self._client.post(
            f"{self._url}/embeddings",
            json={"model": self._model, "input": texts},
            headers=self._headers,
        )
        if resp.status_code != 200:
            raise EmbedError(f"embedding {resp.status_code}: {resp.text[:200]}")
        data: list[dict[str, Any]] = resp.json().get("data", [])
        if len(data) != len(texts):
            raise EmbedError("embedding 返回条数不匹配")
        return [item["embedding"] for item in sorted(data, key=lambda d: d["index"])]

    async def close(self) -> None:
        await self._client.aclose()
