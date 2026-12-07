"""适配器协议：入站归一化与出站发送。"""

from __future__ import annotations

from typing import Protocol

from dxkuma_agent.adapters.capabilities import CapabilitySet
from dxkuma_agent.domain import ChatKey, InboundEvent, Outbound, Scope

__all__ = [
    "Adapter",
    "CapabilitySet",
    "ChatKey",
    "InboundEvent",
    "Outbound",
    "Scope",
]


class Adapter(Protocol):
    platform: str
    capabilities: CapabilitySet

    def parse(self, raw: object) -> InboundEvent | None: ...

    async def send(self, out: Outbound) -> str: ...
