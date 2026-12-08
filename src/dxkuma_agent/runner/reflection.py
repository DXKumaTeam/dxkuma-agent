"""离线反思闭环：弱反馈批处理 → 漂移判断 → 有界写入。"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Protocol

from dxkuma_agent.memory.write import write_chat_profile
from dxkuma_agent.ops.audit import AuditSink
from dxkuma_agent.reflection.offset import hit_rate
from dxkuma_agent.reflection.parse import (
    Lesson,
    LessonError,
    parse_lessons,
    strip_fence,
)
from dxkuma_agent.reflection.prompt import batch_prompt, judge_prompt
from dxkuma_agent.storage.decision import SqlDecisions
from dxkuma_agent.storage.drive import SqlDrive
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.memory_read import SqlMemory
from dxkuma_agent.storage.offset import SqlOffset
from dxkuma_agent.storage.skills import SqlSkills


class Reflector(Protocol):
    async def analyze(self, prompt: str) -> str: ...

    async def judge(self, prompt: str) -> str: ...


class ReflectionLoop:
    def __init__(
        self,
        db: Database,
        drive: SqlDrive,
        memory: SqlMemory,
        offsets: SqlOffset,
        skills: SqlSkills,
        decisions: SqlDecisions,
        *,
        reflector: Reflector | None,
        persona: str,
        window_seconds: float = 86400.0,
        batch_limit: int = 200,
        offset_floor: float = -0.2,
        offset_ceiling: float = 0.3,
        cost=None,
        audit: AuditSink | None = None,
    ) -> None:
        self._db = db
        self._drive = drive
        self._memory = memory
        self._offsets = offsets
        self._skills = skills
        self._decisions = decisions
        self._reflector = reflector
        self._persona = persona
        self._window = window_seconds
        self._limit = batch_limit
        self._floor = offset_floor
        self._ceiling = offset_ceiling
        self._cost = cost
        self._audit = audit

    async def _audit_write(self, kind: str, **fields) -> None:
        if self._audit is not None:
            await self._audit.write(kind, **fields)

    async def _judge(self, lesson: Lesson) -> tuple[bool, str, bool]:
        """返回 (放行, 理由, 判断调用是否失败)。"""
        if self._reflector is None:
            return False, "未配置反思模型", True
        try:
            raw = await self._reflector.judge(
                judge_prompt(self._persona, lesson.kind, lesson.name, lesson.value)
            )
            data = json.loads(strip_fence(raw))
            return not bool(data.get("conflict")), str(data.get("reason", "")), False
        except Exception:
            return False, "判断失败", True

    async def _commit(self, chat_id: str, lesson: Lesson, round_id: str) -> None:
        if lesson.kind == "profile":
            await write_chat_profile(
                self._db,
                chat_id=chat_id,
                key=lesson.name,
                value=lesson.value,
                round_id=round_id,
            )
        elif lesson.kind == "skill":
            await self._skills.upsert(lesson.name, lesson.value)
        elif lesson.kind == "offset":
            current = await self._offsets.get(chat_id)
            value = max(self._floor, min(self._ceiling, current + lesson.delta))
            await self._offsets.set(chat_id, value)

    async def run_once(self, now: datetime | None = None) -> int:
        now = now or datetime.now(UTC)
        if self._reflector is None:
            return 0
        cutoff = now - timedelta(seconds=self._window)
        await self._drive.prune_attempts(cutoff)
        attempts = await self._drive.unreflected(self._limit)
        if not attempts:
            await self._drive.set_last_run(now)
            return 0
        grouped: dict[str, list] = {}
        for row in attempts:
            grouped.setdefault(row["chat_id"], []).append(row)
        written = 0
        for chat_id, rows in grouped.items():
            evidence = [
                f"{r['outcome']} @ {r['sent_at'].isoformat(timespec='minutes')}"
                for r in rows[-50:]
            ]
            profiles = [
                f"{p.key}: {p.value}"
                for p in (await self._memory.profiles_for_chat(chat_id))[:20]
            ]
            if self._cost is not None:
                await self._cost.add("reflection", chat_id=chat_id)
            try:
                prompt = batch_prompt(
                    self._persona,
                    chat_id,
                    evidence,
                    profiles,
                    hit_rate([str(r["outcome"]) for r in rows]),
                )
                lessons = parse_lessons(await self._reflector.analyze(prompt))
            except LessonError as exc:
                await self._decisions.write(
                    chat_id,
                    kind="reflection_error",
                    payload={"error": str(exc)},
                )
                await self._audit_write(
                    "reflection_error", chat_id=chat_id, error=str(exc)
                )
                continue
            except Exception as exc:
                await self._decisions.write(
                    chat_id,
                    kind="reflection_error",
                    payload={"error": type(exc).__name__},
                )
                await self._audit_write(
                    "reflection_error", chat_id=chat_id, error=type(exc).__name__
                )
                continue
            for lesson in lessons:
                ok, reason, failed = await self._judge(lesson)
                if not ok:
                    await self._decisions.write(
                        chat_id,
                        kind="drift_veto",
                        payload={
                            "lesson": lesson.kind,
                            "name": lesson.name,
                            "value": lesson.value,
                            "reason": reason,
                            "judge_failed": failed,
                        },
                    )
                    await self._audit_write(
                        "drift_veto",
                        chat_id=chat_id,
                        lesson=lesson.kind,
                        name=lesson.name,
                        reason=reason,
                        judge_failed=failed,
                    )
                    continue
                await self._commit(chat_id, lesson, rows[-1]["round_id"])
                written += 1
            await self._drive.mark_reflected([r["id"] for r in rows])
        await self._drive.set_last_run(now)
        return written
