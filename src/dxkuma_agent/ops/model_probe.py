"""主模型三态探针：up / down / skipped（只探可用性，不进上下文）。"""

from __future__ import annotations

import asyncio
import time
from typing import Any, cast

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient, SandboxSettings

from dxkuma_agent.runner.sdk_opts import BASE_EXTRA_ARGS


async def probe(
    *,
    cc_bin: str,
    model: str | None,
    sandbox: dict[str, Any] | None = None,
    timeout_seconds: float = 15.0,
) -> tuple[str, int]:
    """返回 (状态, 毫秒)。未配置模型直接 skipped。"""
    if not model:
        return "skipped", 0
    options = ClaudeAgentOptions(
        cli_path=cc_bin,
        setting_sources=[],
        tools=[],
        permission_mode="auto",
        model=model,
        max_turns=1,
        extra_args=BASE_EXTRA_ARGS,
        sandbox=cast("SandboxSettings | None", sandbox),
    )
    started = time.monotonic()
    try:
        async with asyncio.timeout(timeout_seconds):
            async with ClaudeSDKClient(options=options) as client:
                await client.query("只回 ok")
                async for _ in client.receive_response():
                    pass
    except Exception:
        return "down", int((time.monotonic() - started) * 1000)
    return "up", int((time.monotonic() - started) * 1000)
