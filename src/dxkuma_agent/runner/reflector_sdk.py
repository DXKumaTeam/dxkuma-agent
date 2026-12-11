"""离线反思与漂移判断的 SDK 调用（无工具、独立调用）。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any, cast

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient, SandboxSettings

from dxkuma_agent.runner.sdk_opts import BASE_EXTRA_ARGS
from dxkuma_agent.runner.sdk_text import collect_text


class SdkReflector:
    def __init__(
        self,
        *,
        cc_bin: str,
        model: str | None,
        sandbox: dict[str, Any] | None = None,
        timeout: float = 90.0,
    ) -> None:
        self._cc_bin = cc_bin
        self._model = model
        self._sandbox: SandboxSettings | None = cast("SandboxSettings | None", sandbox)
        self._timeout = timeout

    async def _ask(self, prompt: str, blocks: list[dict] | None = None) -> str:
        options = ClaudeAgentOptions(
            cli_path=self._cc_bin,
            setting_sources=[],
            system_prompt="你是离线批处理器，只按用户要求输出 JSON。",
            tools=[],
            permission_mode="auto",
            model=self._model,
            max_turns=1,
            extra_args=BASE_EXTRA_ARGS,
            sandbox=self._sandbox,
        )
        async with ClaudeSDKClient(options=options) as client:
            if blocks:
                content = [{"type": "text", "text": prompt}, *blocks]

                async def stream_input() -> AsyncIterator[dict[str, Any]]:
                    yield {
                        "type": "user",
                        "message": {"role": "user", "content": content},
                    }

                await client.query(stream_input())
            else:
                await client.query(prompt)
            return await collect_text(client.receive_response())
        raise AssertionError("unreachable")

    async def analyze(self, prompt: str) -> str:
        return await self._ask(prompt)

    async def analyze_image(
        self,
        prompt: str,
        url: str | None = None,
        *,
        data_base64: str | None = None,
        mime_type: str | None = None,
    ) -> str:
        if data_base64:
            source = {
                "type": "base64",
                "media_type": mime_type or "image/png",
                "data": data_base64,
            }
        elif url:
            source = {"type": "url", "url": url}
        else:
            raise ValueError("图片需要 url 或 data_base64")
        return await self._ask(prompt, [{"type": "image", "source": source}])

    async def judge(self, prompt: str) -> str:
        return await self._ask(prompt)
