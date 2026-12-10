"""漂移守护：整批独立判断 + 否决留痕（ADR-0021/0022）。

judge 是独立一次调用（不承接候选产出那条推理链），候选整批互相可见；
非 pass 结局写 `drift_veto` 决策快照与审计，供 `/why` 排查。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Protocol

from dxkuma_agent.ops.audit import AuditSink
from dxkuma_agent.reflection.parse import strip_fence
from dxkuma_agent.reflection.prompt import judge_prompt
from dxkuma_agent.storage.decision import SqlDecisions


class JudgeReflector(Protocol):
    async def judge(self, prompt: str) -> str: ...


@dataclass(frozen=True, slots=True)
class DriftCandidate:
    kind: str
    name: str
    value: str


@dataclass(frozen=True, slots=True)
class _Verdict:
    deny: bool
    reason: str


@dataclass(frozen=True, slots=True)
class _Result:
    verdicts: list[_Verdict]
    failed: bool = False
    tokens: int = 0


def _as_flag(value: object) -> bool:
    """容忍模型把布尔写成字符串（"false" 不能被 bool() 当成真）。"""
    if isinstance(value, str):
        return value.strip().lower() not in {"", "false", "0", "no", "null"}
    return bool(value)


class DriftGuard:
    def __init__(
        self,
        reflector: JudgeReflector | None,
        persona: str,
        *,
        decisions: SqlDecisions | None = None,
        audit: AuditSink | None = None,
        cost=None,
    ) -> None:
        self._reflector = reflector
        self._persona = persona
        self._decisions = decisions
        self._audit = audit
        self._cost = cost

    async def screen(
        self,
        chat_id: str,
        candidates: list[DriftCandidate],
        *,
        known: list[str] | None = None,
        provenance: str = "",
    ) -> list[bool]:
        """返回逐条放行标记；判断失败时全部否决（fail-closed）并留痕。"""
        if not candidates:
            return []
        result = await self._judge(
            chat_id, candidates, known=known, provenance=provenance
        )
        allowed = []
        for candidate, verdict in zip(candidates, result.verdicts, strict=True):
            allowed.append(not verdict.deny)
            if verdict.deny:
                await self._record(chat_id, candidate, verdict.reason, result.failed)
        return allowed

    async def _judge(
        self,
        chat_id: str,
        candidates: list[DriftCandidate],
        *,
        known: list[str] | None,
        provenance: str,
    ) -> _Result:
        if self._reflector is None:
            return self._failed(len(candidates), "未配置判断模型")
        prompt = judge_prompt(
            self._persona,
            [(c.kind, c.name, c.value) for c in candidates],
            known=known,
            provenance=provenance,
        )
        try:
            raw = await self._reflector.judge(prompt)
            tokens = getattr(raw, "tokens", 0)
            await self._charge(tokens, chat_id=chat_id)
            data = json.loads(strip_fence(raw))
            rows = data.get("verdicts")
            if not isinstance(rows, list):
                return self._failed(len(candidates), "判断结果缺 verdicts", tokens)
        except Exception:
            return self._failed(len(candidates), "判断失败")
        by_index: dict[int, _Verdict] = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            try:
                index = int(row.get("index"))
            except TypeError, ValueError:
                continue
            if not 0 <= index < len(candidates):
                continue
            by_index[index] = _Verdict(
                _as_flag(row.get("conflict")) or _as_flag(row.get("fabricated")),
                str(row.get("reason", "")).strip() or "无理由",
            )
        missing = any(i not in by_index for i in range(len(candidates)))
        verdicts = [
            by_index.get(i) or _Verdict(True, "判断结果缺项")
            for i in range(len(candidates))
        ]
        return _Result(verdicts, missing, tokens)

    @staticmethod
    def _failed(count: int, reason: str, tokens: int = 0) -> _Result:
        return _Result([_Verdict(True, reason) for _ in range(count)], True, tokens)

    async def _charge(self, tokens: int, *, chat_id: str | None) -> None:
        if tokens and self._cost is not None:
            await self._cost.add(
                "reflection", amount=0.0, tokens=tokens, chat_id=chat_id
            )

    async def _record(
        self, chat_id: str, candidate: DriftCandidate, reason: str, failed: bool
    ) -> None:
        if self._decisions is not None:
            await self._decisions.write(
                chat_id,
                kind="drift_veto",
                payload={
                    "lesson": candidate.kind,
                    "name": candidate.name,
                    "value": candidate.value,
                    "reason": reason,
                    "judge_failed": failed,
                },
            )
        if self._audit is not None:
            await self._audit.write(
                "drift_veto",
                chat_id=chat_id,
                lesson=candidate.kind,
                name=candidate.name,
                reason=reason,
                judge_failed=failed,
            )
