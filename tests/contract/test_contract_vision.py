"""真实视觉契约：旁路 any-llm 能看 URL 图并产出文本（-m contract）。"""

from __future__ import annotations

import os
from typing import cast

import pytest

from dxkuma_agent.runner.side_llm import AnyLlmSide

MODEL = os.environ.get("DXKUMA_SIDE_MODEL") or os.environ.get("DXKUMA_VISION_MODEL")
API_KEY = os.environ.get("DXKUMA_SIDE_API_KEY") or os.environ.get(
    "ANTHROPIC_AUTH_TOKEN"
)
API_BASE = os.environ.get("DXKUMA_SIDE_API_BASE") or os.environ.get(
    "ANTHROPIC_BASE_URL"
)
IMAGE = (
    "https://www.google.com/images/branding/googlelogo/2x/googlelogo_color_272x92dp.png"
)

pytestmark = [
    pytest.mark.contract,
    pytest.mark.skipif(not MODEL, reason="未声明视觉模型"),
    pytest.mark.skipif(not API_KEY, reason="无鉴权"),
]


async def test_vision_describe() -> None:
    side = AnyLlmSide(
        provider=os.environ.get("DXKUMA_SIDE_PROVIDER", "anthropic"),
        model=cast(str, MODEL),
        api_base=API_BASE,
        api_key=API_KEY,
        timeout=60,
    )
    raw = await capture_xfail(side.analyze_image("用一句中文说这是什么图。", IMAGE))
    assert raw.strip()
    assert raw.tokens > 0


async def capture_xfail(coro):
    try:
        raw = await coro
    except Exception as exc:
        pytest.xfail(f"网关视觉不可用：{type(exc).__name__}")
    if str(raw).startswith("API Error"):
        pytest.xfail(f"网关未支持视觉：{str(raw)[:80]}")
    return raw
