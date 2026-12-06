"""审计：结构化事件，30 天保留，不进上下文。"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Protocol


class AuditSink(Protocol):
    async def write(self, kind: str, **fields: Any) -> None: ...


@dataclass(slots=True)
class MemoryAudit:
    rows: list[dict[str, Any]] = field(default_factory=list)

    async def write(self, kind: str, **fields: Any) -> None:
        self.rows.append({"kind": kind, "ts": time.time(), **fields})
