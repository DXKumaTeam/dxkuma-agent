from datetime import UTC, datetime

from dxkuma_agent.memory.commit import (
    CommitPayload,
    EventEntry,
    FactEntry,
    KnowledgeEntry,
    SentEntry,
)
from dxkuma_agent.memory.ingest import embed_commit


class Emb:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(texts)
        return [[1.0] for _ in texts]


class Vec:
    def __init__(self) -> None:
        self.rows: list[tuple[str, str, dict]] = []

    async def ensure_collections(self) -> None:
        pass

    async def upsert(self, collection: str, id: str, vector, payload) -> None:
        self.rows.append((collection, id, payload))

    async def search(self, collection, vector, *, limit=10) -> list:
        return []

    async def delete(self, collection, id) -> None:
        pass


def payload() -> CommitPayload:
    return CommitPayload(
        events=[
            EventEntry(
                participants=["u1"],
                description="聊了天",
                occurred_at=datetime.now(UTC),
                quotes=["原话"],
            )
        ],
        facts=[FactEntry(user_id="u1", key="名", value="甲")],
        knowledge=[KnowledgeEntry(chat_id="c", trigger_keywords=["k"], content="知")],
        sent=[
            SentEntry(
                message_id="m1", content="嗨", chat_id="c", sent_at=datetime.now(UTC)
            )
        ],
    )


async def test_single_batch_and_limit() -> None:
    emb, vec = Emb(), Vec()
    pl = payload()
    n = await embed_commit(
        pl,
        round_id="r",
        chat_id="c",
        vectors=vec,
        embedder=emb,
        collection="episodic",
        model="m1",
        batch_limit=2,
    )
    assert n == 1
    assert [len(c) for c in emb.calls] == [1]
    assert emb.calls[0][0] == "聊了天\n引用：原话"
    assert [r[1] for r in vec.rows] == ["r:event:0"]
    p = vec.rows[0][2]
    assert (p["kind"], p["chat_id"], p["round_id"], p["importance"]) == (
        "event",
        "c",
        "r",
        5,
    )
    assert p["id"] == pl.events[0].id
    assert p["embed_model"] == "m1"


async def test_empty_payload_no_calls() -> None:
    emb, vec = Emb(), Vec()
    assert (
        await embed_commit(
            CommitPayload(),
            round_id="r",
            chat_id="c",
            vectors=vec,
            embedder=emb,
            collection="episodic",
        )
        == 0
    )
    assert emb.calls == []
