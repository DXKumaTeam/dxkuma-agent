"""旁路 any-llm 真实契约：文本分析/判断与可选 embedding（-m contract）。"""

from __future__ import annotations

import json
import os
from typing import cast

import pytest

from dxkuma_agent.reflection.parse import strip_fence
from dxkuma_agent.runner.side_llm import AnyLlmEmbedder, AnyLlmSide

MODEL = os.environ.get("DXKUMA_SIDE_MODEL")
API_KEY = os.environ.get("DXKUMA_SIDE_API_KEY") or os.environ.get(
    "ANTHROPIC_AUTH_TOKEN"
)
API_BASE = os.environ.get("DXKUMA_SIDE_API_BASE") or os.environ.get(
    "ANTHROPIC_BASE_URL"
)
EMBED_URL = os.environ.get("DXKUMA_EMBEDDING_URL")
EMBED_KEY = os.environ.get("DXKUMA_EMBEDDING_API_KEY")

pytestmark = [
    pytest.mark.contract,
    pytest.mark.skipif(not MODEL, reason="未声明旁路模型"),
    pytest.mark.skipif(not API_KEY, reason="无鉴权"),
]


def side(timeout: float = 60) -> AnyLlmSide:
    return AnyLlmSide(
        provider=os.environ.get("DXKUMA_SIDE_PROVIDER", "anthropic"),
        model=cast(str, MODEL),
        api_base=API_BASE,
        api_key=API_KEY,
        timeout=timeout,
    )


async def test_analyze_text() -> None:
    raw = await side().analyze("只输出 OK 两个大写字母，不要别的。")
    assert "OK" in raw and raw.tokens > 0


async def test_judge_json() -> None:
    raw = await side().judge('只输出 JSON：{"conflict": false, "reason": "ok"}')
    data = json.loads(strip_fence(raw))
    assert data["conflict"] is False


@pytest.mark.skipif(not EMBED_URL or not EMBED_KEY, reason="未配置 embedding")
async def test_embedding_shape() -> None:
    emb = AnyLlmEmbedder(
        provider=os.environ.get("DXKUMA_EMBEDDING_PROVIDER", "openai"),
        model=os.environ.get("DXKUMA_EMBEDDING_MODEL", "text-embedding-3-small"),
        api_base=EMBED_URL,
        api_key=EMBED_KEY,
    )
    vectors = await emb.embed(["甲", "乙"])
    assert len(vectors) == 2 and len(vectors[0]) == len(vectors[1]) > 0
