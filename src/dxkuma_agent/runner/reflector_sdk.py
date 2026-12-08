"""离线反思与漂移判断的 SDK 调用（无工具、独立调用）。"""

from __future__ import annotations

from typing import Any

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient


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
        self._sandbox = sandbox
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
            extra_args={"permission-prompts": "none"},
            sandbox=self._sandbox,
        )
        async with ClaudeSDKClient(options=options) as client:
            if blocks:
                content = [{"type": "text", "text": prompt}, *blocks]

                async def stream():
                    yield {
                        "type": "user",
                        "message": {"role": "user", "content": content},
                    }

                await client.query(stream())
            else:
                await client.query(prompt)
            parts: list[str] = []
            async for message in client.receive_response():
                content = getattr(message, "content", None)
                if content is None:
                    continue
                for block in content:
                    text = getattr(block, "text", None)
                    if text:
                        parts.append(text)
        return "".join(parts)

    async def analyze(self, prompt: str) -> str:
        return await self._ask(prompt)

    async def analyze_image(self, prompt: str, url: str) -> str:
        return await self._ask(
            prompt, [{"type": "image", "source": {"type": "url", "url": url}}]
        )

    async def judge(self, prompt: str) -> str:
        return await self._ask(prompt)
