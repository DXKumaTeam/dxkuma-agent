"""检索回归样例：确定性打分输入，衡量排序与可见性而非 embedding 质量。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from dxkuma_agent.memory.recall import RecallWeights, score, visible


@dataclass(frozen=True, slots=True)
class Candidate:
    id: str
    age_seconds: float
    importance: int
    relevance: float
    mood: tuple[float, float] | None = None
    sensitivity: str = "normal"
    source_chat_id: str = "g:1"
    participants: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Case:
    name: str
    now: datetime
    current_chat: str
    current_scope: str
    actor: str
    current_mood: tuple[float, float] | None
    candidates: tuple[Candidate, ...]
    expected: tuple[str, ...]
    top_k: int = 3


def _mood(value: Any) -> tuple[float, float] | None:
    return (float(value[0]), float(value[1])) if value else None


def load_cases(path: str | Path) -> list[Case]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return [
        Case(
            name=str(c["name"]),
            now=datetime.fromisoformat(c["now"]),
            current_chat=str(c["current_chat"]),
            current_scope=str(c["current_scope"]),
            actor=str(c["actor"]),
            current_mood=_mood(c.get("current_mood")),
            candidates=tuple(
                Candidate(
                    id=str(x["id"]),
                    age_seconds=float(x["age_seconds"]),
                    importance=int(x["importance"]),
                    relevance=float(x["relevance"]),
                    mood=_mood(x.get("mood")),
                    sensitivity=str(x.get("sensitivity", "normal")),
                    source_chat_id=str(x.get("source_chat_id", c["current_chat"])),
                    participants=tuple(str(p) for p in x.get("participants", [])),
                )
                for x in c["candidates"]
            ),
            expected=tuple(str(x) for x in c["expected"]),
            top_k=int(c.get("top_k", 3)),
        )
        for c in raw
    ]


def rank(case: Case, weights: RecallWeights) -> list[str]:
    seen = [
        c
        for c in case.candidates
        if visible(
            sensitivity=c.sensitivity,
            source_chat_id=c.source_chat_id,
            participants=list(c.participants),
            current_chat_id=case.current_chat,
            current_scope=case.current_scope,
            actor_id=case.actor,
        )
    ]
    seen.sort(
        key=lambda c: (
            -score(
                age_seconds=c.age_seconds,
                importance=c.importance,
                relevance=c.relevance,
                current_mood=case.current_mood,
                tagged_mood=c.mood,
                weights=weights,
            )
        )
    )
    return [c.id for c in seen]


def recall_at(ranked: list[str], expected: tuple[str, ...], k: int) -> float:
    if not expected:
        return 1.0
    return len(set(ranked[:k]) & set(expected)) / len(expected)


def reciprocal_rank(ranked: list[str], expected: tuple[str, ...]) -> float:
    for i, id_ in enumerate(ranked, start=1):
        if id_ in expected:
            return 1.0 / i
    return 0.0
