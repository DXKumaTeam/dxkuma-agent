"""reef 可执行契约冒烟（-m contract；需真实 claude/reef 与鉴权）。

契约条款见 docs/contract-cli.md。门 0 只立最小骨架，后续门补齐中断/钩子/镜像。
"""

from __future__ import annotations

import asyncio
import os
import shutil

import pytest
from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    PermissionResultAllow,
    ResultMessage,
    SystemMessage,
    query,
)

BIN = os.environ.get("DXKUMA_CC_BIN") or shutil.which("claude")

AUTH = os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")

pytestmark = [
    pytest.mark.contract,
    pytest.mark.skipif(not BIN, reason="无可执行文件"),
    pytest.mark.skipif(not AUTH, reason="无鉴权"),
]


def options(**kwargs) -> ClaudeAgentOptions:
    base = dict(
        cli_path=BIN,
        setting_sources=[],
        system_prompt="你是契约测试对象，只回一个字。",
        tools=[],
        max_turns=1,
        permission_mode="auto",
        model=os.environ.get("DXKUMA_MODEL") or None,
    )
    base.update(kwargs)
    return ClaudeAgentOptions(**base)


async def collect(prompt: str, opts: ClaudeAgentOptions):
    async with asyncio.timeout(90):
        return [m async for m in query(prompt=prompt, options=opts)]


async def test_initialize_frame() -> None:
    msgs = await collect("回一个字", options())
    init = next(m for m in msgs if isinstance(m, SystemMessage) and m.subtype == "init")
    assert init.data["session_id"]
    assert "model" in init.data


async def test_text_result() -> None:
    msgs = await collect("回一个字", options())
    assert any(isinstance(m, AssistantMessage) for m in msgs)
    result = next(m for m in msgs if isinstance(m, ResultMessage))
    assert not result.is_error


async def test_can_use_tool_callback(tmp_path) -> None:
    seen: list[str] = []

    async def allow(tool_name, data, ctx):
        seen.append(tool_name)
        return PermissionResultAllow()

    opts = options(
        tools=["Bash"],
        max_turns=3,
        can_use_tool=allow,
        permission_mode="default",
        cwd=tmp_path,
        system_prompt="先调用 Bash 执行 mkdir -p .probe，再回一个字。",
    )
    msgs = await collect("执行", opts)
    assert "Bash" in seen
    assert not next(m for m in msgs if isinstance(m, ResultMessage)).is_error
