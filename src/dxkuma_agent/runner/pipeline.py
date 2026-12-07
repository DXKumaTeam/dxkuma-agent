"""固定阶段顺序。"""

from __future__ import annotations

from enum import StrEnum


class Phase(StrEnum):
    GATE = "gate"
    DELAY = "delay"
    ASSEMBLE = "assemble"
    SDK = "sdk"
    TOOLS = "tools"
    SENDS = "sends"
    COMMIT = "commit"
    EMBED = "embed"
    ARCHIVE = "archive"


ORDER = list(Phase)


class Pipeline:
    def __init__(self) -> None:
        self._pos = 0

    @property
    def phase(self) -> Phase:
        return ORDER[self._pos]

    def enter(self, phase: Phase) -> Phase:
        want = ORDER.index(phase)
        if want < self._pos:
            raise ValueError(f"阶段回退：{phase}")
        self._pos = want
        return phase

    def done(self) -> bool:
        return self._pos == len(ORDER) - 1
