"""Qdrant 向量库：两 collection、建库冻结维度。"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Protocol

from qdrant_client import AsyncQdrantClient, models


@dataclass(slots=True)
class VectorHit:
    id: str
    score: float
    payload: dict[str, Any]


class VectorStore(Protocol):
    async def ensure_collections(self) -> None: ...

    async def upsert(
        self, collection: str, id: str, vector: list[float], payload: dict[str, Any]
    ) -> None: ...

    async def search(
        self, collection: str, vector: list[float], *, limit: int = 10
    ) -> list[VectorHit]: ...

    async def delete(self, collection: str, id: str) -> None: ...


class QdrantStore:
    def __init__(
        self,
        url: str,
        *,
        episodic: str,
        checkpoint: str,
        dim: int,
    ) -> None:
        self._client = AsyncQdrantClient(url=url)
        self._collections = (episodic, checkpoint)
        self._dim = dim

    async def ensure_collections(self) -> None:
        for name in self._collections:
            if not await self._client.collection_exists(name):
                await self._client.create_collection(
                    name,
                    vectors_config=models.VectorParams(
                        size=self._dim, distance=models.Distance.COSINE
                    ),
                )

    @staticmethod
    def _point_id(id: str) -> str:
        return str(uuid.uuid5(uuid.NAMESPACE_OID, id))

    async def upsert(
        self, collection: str, id: str, vector: list[float], payload: dict[str, Any]
    ) -> None:
        await self._client.upsert(
            collection,
            points=[
                models.PointStruct(
                    id=self._point_id(id),
                    vector=vector,
                    payload={**payload, "_id": id},
                )
            ],
        )

    async def search(
        self, collection: str, vector: list[float], *, limit: int = 10
    ) -> list[VectorHit]:
        result = await self._client.query_points(
            collection,
            query=vector,
            limit=limit,
            with_payload=True,
        )
        return [
            VectorHit(
                id=str((p.payload or {}).get("_id", p.id)),
                score=p.score,
                payload=p.payload or {},
            )
            for p in result.points
        ]

    async def delete(self, collection: str, id: str) -> None:
        await self._client.delete(collection, points_selector=[self._point_id(id)])

    async def close(self) -> None:
        await self._client.close()
