import asyncio
import json
from collections.abc import AsyncGenerator

import pytest

from dxkuma_agent.domain import ChatKey, InboundEvent, Scope
from dxkuma_agent.memory.media import StickerRef
from dxkuma_agent.runner.context import render_batch
from dxkuma_agent.runner.sticker_learner import StickerLearner
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.stickers import SqlStickers


class Fake:
    def __init__(self, conflict=False):
        self.conflict = conflict
        self.analyzed = []
        self.images = []

    async def analyze(self, prompt: str) -> str:
        self.analyzed.append(prompt)
        return json.dumps({"meaning": "开心地打滚"})

    async def analyze_image(self, prompt: str, url: str | None = None, **kw) -> str:
        self.images.append(url or kw.get("data_base64"))
        return await self.analyze(prompt)

    async def judge(self, prompt: str) -> str:
        return json.dumps(
            {"verdicts": [{"index": 0, "conflict": self.conflict, "reason": "r"}]}
        )


class Costs:
    def __init__(self, over: bool = False):
        self.pools = []
        self.over_flag = over

    async def add(self, pool: str, **kw) -> None:
        self.pools.append(pool)

    async def over(self, pool: str, cap: int) -> bool:
        return self.over_flag


class SlowFake(Fake):
    def __init__(self):
        super().__init__()
        self.inflight = 0
        self.peak = 0

    async def analyze(self, prompt: str) -> str:
        self.inflight += 1
        self.peak = max(self.peak, self.inflight)
        await asyncio.sleep(0.01)
        self.inflight -= 1
        return await super().analyze(prompt)


@pytest.fixture
async def store() -> AsyncGenerator[SqlStickers]:
    db = Database("sqlite+aiosqlite://")
    await db.create_all()
    yield SqlStickers(db)
    await db.dispose()


async def drain(learner: StickerLearner) -> None:
    while learner._tasks:
        await asyncio.gather(*learner._tasks, return_exceptions=True)


async def test_enabled_roundtrip(store: SqlStickers) -> None:
    assert await store.enabled("c") is False
    await store.set_enabled("c", True)
    assert await store.enabled("c") is True
    await store.set_enabled("c", False)
    assert await store.enabled("c") is False


async def test_learn_dedupes_and_skips_when_off(store: SqlStickers) -> None:
    learner = StickerLearner(store, Fake(), "猫娘")
    learner.submit("c", [StickerRef("u1")])
    await drain(learner)
    assert await store.known("c", "u1") is False
    await store.set_enabled("c", True)
    learner.submit("c", [StickerRef("u1"), StickerRef("u1")])
    await drain(learner)
    assert await store.known("c", "u1") is True
    rows = await store.all("c")
    assert len(rows) == 1 and rows[0]["meaning"] == "开心地打滚"
    hits = await store.search("c", "打滚")
    assert len(hits) == 1
    learner.submit("c", [StickerRef("u1")])
    await drain(learner)
    assert len(await store.all("c")) == 1


async def test_conflict_vetoes_and_leaves_trace(store: SqlStickers) -> None:
    from sqlalchemy import select

    from dxkuma_agent.storage.decision import SqlDecisions
    from dxkuma_agent.storage.tables import decision

    await store.set_enabled("c", True)
    decisions = SqlDecisions(store._db)
    learner = StickerLearner(store, Fake(conflict=True), "猫娘", decisions=decisions)
    learner.submit("c", [StickerRef("u1")])
    await drain(learner)
    assert await store.all("c") == []
    async with store._db.session() as s:
        row = (await s.execute(select(decision))).mappings().one()
    assert row["payload"]["lesson"] == "sticker" and row["payload"]["name"] == "u1"


def test_render_media_lines() -> None:
    event = InboundEvent(
        message_id="m",
        chat=ChatKey("p", Scope.PRIVATE, "u"),
        sender_id="u",
        sender_name="u",
        text="[图片]",
        segments=[
            {"type": "image", "data": {"url": "http://x/a.png"}},
            {"type": "record", "data": {"file": "http://x/a.amr"}},
            {"type": "video", "data": {"url": "http://x/a.mp4"}},
            {"type": "file", "data": {"url": "http://x/a.pdf", "name": "a.pdf"}},
        ],
    )
    text = render_batch([event])
    assert "[图片] http://x/a.png" in text
    assert "[语音] http://x/a.amr" in text
    assert "[视频] http://x/a.mp4" in text
    assert "[文件 a.pdf] http://x/a.pdf" in text


