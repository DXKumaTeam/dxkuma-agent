"""运维自检探针：只产出信号，不修复；供 /diagnose 与审计。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import and_, func, select

from dxkuma_agent.memory.vectors import VectorStore
from dxkuma_agent.reflection.skills import audit_index
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.skills import SqlSkills
from dxkuma_agent.storage.tables import archive as archive_t
from dxkuma_agent.storage.tables import event as event_t
from dxkuma_agent.storage.tables import fact as fact_t
from dxkuma_agent.storage.tables import relationship_axes as axes_t


@dataclass(frozen=True, slots=True)
class Signal:
    name: str
    value: float
    threshold: float
    triggered: bool
    detail: str


def _int(cfg: dict[str, Any], key: str, default: int) -> int:
    try:
        return int(cfg.get(key, default))
    except TypeError, ValueError:
        return default


def _float(cfg: dict[str, Any], key: str, default: float) -> float:
    try:
        return float(cfg.get(key, default))
    except TypeError, ValueError:
        return default


async def collect(
    db: Database,
    cfg: dict[str, Any],
    *,
    now: datetime | None = None,
    skills: SqlSkills | None = None,
    vectors: VectorStore | None = None,
    skill_collection: str = "skill",
    embedding_model: str = "",
) -> list[Signal]:
    now = now or datetime.now(UTC)
    out: list[Signal] = []
    days = _int(cfg, "high_importance_days", 7)
    threshold = _int(cfg, "high_importance_threshold", 50)
    async with db.session() as s:
        value = (
            await s.execute(
                select(func.count())
                .select_from(event_t)
                .where(event_t.c.archived.is_(False))
                .where(event_t.c.importance >= 8)
                .where(event_t.c.occurred_at < now - timedelta(days=days))
            )
        ).scalar_one()
    out.append(
        Signal(
            "high_importance_backlog",
            value,
            threshold,
            value >= threshold,
            f"importance>=8 且 {days} 天未归档的事件",
        )
    )

    ratio_threshold = _float(cfg, "tentative_ratio", 0.7)
    min_samples = _int(cfg, "tentative_min", 5)
    async with db.session() as s:
        total = (
            await s.execute(
                select(func.count())
                .select_from(fact_t)
                .where(fact_t.c.status == "tentative")
            )
        ).scalar_one()
        stale = (
            await s.execute(
                select(func.count())
                .select_from(fact_t)
                .where(fact_t.c.status == "tentative")
                .where(fact_t.c.promotion_count == 0)
            )
        ).scalar_one()
    ratio = stale / total if total else 0.0
    out.append(
        Signal(
            "tentative_unpromoted",
            ratio,
            ratio_threshold,
            total >= min_samples and ratio >= ratio_threshold,
            f"{stale}/{total} 条 tentative 从未获得独立日期佐证",
        )
    )

    stale_days = _int(cfg, "axes_stale_days", 14)
    axes_threshold = _int(cfg, "axes_threshold", 10)
    async with db.session() as s:
        value = (
            await s.execute(
                select(func.count())
                .select_from(axes_t)
                .where(
                    and_(
                        axes_t.c.familiarity == 0,
                        axes_t.c.trust == 0,
                        axes_t.c.affinity == 0,
                        axes_t.c.tension == 0,
                    )
                )
                .where(axes_t.c.updated_at < now - timedelta(days=stale_days))
            )
        ).scalar_one()
    out.append(
        Signal(
            "axes_unbacked",
            value,
            axes_threshold,
            value >= axes_threshold,
            f"四轴全零且 {stale_days} 天未更新的关系行",
        )
    )

    hours = _int(cfg, "embedding_backlog_hours", 24)
    embed_threshold = _int(cfg, "embedding_backlog_threshold", 100)
    cutoff = now - timedelta(hours=hours)
    async with db.session() as s:
        events = (
            await s.execute(
                select(func.count())
                .select_from(event_t)
                .where(event_t.c.embedded.is_(False))
                .where(event_t.c.created_at < cutoff)
            )
        ).scalar_one()
        archives = (
            await s.execute(
                select(func.count())
                .select_from(archive_t)
                .where(archive_t.c.embedded.is_(False))
                .where(archive_t.c.created_at < cutoff)
            )
        ).scalar_one()
    value = events + archives
    out.append(
        Signal(
            "embedding_backlog",
            value,
            embed_threshold,
            value >= embed_threshold,
            f"{hours} 小时仍未补 embedding 的 event+archive",
        )
    )
    if embedding_model:
        stale_threshold = _int(cfg, "embedding_model_stale_threshold", 100)
        async with db.session() as s:
            stale = (
                await s.execute(
                    select(func.count())
                    .select_from(event_t)
                    .where(event_t.c.embedded.is_(True))
                    .where(event_t.c.embed_model != embedding_model)
                )
            ).scalar_one() + (
                await s.execute(
                    select(func.count())
                    .select_from(archive_t)
                    .where(archive_t.c.embedded.is_(True))
                    .where(archive_t.c.embed_model != embedding_model)
                )
            ).scalar_one()
        out.append(
            Signal(
                "embedding_model_stale",
                stale,
                stale_threshold,
                stale >= stale_threshold,
                "仍是旧/未知 embedding 模型、等待滚动重嵌的行",
            )
        )
    if skills is not None and vectors is not None:
        missing_threshold = _int(cfg, "skill_index_missing_threshold", 5)
        stale_threshold = _int(cfg, "skill_index_stale_threshold", 5)
        try:
            missing, stale = await audit_index(skills, vectors, skill_collection)
        except Exception:
            missing, stale = set(), set()
        out.append(
            Signal(
                "skill_index_missing",
                len(missing),
                missing_threshold,
                len(missing) >= missing_threshold,
                "PG 有技能行但向量索引缺失",
            )
        )
        out.append(
            Signal(
                "skill_index_stale",
                len(stale),
                stale_threshold,
                len(stale) >= stale_threshold,
                "向量索引残留已不存在的技能",
            )
        )
    return out


def render(signals: list[Signal]) -> str:
    lines = ["健康检查（只报警，不修复）："]
    for sig in signals:
        mark = "触发" if sig.triggered else "ok"
        if sig.name == "tentative_unpromoted":
            shown = f"{sig.value:.0%}"
            limit = f"阈值 {sig.threshold:.0%}"
        else:
            shown = f"{sig.value:g}"
            limit = f"阈值 {sig.threshold:g}"
        lines.append(f"- {sig.name}：{shown}（{limit}，{mark}）{sig.detail}")
    if not any(s.triggered for s in signals):
        lines.append("全部在阈值内。")
    return "\n".join(lines)
