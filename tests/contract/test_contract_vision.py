"""真实视觉契约：兜底描述模型能看 URL 图并产出文本（-m contract）。"""

from __future__ import annotations

import os
import shutil

import pytest

from dxkuma_agent.runner.reflector_sdk import SdkReflector

BIN = os.environ.get("DXKUMA_CC_BIN") or shutil.which("claude")
AUTH = os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")
MODEL = os.environ.get("DXKUMA_VISION_MODEL") or os.environ.get(
    "DXKUMA_MULTIMODAL_MODEL"
)
IMAGE = "https://www.google.com/images/branding/googlelogo/2x/googlelogo_color_272x92dp.png"

pytestmark = [
    pytest.mark.contract,
    pytest.mark.skipif(not BIN, reason="无可执行文件"),
    pytest.mark.skipif(not AUTH, reason="无鉴权"),
    pytest.mark.skipif(not MODEL, reason="未声明视觉模型"),
]


async def test_vision_describe() -> None:
    reflector = SdkReflector(cc_bin=BIN, model=MODEL, timeout=60)
    raw = await reflector.analyze_image("用一句中文说这是什么图。", IMAGE)
    if raw.startswith("API Error"):
        pytest.xfail(f"网关未支持视觉：{raw[:80]}")
    assert raw.strip()
    assert getattr(raw, "tokens", 0) > 0
