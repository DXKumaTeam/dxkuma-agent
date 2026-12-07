"""commit 负载 → 向量写入（≤ batch_limit 分批）。"""

from __future__ import annotations

from dxkuma_agent.memory.commit import CommitPayload
from dxkuma_agent.memory.embedding import Embedder
from dxkuma_agent.memory.vectors import VectorStore


def _texts(payload: CommitPayload) -> list[tuple[str, str, dict]]:
    items: list[tuple[str, str, dict]] = []
    for e in payload.events:
        text = e.description
        if e.quotes:
            text += "\n引用：" + "\n".join(e.quotes)
        items.append(("event", text, {"importance": e.importance}))
    for f in payload.facts:
        items.append(("fact", f"{f.key}: {f.value}", {"user_id": f.user_id}))
    for s in payload.sent:
        items.append(("sent", s.content, {}))
    for k in payload.knowledge:
        items.append(("knowledge", k.content, {"importance": k.importance}))
    return [(kind, text, extra) for kind, text, extra in items if text.strip()]


async def embed_commit(
    payload: CommitPayload,
    *,
    round_id: str,
    chat_id: str,
    vectors: VectorStore,
    embedder: Embedder,
    collection: str,
    batch_limit: int = 16,
) -> int:
    items = _texts(payload)
    written = 0
    for start in range(0, len(items), batch_limit):
        chunk = items[start : start + batch_limit]
        vectors_batch = await embedder.embed([text for _, text, _ in chunk])
        for offset, ((kind, _, extra), vector) in enumerate(
            zip(chunk, vectors_batch, strict=True)
        ):
            seq = start + offset
            await vectors.upsert(
                collection,
                f"{round_id}:{kind}:{seq}",
                vector,
                {"kind": kind, "chat_id": chat_id, "round_id": round_id, **extra},
            )
            written += 1
    return written
