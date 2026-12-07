from datetime import UTC, datetime

from dxkuma_agent.memory.commit import (
    CommitPayload,
    EventEntry,
    FactEntry,
    KnowledgeEntry,
    SentEntry,
)
from dxkuma_agent.memory.embedding import EmbedError, HttpEmbedder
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

    async def upsert(self, collection: str, id: str, vector, payload) -> None:
        self.rows.append((collection, id, payload))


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


async def test_batches_and_ids() -> None:
    emb, vec = Emb(), Vec()
    n = await embed_commit(
        payload(),
        round_id="r",
        chat_id="c",
        vectors=vec,
        embedder=emb,
        collection="episodic",
        batch_limit=2,
    )
    assert n == 4
    assert [len(c) for c in emb.calls] == [2, 2]
    assert emb.calls[0][0] == "聊了天\n引用：原话"
    assert [r[1] for r in vec.rows] == [
        "r:event:0",
        "r:fact:1",
        "r:sent:2",
        "r:knowledge:3",
    ]
    assert vec.rows[0][2] == {
        "kind": "event",
        "chat_id": "c",
        "round_id": "r",
        "importance": 5,
    }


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


class Resp:
    def __init__(self, status: int, body: dict) -> None:
        self.status_code = status
        self._body = body
        self.text = str(body)

    def json(self) -> dict:
        return self._body


class Client:
    def __init__(self, resp: Resp) -> None:
        self.resp = resp

    async def post(self, *a, **kw) -> Resp:
        return self.resp


async def test_http_embedder_orders_by_index() -> None:
    e = HttpEmbedder("http://x/v1", "m")
    e._client = Client(
        Resp(
            200,
            {"data": [{"index": 1, "embedding": [2]}, {"index": 0, "embedding": [1]}]},
        )
    )
    assert await e.embed(["a", "b"]) == [[1], [2]]


async def test_http_embedder_errors() -> None:
    e = HttpEmbedder("http://x/v1", "m")
    e._client = Client(Resp(500, {}))
    try:
        await e.embed(["a"])
    except EmbedError as exc:
        assert "500" in str(exc)
    else:
        raise AssertionError("未抛错")
    e._client = Client(Resp(200, {"data": []}))
    try:
        await e.embed(["a"])
    except EmbedError:
        pass
    else:
        raise AssertionError("未抛错")
