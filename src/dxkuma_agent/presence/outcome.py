"""共享结局分类（快层的 g 项）。"""

from __future__ import annotations


def classify(*, replied: bool, valence_delta: float) -> str | None:
    if replied:
        return "landed"
    if valence_delta <= -0.15:
        return "annoyed"
    return "fell-flat"