async def test_concurrency_gate(store: SqlStickers) -> None:
    await store.set_enabled("c", True)
    fake = SlowFake()
    learner = StickerLearner(store, fake, "猫娘", concurrency=2)
    learner.submit("c", [StickerRef(f"u{i}") for i in range(6)])
    await drain(learner)
    assert fake.peak == 2
    assert len(await store.all("c")) == 6


async def test_per_minute_cap(store: SqlStickers) -> None:
    await store.set_enabled("c", True)
    fake = Fake()
    learner = StickerLearner(store, fake, "猫娘", per_minute=2)
    learner.submit("c", [StickerRef(f"u{i}") for i in range(5)])
    await drain(learner)
    assert len(fake.analyzed) == 2
    assert len(await store.all("c")) == 2
    hits = learner._budget._hits[""]
    hits[0] -= 61
    hits[1] -= 61
    learner.submit("c", [StickerRef("u9")])
    await drain(learner)
    assert len(await store.all("c")) == 3


async def test_multimodal_cap_skips(store: SqlStickers) -> None:
    await store.set_enabled("c", True)
    fake, costs = Fake(), Costs(over=True)
    learner = StickerLearner(store, fake, "猫娘", cost=costs, cap=1)
    learner.submit("c", [StickerRef("u1")])
    await drain(learner)
    assert fake.analyzed == []
    assert costs.pools == []


async def test_base64_sticker_uses_vision(store: SqlStickers) -> None:
    from dxkuma_agent.memory.media import sticker_refs

    segments = [{"type": "mface", "data": {"base64": "AAAA", "mime_type": "image/gif"}}]
    refs = sticker_refs(segments)
    assert len(refs) == 1 and refs[0].data_base64 == "AAAA"
    assert refs[0].mime_type == "image/gif" and refs[0].key.startswith("b64:")
    await store.set_enabled("c", True)
    fake = Fake()
    learner = StickerLearner(store, fake, "猫娘")
    learner.submit("c", refs)
    await drain(learner)
    assert fake.images == ["AAAA"]
    assert await store.known("c", refs[0].key) is True


async def test_url_sticker_uses_vision_and_cost(store: SqlStickers) -> None:
    fake, costs = Fake(), Costs()
    learner = StickerLearner(store, fake, "猫娘", cost=costs)
    await store.set_enabled("c", True)
    learner.submit("c", [StickerRef("https://x/s.png", url="https://x/s.png")])
    await drain(learner)
    assert fake.images == ["https://x/s.png"]
    assert costs.pools == ["multimodal"]
    assert await store.known("c", "https://x/s.png") is True


def test_route_media() -> None:
    from dxkuma_agent.domain import MediaRef
    from dxkuma_agent.memory.media import route

    img = MediaRef("image", "image/png", url="http://x")
    vid = MediaRef("video", "video/mp4", url="http://y")
    assert route([img], {"image"}, []) == ([img], [], [])
    assert route([img], set(), [("vm", {"image"})]) == ([], [(img, "vm")], [])
    assert route([img, vid], {"image"}, [("vm", {"image"})]) == (
        [img],
        [],
        [vid],
    )
    # 按声明顺序取第一个支持者
    chain = [("a", {"audio"}), ("b", {"image"}), ("c", {"image"})]
    assert route([img], set(), chain) == ([], [(img, "b")], [])
    assert route([vid], set(), chain) == ([], [], [vid])
    # 底物只支持文本与图像：语音/视频声明了原生也只降级
    vid2 = MediaRef("video", "video/mp4", url="http://z")
    assert route([vid2], {"video"}, [("vm", {"video"})]) == ([], [], [vid2])
    # file 即使在主模型声明也走占位，名称随 ref 保留
    doc = MediaRef("file", "application/pdf", url="http://d", name="a.pdf")
    assert route([doc], {"file"}, [("vm", {"file"})]) == ([], [], [doc])
