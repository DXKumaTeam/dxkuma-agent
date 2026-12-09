"""nonebot 入口：门控 → 归一化 → 回合服务。"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import date
from pathlib import Path
from typing import Any

from nonebot import get_driver, on_command, on_message, on_notice
from nonebot.adapters import Event
from nonebot.adapters.onebot.v11 import Bot
from nonebot.internal.matcher import Matcher

from dxkuma_agent.adapters.interactions import REGISTRY as INTERACTIONS
from dxkuma_agent.adapters.interactions import to_interaction
from dxkuma_agent.adapters.onebot11 import CAPABILITIES, TAGS, OneBot11Sender
from dxkuma_agent.adapters.onebot12 import environment_signal, normalize
from dxkuma_agent.config import SETTINGS
from dxkuma_agent.domain import ChatKey, InboundEvent, Scope
from dxkuma_agent.gating.minimal import MinimalGate
from dxkuma_agent.memory.media import sticker_refs
from dxkuma_agent.memory.recall import RecallWeights
from dxkuma_agent.memory.sweep import sweep_embeddings
from dxkuma_agent.memory.vectors import QdrantStore, SqliteVecStore
from dxkuma_agent.ops.audit_view import render as render_audit
from dxkuma_agent.ops.audit_view import render_jsonl
from dxkuma_agent.ops.cost import render as render_cost
from dxkuma_agent.ops.explain import explain
from dxkuma_agent.ops.health import collect as collect_health
from dxkuma_agent.ops.health import render as render_health
from dxkuma_agent.ops.health_digest import digest as build_health_digest
from dxkuma_agent.ops.health_digest import render as render_health_digest
from dxkuma_agent.ops.model_probe import probe as probe_model
from dxkuma_agent.ops.why_query import render as render_why_query
from dxkuma_agent.ops.why_query import render_offline
from dxkuma_agent.presence.unanswered import crossed
from dxkuma_agent.reflection.offset import on_outcome
from dxkuma_agent.runner.callback_scan import scan as scan_callbacks
from dxkuma_agent.runner.context import load_persona
from dxkuma_agent.runner.delegator import Delegator, sdk_runner
from dxkuma_agent.runner.executor_sdk import SdkRoundExecutor
from dxkuma_agent.runner.puller import PULL_PROMPT, Puller
from dxkuma_agent.runner.recovery import recover_delegates, recover_stale
from dxkuma_agent.runner.reflection import ReflectionLoop
from dxkuma_agent.runner.reflector_sdk import SdkReflector
from dxkuma_agent.runner.round_config import RoundConfig
from dxkuma_agent.runner.sandbox import enforce as enforce_sandbox
from dxkuma_agent.runner.service import RoundService
from dxkuma_agent.runner.side_llm import AnyLlmEmbedder, AnyLlmSide
from dxkuma_agent.runner.speech import SpeechFormatter
from dxkuma_agent.runner.sticker_learner import StickerLearner
from dxkuma_agent.runner.tts import AnyLlmTts
from dxkuma_agent.runner.workspace import prune as prune_workspaces
from dxkuma_agent.runner.workspace import remove as remove_workspace
from dxkuma_agent.storage.affect import SqlAffect
from dxkuma_agent.storage.ambient import SqlAmbient
from dxkuma_agent.storage.audit import SqlAudit
from dxkuma_agent.storage.callbacks import SqlCallbacks
from dxkuma_agent.storage.chat_settings import SqlChatSettings
from dxkuma_agent.storage.cleanup import cleanup, forget_chat
from dxkuma_agent.storage.cost import SqlCost
from dxkuma_agent.storage.decision import SqlDecisions
from dxkuma_agent.storage.delegate import SqlDelegate
from dxkuma_agent.storage.drive import SqlDrive
from dxkuma_agent.storage.engine import Database
from dxkuma_agent.storage.guardian import SqlGuardians
from dxkuma_agent.storage.ingest import SqlIngestJobs
from dxkuma_agent.storage.memory_read import SqlMemory
from dxkuma_agent.storage.offset import SqlOffset
from dxkuma_agent.storage.presence import SqlPresence
from dxkuma_agent.storage.pull import SqlPull
from dxkuma_agent.storage.rounds import SqlRoundStore
from dxkuma_agent.storage.schedule import SqlSchedule
from dxkuma_agent.storage.sent_log import SqlSentLog
from dxkuma_agent.storage.skills import SqlSkills
from dxkuma_agent.storage.slow_interrupt import SqlSlowInterrupt
from dxkuma_agent.storage.status import SqlTyping
from dxkuma_agent.storage.stickers import SqlStickers
from dxkuma_agent.storage.trial import SqlTrialWhitelist
from dxkuma_agent.tools.port import ToolRegistry, load_modules

driver = get_driver()
logger = logging.getLogger(__name__)
_service: RoundService | None = None
_db: Database | None = None
_vectors: QdrantStore | SqliteVecStore | None = None
_embedder: AnyLlmEmbedder | None = None
_gate: MinimalGate | None = None
_cleanup_task: asyncio.Task | None = None
_escalation_task: asyncio.Task | None = None
_linger_task: asyncio.Task | None = None
_schedule: SqlSchedule | None = None
_drive_task: asyncio.Task | None = None
_drive: SqlDrive | None = None
_delegator: Delegator | None = None
_slow: SqlSlowInterrupt | None = None
_status: SqlTyping | None = None
_guardians: SqlGuardians | None = None
_trial: SqlTrialWhitelist | None = None
_side: AnyLlmSide | None = None
_offsets: SqlOffset | None = None
_decisions: SqlDecisions | None = None
_skills: SqlSkills | None = None
_reflection_task: asyncio.Task | None = None
_callback_task: asyncio.Task | None = None
_embedding_task: asyncio.Task | None = None
_health_digest_task: asyncio.Task | None = None
_callbacks: SqlCallbacks | None = None
_stickers: SqlStickers | None = None
_learner: StickerLearner | None = None
_puller: Puller | None = None
_cost: SqlCost | None = None
_memory: SqlMemory | None = None
_weights: RecallWeights | None = None
_audit: SqlAudit | None = None
_bot_streak: dict[str, int] = {}
_ambient: SqlAmbient | None = None
_affect: SqlAffect | None = None
_chat_settings: SqlChatSettings | None = None
_tool_registry: ToolRegistry | None = None
_executor: SdkRoundExecutor | None = None


def _lore_date(value: Any) -> date | None:
    if isinstance(value, str):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    return None


@driver.on_startup
async def _start() -> None:
    global _service, _db, _vectors, _embedder, _cleanup_task, _escalation_task
    global _linger_task, _schedule, _drive_task, _drive, _offsets, _decisions
    global _reflection_task, _callback_task, _callbacks, _stickers, _learner
    global _embedding_task, _health_digest_task
    global _skills
    global _guardians, _side
    global _trial
    global _chat_settings, _tool_registry, _executor
    global _puller, _cost, _memory, _weights, _audit, _ambient, _affect
    global _delegator
    global _slow
    global _status
    SETTINGS.validate()
    enforce_sandbox(SETTINGS.sandbox)
    if SETTINGS.pg_dsn.startswith("sqlite"):
        sqlite_path = SETTINGS.pg_dsn.split("///", 1)[-1]
        if sqlite_path and sqlite_path != ":memory:":
            Path(sqlite_path).parent.mkdir(parents=True, exist_ok=True)
    _db = Database(SETTINGS.pg_dsn)
    workspace_root = SETTINGS.workspace_root if SETTINGS.workspace_isolation else None
    if workspace_root:
        await asyncio.to_thread(Path(workspace_root).mkdir, parents=True, exist_ok=True)
    if _db.dialect == "sqlite":
        await _db.create_all()
    if SETTINGS.qdrant_url:
        _vectors = QdrantStore(
            SETTINGS.qdrant_url,
            episodic=SETTINGS.episodic_collection,
            checkpoint=SETTINGS.checkpoint_collection,
            skill=SETTINGS.skill_collection,
            dim=SETTINGS.embedding_dim,
        )
    else:
        _vectors = SqliteVecStore(
            SETTINGS.vec_db_path,
            episodic=SETTINGS.episodic_collection,
            checkpoint=SETTINGS.checkpoint_collection,
            skill=SETTINGS.skill_collection,
            dim=SETTINGS.embedding_dim,
        )
    await _vectors.ensure_collections()
    if SETTINGS.embedding_url:
        _embedder = AnyLlmEmbedder(
            provider=SETTINGS.embedding_provider,
            model=SETTINGS.embedding_model,
            api_base=SETTINGS.embedding_url,
            api_key=SETTINGS.embedding_api_key,
        )
    side_model = SETTINGS.side_model or SETTINGS.model
    if side_model and SETTINGS.side_api_key:
        _side = AnyLlmSide(
            provider=SETTINGS.side_provider,
            model=side_model,
            api_base=SETTINGS.side_api_base,
            api_key=SETTINGS.side_api_key,
            timeout=SETTINGS.side_timeout,
        )
    side_reflector = _side or SdkReflector(cc_bin=SETTINGS.cc_bin, model=SETTINGS.model)
    tts = (
        AnyLlmTts(
            provider=SETTINGS.tts_provider,
            model=SETTINGS.tts_model,
            api_base=SETTINGS.tts_api_base,
            api_key=SETTINGS.tts_api_key,
            voice=SETTINGS.tts_voice,
            audio_format=SETTINGS.tts_format,
            voices=SETTINGS.tts_voices,
            max_chars=SETTINGS.tts_max_chars,
        )
        if SETTINGS.tts_model
        else None
    )
    speech = SpeechFormatter(SETTINGS.speech_fixes)
    audit = SqlAudit(_db)
    _audit = audit
    _ambient = SqlAmbient(_db)
    _affect = SqlAffect(_db)
    _guardians = SqlGuardians(_db)
    await _guardians.seed(SETTINGS.admin_ids.split(","))
    _trial = SqlTrialWhitelist(_db)
    _chat_settings = SqlChatSettings(_db)
    jobs = SqlIngestJobs(_db)
    memory = SqlMemory(
        _db,
        _vectors,
        episodic=SETTINGS.episodic_collection,
        checkpoint=SETTINGS.checkpoint_collection,
    )
    _memory = memory
    weights = RecallWeights(
        recency=SETTINGS.recall_weight_recency,
        importance=SETTINGS.recall_weight_importance,
        relevance=SETTINGS.recall_weight_relevance,
        mood=SETTINGS.recall_weight_mood,
        mood_negative_scale=SETTINGS.recall_mood_negative_scale,
        half_life_seconds=SETTINGS.recall_half_life_seconds,
        profile_threshold=SETTINGS.profile_retention_threshold,
        profile_half_life_seconds=SETTINGS.profile_retention_half_life_seconds,
    )
    _schedule = SqlSchedule(_db)
    _callbacks = SqlCallbacks(_db)
    _cost = SqlCost(_db)
    _stickers = SqlStickers(_db)
    _skills = SqlSkills(_db)
    _slow = SqlSlowInterrupt(_db)
    _status = SqlTyping(_db)
    _drive = SqlDrive(_db)
    _offsets = SqlOffset(_db)
    _decisions = SqlDecisions(
        _db, retain_per_chat=SETTINGS.decision_snapshot_retain_per_chat
    )
    _learner = StickerLearner(
        _stickers,
        side_reflector,
        load_persona(Path(SETTINGS.persona_path) if SETTINGS.persona_path else None),
        cost=_cost,
        concurrency=SETTINGS.sticker_learn_concurrency,
        per_minute=SETTINGS.sticker_learn_per_minute,
        cap=SETTINGS.cost_cap_multimodal,
    )
    _puller = Puller(
        _db,
        SqlPull(_db),
        memory,
        sdk_runner(
            cc_bin=SETTINGS.cc_bin,
            model=SETTINGS.model,
            sandbox=SETTINGS.sandbox,
            system_prompt=PULL_PROMPT,
            tools=["Bash", "Read", "Write", "WebFetch", "Grep", "Glob"],
            workspace_root=workspace_root,
        ),
        side_reflector,
        load_persona(Path(SETTINGS.persona_path) if SETTINGS.persona_path else None),
        interval_seconds=SETTINGS.cross_pull_interval_seconds,
        preemptible=SETTINGS.cross_pull_preemptible,
        cost=_cost,
        cap=SETTINGS.cost_cap_delegate,
        busy=lambda chat_id: (
            _service is not None and _service._dispatcher.busy(chat_id)
        ),
    )
    delegator = (
        Delegator(
            SqlDelegate(_db),
            _callbacks,
            sdk_runner(
                cc_bin=SETTINGS.cc_bin,
                model=SETTINGS.model,
                sandbox=SETTINGS.sandbox,
                max_turns=SETTINGS.delegate_max_rounds,
                workspace_root=workspace_root,
            ),
            concurrency=SETTINGS.delegate_concurrency,
            result_chars=SETTINGS.delegate_result_chars,
            cost=_cost,
            cap=SETTINGS.cost_cap_delegate,
            audit=_audit,
        )
        if SETTINGS.delegate_enabled
        else None
    )
    _delegator = delegator
    _tool_registry = ToolRegistry()
    load_modules(SETTINGS.tool_modules, _tool_registry)
    executor = SdkRoundExecutor(
        lambda bot: OneBot11Sender(bot),
        cc_bin=SETTINGS.cc_bin,
        model=SETTINGS.model,
        wall_seconds=SETTINGS.round_wall_seconds,
        max_turns=SETTINGS.max_turns_safety,
        persona_path=Path(SETTINGS.persona_path) if SETTINGS.persona_path else None,
        sandbox=SETTINGS.sandbox,
        workspace_root=workspace_root,
        tags=TAGS,
        memory=memory,
        embedder=_embedder,
        vectors=_vectors,
        recall_weights=weights,
        search_pool=SETTINGS.search_memory_pool,
        search_chars=SETTINGS.search_memory_chars,
        db=_db,
        chat_settings=_chat_settings,
        recall_unlock_threshold=SETTINGS.recall_unlock_threshold,
        delegator=delegator,
        stickers=_stickers,
        media_kinds={
            k.strip() for k in SETTINGS.model_media_kinds.split(",") if k.strip()
        },
        fallback_chain=[
            (
                str(item.get("model", "")),
                {str(k) for k in item.get("kinds", [])},
            )
            for item in SETTINGS.multimodal_fallbacks
            if item.get("model")
        ],
        side=_side,
        tts=tts,
        speech=speech,
        tts_cap=SETTINGS.cost_cap_tts,
        embedding_cap=SETTINGS.cost_cap_embedding,
        multimodal_cap=SETTINGS.cost_cap_multimodal,
        audit=audit,
        cost=_cost,
        decisions=_decisions,
        recall_window_seconds=SETTINGS.recall_window_seconds,
        self_recall_per_minute=SETTINGS.self_recall_per_minute,
        edit_per_minute=SETTINGS.edit_per_minute,
        edit_max_per_message=SETTINGS.edit_max_per_message,
        skills=_skills,
        callbacks=_callbacks,
        drive=_drive,
        skill_list_limit=SETTINGS.skill_list_limit,
        skill_full_text_max_chars=SETTINGS.skill_full_text_max_chars,
        skill_collection=SETTINGS.skill_collection,
        tool_registry=_tool_registry,
        mcp_servers=SETTINGS.mcp_servers,
        tool_timeout_seconds=SETTINGS.tool_timeout_seconds,
    )
    _weights = weights
    _executor = executor
    _service = RoundService(
        executor,
        SqlSentLog(_db),
        audit,
        max_sends=SETTINGS.max_sends_per_turn,
        wall_seconds=SETTINGS.round_wall_seconds,
        concurrency=SETTINGS.max_concurrency,
        queue_limit=SETTINGS.queue_limit,
        debounce_seconds=SETTINGS.debounce_seconds,
        round_store=SqlRoundStore(_db),
        note_for=jobs.take_note,
        embedder=_embedder,
        vectors=_vectors,
        db=_db,
        presence=SqlPresence(_db),
        affect=SqlAffect(_db),
        memory=memory,
        schedule=_schedule,
        decisions=_decisions,
        drive=_drive,
        offsets=_offsets,
        slow=_slow,
        status=_status,
        config=RoundConfig(
            embedding_collection=SETTINGS.episodic_collection,
            embed_model=SETTINGS.embedding_model,
            embed_batch_limit=SETTINGS.embedding_batch_limit,
            embed_seconds=SETTINGS.embedding_timeout,
            recall_weights=weights,
            recall_top_k=SETTINGS.recall_top_k,
            recall_pool=SETTINGS.recall_candidate_pool,
            snapshot_chars=SETTINGS.snapshot_max_chars,
            knowledge_limit=SETTINGS.knowledge_max_per_turn,
            knowledge_date_window_days=SETTINGS.knowledge_date_window_days,
            recent_event_days=SETTINGS.recent_event_days,
            archive_threshold=SETTINGS.archive_failure_threshold,
            silence_capacity=SETTINGS.silence_budget_capacity,
            silence_refill=SETTINGS.silence_budget_refill,
            unlock_floor_scale=SETTINGS.progressive_unlock_gate_scale_floor,
            read_delay_base=SETTINGS.read_delay_base_seconds,
            read_delay_ceiling_private=SETTINGS.read_delay_private_ceiling,
            read_delay_ceiling_group=SETTINGS.read_delay_group_ceiling,
            read_delay_ceiling_cold=SETTINGS.read_delay_cold_ceiling,
            circadian_start_hour=SETTINGS.circadian_start_hour,
            circadian_end_hour=SETTINGS.circadian_end_hour,
            circadian_amount=SETTINGS.circadian_amount,
            recall_unlock_threshold=SETTINGS.recall_unlock_threshold,
            relations_unlock_threshold=SETTINGS.relations_unlock_threshold,
            linger_base=SETTINGS.linger_base_seconds,
            linger_span=SETTINGS.linger_span_seconds,
            reconnect_base=SETTINGS.drive_reconnect_base_seconds,
            reconnect_partial_ratio=SETTINGS.drive_partial_ratio,
            override_seconds=SETTINGS.drive_override_seconds,
            time_since_min=SETTINGS.drive_time_since_min_seconds,
            offset_floor=SETTINGS.proactivity_offset_floor,
            offset_ceiling=SETTINGS.proactivity_offset_ceiling,
            offset_up=SETTINGS.proactivity_offset_up_step,
            offset_down=SETTINGS.proactivity_offset_down_step,
            slow_peak_boost=SETTINGS.slow_interrupt_peak_boost,
            slow_half_life=SETTINGS.slow_interrupt_half_life_seconds,
            slow_window=SETTINGS.slow_interrupt_window_seconds,
            slow_max_per_window=SETTINGS.slow_interrupt_max_per_window,
            interrupt_budget_capacity=SETTINGS.slow_interrupt_budget_capacity,
            interrupt_budget_refill=SETTINGS.slow_interrupt_budget_refill,
            cap_reply=SETTINGS.cost_cap_reply,
            cap_proactive=SETTINGS.cost_cap_proactive,
            cap_reflection=SETTINGS.cost_cap_reflection,
            cap_multimodal=SETTINGS.cost_cap_multimodal,
            cap_embedding=SETTINGS.cost_cap_embedding,
            cap_delegate=SETTINGS.cost_cap_delegate,
            typing_ttl=SETTINGS.typing_status_ttl_seconds,
            online_ratio=SETTINGS.online_reconnect_ratio,
            lore=[
                (
                    int(item.get("priority", 8)),
                    str(item.get("content", "")),
                    [str(x) for x in item.get("trigger_keywords", [])],
                    _lore_date(item.get("date")),
                )
                for item in SETTINGS.persona_lore
            ],
        ),
    )
    # 启动时本进程尚不持有任何回合，10 分钟内的悬挂回合也要收。
    await recover_stale(_db, audit, minutes=0)
    await recover_delegates(_db, audit)
    _cleanup_task = asyncio.create_task(_cleanup_loop())
    _escalation_task = asyncio.create_task(_escalation_loop())
    _linger_task = asyncio.create_task(_linger_loop())
    _drive_task = asyncio.create_task(_drive_loop())
    _reflection_task = asyncio.create_task(_reflection_loop())
    _callback_task = asyncio.create_task(_callback_loop())
    _embedding_task = asyncio.create_task(_embedding_loop())
    _health_digest_task = asyncio.create_task(_health_digest_loop())


async def _cleanup_loop() -> None:
    assert _db is not None and _vectors is not None
    while True:
        try:
            await cleanup(_db, _vectors, SETTINGS.retention_days)
            if SETTINGS.workspace_isolation:
                from datetime import UTC, datetime, timedelta

                prune_workspaces(
                    SETTINGS.workspace_root,
                    datetime.now(UTC) - timedelta(days=SETTINGS.retention_days),
                )
        except Exception:
            logger.debug("cleanup failed", exc_info=True)
        await asyncio.sleep(86400)


async def _escalation_loop() -> None:
    from datetime import UTC, datetime

    assert _db is not None
    presence = SqlPresence(_db)
    affect = SqlAffect(_db)
    while True:
        try:
            now = datetime.now(UTC)
            for row in await presence.scan_unanswered(now):
                steps = crossed(row["sent_at"], row["stage"], now)
                for stage, dv, de in steps:
                    await affect.apply_escalation(row["chat_id"], dv=dv, de=de)
                    await presence.advance_unanswered(row["id"], stage)
        except Exception:
            logger.debug("escalation scan failed", exc_info=True)
        await asyncio.sleep(SETTINGS.unanswered_interval_seconds)


async def _linger_loop() -> None:
    from datetime import UTC, datetime

    assert _schedule is not None and _service is not None
    while True:
        try:
            for job in await _schedule.due(datetime.now(UTC)):
                await _service.linger_tick(dict(job))
        except Exception:
            logger.debug("linger tick failed", exc_info=True)
        await asyncio.sleep(SETTINGS.linger_tick_interval_seconds)


async def _drive_loop() -> None:
    from datetime import UTC, datetime

    from dxkuma_agent.domain import ChatKey, Scope
    from dxkuma_agent.gating.pipeline import TriggerPath
    from dxkuma_agent.reflection.offset import decay as offset_decay

    assert _db is not None and _drive is not None and _service is not None
    affect = SqlAffect(_db)
    while True:
        try:
            now = datetime.now(UTC)
            for attempt in await _drive.due_attempts(
                now, window_seconds=SETTINGS.drive_override_seconds
            ):
                await _drive.mark(attempt["id"], "fell_flat")
                await affect.apply_outcome(attempt["chat_id"], "fell_flat")
                await affect.apply_escalation(attempt["chat_id"], dv=-0.05, de=-0.05)
                if _offsets:
                    current = await _offsets.get(attempt["chat_id"])
                    await _offsets.set(
                        attempt["chat_id"],
                        on_outcome(
                            current,
                            landed=False,
                            floor=SETTINGS.proactivity_offset_floor,
                            ceiling=SETTINGS.proactivity_offset_ceiling,
                            up_step=SETTINGS.proactivity_offset_up_step,
                            down_step=SETTINGS.proactivity_offset_down_step,
                        ),
                    )
            if _offsets:
                hours = SETTINGS.drive_interval_seconds / 3600
                for row in await _offsets.all():
                    moved = offset_decay(
                        row["offset"],
                        hours=hours,
                        per_hour=SETTINGS.proactivity_offset_decay_per_hour,
                        floor=SETTINGS.proactivity_offset_floor,
                        ceiling=SETTINGS.proactivity_offset_ceiling,
                    )
                    if moved != row["offset"]:
                        await _offsets.set(row["chat_id"], moved)
            for state in await _drive.due(now):
                chat_id = state["chat_id"]
                chat = ChatKey.parse(chat_id)
                actor = chat.native_id if chat.scope is Scope.PRIVATE else ""
                if (
                    _puller is not None
                    and chat.scope is Scope.PRIVATE
                    and await _puller.maybe_start(chat, actor)
                ):
                    await _drive.defer(
                        chat_id, now=now, seconds=SETTINGS.drive_interval_seconds
                    )
                    continue
                intents = await _drive.due_intents(chat_id, now)
                path = (
                    TriggerPath.IMMEDIATE_FOLLOWUP
                    if state["override_until"] and state["override_until"] <= now
                    else TriggerPath.DRIVE_TICK
                )
                if (
                    chat.scope is Scope.GROUP
                    and not intents
                    and path is TriggerPath.DRIVE_TICK
                ):
                    continue
                await _service.drive_tick(chat, actor, path, intents)
        except Exception:
            logger.debug("drive tick failed", exc_info=True)
        await asyncio.sleep(SETTINGS.drive_interval_seconds)


async def _reflection_loop() -> None:
    from dxkuma_agent.runner.context import load_persona

    assert (
        _db is not None
        and _drive is not None
        and _memory is not None
        and _offsets is not None
        and _decisions is not None
        and _skills is not None
    )
    reflection_model = (
        SETTINGS.reflection_model or SETTINGS.side_model or SETTINGS.model
    )
    if _side is not None and reflection_model:
        reflector = AnyLlmSide(
            provider=SETTINGS.side_provider,
            model=reflection_model,
            api_base=SETTINGS.side_api_base,
            api_key=SETTINGS.side_api_key,
            timeout=SETTINGS.side_timeout,
        )
    else:
        reflector = SdkReflector(
            cc_bin=SETTINGS.cc_bin,
            model=reflection_model,
            sandbox=SETTINGS.sandbox,
        )
    loop = ReflectionLoop(
        _db,
        _drive,
        _memory,
        _offsets,
        _skills,
        _decisions,
        reflector=reflector,
        vectors=_vectors,
        embedder=_embedder,
        skill_collection=SETTINGS.skill_collection,
        skill_threshold=SETTINGS.skill_similarity_threshold,
        persona=load_persona(
            Path(SETTINGS.persona_path) if SETTINGS.persona_path else None
        ),
        window_seconds=SETTINGS.reflection_window_seconds,
        offset_floor=SETTINGS.proactivity_offset_floor,
        offset_ceiling=SETTINGS.proactivity_offset_ceiling,
        cost=_cost,
        audit=_audit,
        cap=SETTINGS.cost_cap_reflection,
    )
    await loop.backfill_skills()
    while True:
        await asyncio.sleep(SETTINGS.reflection_interval_seconds)
        try:
            await loop.run_once()
        except Exception:
            logger.debug("reflection run failed", exc_info=True)


async def _callback_loop() -> None:
    from datetime import UTC, datetime

    assert _callbacks is not None and _service is not None and _audit is not None
    while True:
        try:
            await scan_callbacks(
                _callbacks,
                _service.callback_tick,
                _audit,
                now=datetime.now(UTC),
                is_busy=_service._dispatcher.busy,
                max_attempts=SETTINGS.callback_max_attempts,
                backoff_seconds=SETTINGS.callback_retry_base_seconds,
            )
        except Exception:
            logger.debug("callback scan failed", exc_info=True)
        await asyncio.sleep(SETTINGS.callback_scan_interval_seconds)


async def _embedding_loop() -> None:
    assert _db is not None and _vectors is not None and _embedder is not None
    while True:
        await asyncio.sleep(SETTINGS.embedding_sweep_interval_seconds)
        try:
            async with asyncio.timeout(SETTINGS.embedding_timeout):
                n = await sweep_embeddings(
                    _db,
                    _vectors,
                    _embedder,
                    episodic=SETTINGS.episodic_collection,
                    checkpoint=SETTINGS.checkpoint_collection,
                    model=SETTINGS.embedding_model,
                    batch_limit=SETTINGS.embedding_batch_limit,
                )
            if n and _audit is not None:
                await _audit.write("embedding_swept", count=n)
        except Exception as exc:
            logger.debug("embedding sweep failed", exc_info=True)
            if _audit is not None:
                await _audit.write("embedding_sweep_failed", error=type(exc).__name__)


async def _health_digest_loop() -> None:
    from datetime import datetime

    assert _db is not None
    audit = SqlAudit(_db)
    while True:
        try:
            now = datetime.now().astimezone()
            today = now.date().isoformat()
            last = await audit.recent(1, kind="health_digest")
            done_today = bool(last and last[0]["payload"].get("date") == today)
            if now.hour >= SETTINGS.health_digest_hour and not done_today:
                signals = await collect_health(
                    _db,
                    SETTINGS.health,
                    skills=_skills,
                    vectors=_vectors,
                    skill_collection=SETTINGS.skill_collection,
                    embedding_model=SETTINGS.embedding_model,
                )
                body = build_health_digest(signals, now)
                if body:
                    await audit.write("health_digest", **body)
        except Exception:
            logger.debug("health digest failed", exc_info=True)
        await asyncio.sleep(SETTINGS.health_digest_interval_seconds)


@driver.on_shutdown
async def _stop() -> None:
    if _cleanup_task:
        _cleanup_task.cancel()
    if _escalation_task:
        _escalation_task.cancel()
    if _linger_task:
        _linger_task.cancel()
    if _drive_task:
        _drive_task.cancel()
    if _reflection_task:
        _reflection_task.cancel()
    if _callback_task:
        _callback_task.cancel()
    if _embedding_task:
        _embedding_task.cancel()
    if _health_digest_task:
        _health_digest_task.cancel()
    if _service:
        await _service.close()
    if _vectors:
        await _vectors.close()
    if _embedder:
        close = getattr(_embedder, "close", None)
        if close is not None:
            await close()
    if _db:
        await _db.dispose()


matcher = on_message(priority=10)
notice = on_notice(priority=10)
trial_message_gate = on_message(priority=1, block=False)
trial_notice_gate = on_notice(priority=1, block=False)
forget_cmd = on_command("forget", priority=5)
why_cmd = on_command("why", priority=5)
setsticker_cmd = on_command("setsticker", priority=5)
consent_cmd = on_command("consent", priority=5)
cost_cmd = on_command("cost", priority=5)
why_query_cmd = on_command("why_query", priority=5)
audit_cmd = on_command("audit", priority=5)
admin_cmd = on_command("admin", priority=5)
trial_cmd = on_command("trial", priority=5)
revoke_cmd = on_command("revoke", priority=5)
slow_cmd = on_command("setslowinterrupt", priority=5)
diagnose_cmd = on_command("diagnose", priority=5)
setmodel_cmd = on_command("setmodel", priority=5)
settool_cmd = on_command("settool", priority=5)
reloadprompt_cmd = on_command("reloadprompt", priority=5)


def to_onebot12(event: Event) -> dict[str, Any]:
    raw = event.model_dump()
    detail = "group" if raw.get("group_id") else "private"
    raw.setdefault("detail_type", detail)
    return raw


async def _is_admin(user_id: str) -> bool:
    if _guardians is None:
        ids = {x.strip() for x in SETTINGS.admin_ids.split(",") if x.strip()}
        return not ids or user_id in ids
    if await _guardians.exists(user_id):
        return True
    return await _guardians.count() == 0


async def _is_group_admin(bot: Bot, group_id: str, user_id: str) -> bool:
    try:
        info = await bot.call_api(
            "get_group_member_info",
            group_id=group_id,
            user_id=user_id,
            no_cache=True,
        )
    except Exception:
        return False
    return str((info or {}).get("role", "")) in {"admin", "owner"}


def _event_chat(event: Event) -> ChatKey | None:
    raw = event.model_dump()
    actor = str(raw.get("user_id") or "")
    if not actor:
        return None
    group_id = raw.get("group_id")
    scope = Scope.GROUP if group_id else Scope.PRIVATE
    return ChatKey("onebot12", scope, str(group_id or actor))


async def _trial_allows(chat: ChatKey, sender_id: str) -> bool:
    """测试模式关闭时全放行；开启时只放行管理员私聊与白名单会话。"""
    if not SETTINGS.trial_mode:
        return True
    if chat.scope is Scope.PRIVATE and await _is_admin(sender_id):
        return True
    if _trial is None:
        return False
    return await _trial.exists(str(chat))


def _parse_trial_target(tokens: list[str]) -> str | None:
    if len(tokens) == 1 and tokens[0].count(":") >= 2:
        try:
            chat = ChatKey.parse(tokens[0])
        except ValueError:
            return None
        return str(chat) if chat.native_id.isdigit() else None
    if len(tokens) == 2 and tokens[0] in {"group", "private"}:
        scope, native_id = tokens
        if native_id.isdigit() and len(native_id) <= 32:
            return f"onebot12:{scope}:{native_id}"
    return None


@trial_message_gate.handle()
async def _gate_trial_message(bot: Bot, event: Event, matcher: Matcher) -> None:
    inbound = normalize(to_onebot12(event))
    if inbound is None or await _trial_allows(inbound.chat, inbound.sender_id):
        return
    matcher.stop_propagation()
    await matcher.finish()


@trial_notice_gate.handle()
async def _gate_trial_notice(bot: Bot, event: Event, matcher: Matcher) -> None:
    chat = _event_chat(event)
    if chat is None:
        return
    actor = str(event.model_dump().get("user_id") or "")
    if await _trial_allows(chat, actor):
        return
    matcher.stop_propagation()
    await matcher.finish()


async def _ambient_beat(chat_id: str) -> None:
    if _ambient is None or _affect is None:
        return
    nudge = await _ambient.beat(
        chat_id,
        alpha=SETTINGS.ambient_alpha,
        baseline=SETTINGS.ambient_baseline,
        gain=SETTINGS.ambient_gain,
        limit=SETTINGS.ambient_limit,
    )
    await _affect.apply_ambient(chat_id, delta=nudge)


def _note_source(chat_id: str, is_bot: bool) -> bool:
    """连续智能体源计数；返回 True 表示已熔断、本事件应丢弃。

    人源事件清零；阈值 <=0 关闭。反应式消息与交互原语共用同一份计数。
    """
    if SETTINGS.loop_breaker_threshold <= 0:
        return False
    if not is_bot:
        _bot_streak[chat_id] = 0
        return False
    streak = _bot_streak.get(chat_id, 0) + 1
    _bot_streak[chat_id] = streak
    return streak > SETTINGS.loop_breaker_threshold


def _ensure_gate(self_id: str) -> MinimalGate:
    global _gate
    if _gate is None or _gate.self_id != self_id:
        _gate = MinimalGate(self_id)
    return _gate


@forget_cmd.handle()
async def _on_forget(bot: Bot, event: Event) -> None:
    inbound = normalize(to_onebot12(event))
    if inbound is None:
        return
    if inbound.chat.scope is not Scope.PRIVATE:
        await forget_cmd.finish("私聊里发 /forget 才有效。")
    if _db is None or _vectors is None:
        await forget_cmd.finish("还没准备好。")
    await forget_chat(_db, _vectors, str(inbound.chat))
    if SETTINGS.workspace_isolation:
        remove_workspace(SETTINGS.workspace_root, inbound.chat)
    await forget_cmd.finish(
        "清掉了本会话的短期上下文；画像和长期记忆只是降权，不物理删除。"
    )


@why_cmd.handle()
async def _on_why(bot: Bot, event: Event) -> None:
    inbound = normalize(to_onebot12(event))
    if inbound is None:
        return
    if inbound.chat.scope is not Scope.PRIVATE:
        await why_cmd.finish("私聊里发 /why 才有效。")
    if _decisions is None:
        await why_cmd.finish("还没准备好。")
    row = await _decisions.latest(str(inbound.chat))
    if row is None:
        await why_cmd.finish("本会话还没有决策记录。")
    await why_cmd.finish(explain(row))


@revoke_cmd.handle()
async def _on_revoke(bot: Bot, event: Event) -> None:
    inbound = normalize(to_onebot12(event))
    if inbound is None:
        return
    if inbound.chat.scope is not Scope.PRIVATE and not await _is_admin(
        inbound.sender_id
    ):
        await revoke_cmd.finish("群里只有监护人能撤回。")
    if _service is None:
        await revoke_cmd.finish("还没准备好。")
    message_id = inbound.reply_to or await _service.sent_log.latest_message(
        str(inbound.chat)
    )
    if not message_id:
        await revoke_cmd.finish("没有可撤回的消息。")
    try:
        await bot.call_api("delete_msg", message_id=message_id)
    except Exception:
        await revoke_cmd.finish("撤回失败（可能超时或平台不支持）。")
    await revoke_cmd.finish("已撤回。")


@slow_cmd.handle()
async def _on_setslowinterrupt(bot: Bot, event: Event) -> None:
    inbound = normalize(to_onebot12(event))
    if inbound is None:
        return
    if inbound.chat.scope is not Scope.GROUP:
        await slow_cmd.finish("在群里发 /setslowinterrupt on|off。")
    if not await _is_group_admin(bot, inbound.chat.native_id, inbound.sender_id):
        await slow_cmd.finish("只有群管理员/群主能开关插句嘴。")
    if _slow is None:
        await slow_cmd.finish("还没准备好。")
    arg = event.get_plaintext().strip().split(maxsplit=1)
    value = arg[1].strip().lower() if len(arg) > 1 else ""
    if value not in {"on", "off"}:
        await slow_cmd.finish("用法：/setslowinterrupt on|off")
    await _slow.set_enabled(str(inbound.chat), value == "on")
    if value == "on":
        await slow_cmd.finish(
            "已开启：被 @/回复后 "
            f"{int(SETTINGS.slow_interrupt_window_seconds)} 秒窗口内，"
            "会读群里的非 @ 消息并判断要不要插句嘴；未被接话的内容不留存。"
        )
    await slow_cmd.finish("已关闭。")


@setsticker_cmd.handle()
async def _on_setsticker(bot: Bot, event: Event) -> None:
    inbound = normalize(to_onebot12(event))
    if inbound is None:
        return
    if inbound.chat.scope is not Scope.PRIVATE and not await _is_admin(
        inbound.sender_id
    ):
        await setsticker_cmd.finish("群里只有监护人能开关贴纸学习。")
    if _stickers is None:
        await setsticker_cmd.finish("还没准备好。")
    arg = event.get_plaintext().strip().split(maxsplit=1)
    value = arg[1].strip().lower() if len(arg) > 1 else ""
    if value not in {"on", "off"}:
        await setsticker_cmd.finish("用法：/setsticker on|off")
    if value == "on" and not CAPABILITIES.sticker:
        await setsticker_cmd.finish("当前平台没声明贴纸能力，先不开。")
    await _stickers.set_enabled(str(inbound.chat), value == "on")
    if value == "on":
        await setsticker_cmd.finish(
            "开始学习本会话里的贴纸（采集的是他人发的内容，识别结果留在本会话）。"
        )
    await setsticker_cmd.finish("已停止学习贴纸。")


@setmodel_cmd.handle()
async def _on_setmodel(bot: Bot, event: Event) -> None:
    inbound = normalize(to_onebot12(event))
    if inbound is None:
        return
    if inbound.chat.scope is Scope.GROUP:
        allowed = await _is_group_admin(bot, inbound.chat.native_id, inbound.sender_id)
    else:
        allowed = await _is_admin(inbound.sender_id)
    if not allowed:
        await setmodel_cmd.finish("只有管理员能切模型。")
    if _chat_settings is None or _audit is None:
        await setmodel_cmd.finish("还没准备好。")
    parts = (inbound.text or "").strip().split(maxsplit=1)
    name = parts[1].strip() if len(parts) > 1 else ""
    if not name:
        await setmodel_cmd.finish("用法：/setmodel <模型名>（default 恢复默认）")
    if name.casefold() in {"default", "off"}:
        await _chat_settings.set_model(str(inbound.chat), None)
        await _audit.write("model_reset", chat_id=str(inbound.chat))
        await setmodel_cmd.finish("已恢复默认模型。")
    await _chat_settings.set_model(str(inbound.chat), name)
    await _audit.write(
        "model_set", chat_id=str(inbound.chat), model=name, by=inbound.sender_id
    )
    await setmodel_cmd.finish(
        f"本会话已切到 {name}。注意 DXKUMA_MODEL_MEDIA_KINDS 不会跟着变："
        "多模态能力是绑在主模型身份上的静态声明，需要手动改。"
    )


@settool_cmd.handle()
async def _on_settool(bot: Bot, event: Event) -> None:
    inbound = normalize(to_onebot12(event))
    if inbound is None:
        return
    if inbound.chat.scope is Scope.GROUP:
        allowed = await _is_group_admin(bot, inbound.chat.native_id, inbound.sender_id)
    else:
        allowed = await _is_admin(inbound.sender_id)
    if not allowed:
        await settool_cmd.finish("只有管理员能开关工具。")
    if _chat_settings is None or _tool_registry is None or _audit is None:
        await settool_cmd.finish("还没准备好。")
    parts = (inbound.text or "").strip().split(maxsplit=2)
    name = parts[1].strip() if len(parts) > 1 else ""
    value = parts[2].strip().lower() if len(parts) > 2 else ""
    if not name or value not in {"on", "off"}:
        await settool_cmd.finish("用法：/settool <工具名> on|off")
    if name not in _tool_registry.names():
        await settool_cmd.finish(f"没有这个外部工具：{name}")
    await _chat_settings.set_tool(str(inbound.chat), name, enabled=value == "on")
    await _audit.write(
        "tool_toggled",
        chat_id=str(inbound.chat),
        tool=name,
        enabled=value == "on",
        by=inbound.sender_id,
    )
    await settool_cmd.finish(f"已{'开启' if value == 'on' else '关闭'}工具 {name}。")


@reloadprompt_cmd.handle()
async def _on_reloadprompt(bot: Bot, event: Event) -> None:
    inbound = normalize(to_onebot12(event))
    if inbound is None:
        return
    if inbound.chat.scope is not Scope.PRIVATE and not await _is_admin(
        inbound.sender_id
    ):
        await reloadprompt_cmd.finish("只有监护人能重载人格。")
    if _executor is None:
        await reloadprompt_cmd.finish("还没准备好。")
    if not SETTINGS.persona_path:
        await reloadprompt_cmd.finish("没配人格文件。")
    _executor.reload_persona()
    if _audit is not None:
        await _audit.write("persona_reloaded", by=inbound.sender_id)
    await reloadprompt_cmd.finish("人格提示已重载，下一回合生效。")


@diagnose_cmd.handle()
async def _on_diagnose(bot: Bot, event: Event) -> None:
    inbound = normalize(to_onebot12(event))
    if inbound is None:
        return
    if not await _is_admin(inbound.sender_id):
        await diagnose_cmd.finish("只有监护人能看健康检查。")
    if _db is None:
        await diagnose_cmd.finish("还没准备好。")
    parts = (inbound.text or "").strip().split(maxsplit=1)
    sub = parts[1].strip().lower() if len(parts) > 1 else ""
    if sub == "digest":
        rows = await _audit.recent(7, kind="health_digest") if _audit else []
        await diagnose_cmd.finish(render_health_digest(rows))
    if sub == "model":
        state, ms = await probe_model(
            cc_bin=SETTINGS.cc_bin, model=SETTINGS.model, sandbox=SETTINGS.sandbox
        )
        if _audit is not None:
            await _audit.write("model_probe", state=state, ms=ms)
        await diagnose_cmd.finish(f"主模型：{state}（{ms} ms）")
    try:
        signals = await collect_health(
            _db,
            SETTINGS.health,
            skills=_skills,
            vectors=_vectors,
            skill_collection=SETTINGS.skill_collection,
            embedding_model=SETTINGS.embedding_model,
        )
    except Exception as exc:
        await diagnose_cmd.finish(f"健康检查失败：{type(exc).__name__}（详情见日志）")
    if _audit is not None:
        for sig in signals:
            if sig.triggered:
                await _audit.write("health_signal", name=sig.name, value=sig.value)
    await diagnose_cmd.finish(render_health(signals))


@consent_cmd.handle()
async def _on_consent(bot: Bot, event: Event) -> None:
    inbound = normalize(to_onebot12(event))
    if inbound is None:
        return
    if inbound.chat.scope is not Scope.PRIVATE:
        await consent_cmd.finish("私聊里发 /consent on|off 才有效。")
    arg = event.get_plaintext().strip().split(maxsplit=1)
    value = arg[1].strip().lower() if len(arg) > 1 else ""
    if value not in {"on", "off"}:
        await consent_cmd.finish("用法：/consent on|off")
    from dxkuma_agent.storage.pull import SqlPull

    if _db is None:
        await consent_cmd.finish("还没准备好。")
    await SqlPull(_db).set(inbound.sender_id, value == "on")
    if value == "on":
        await consent_cmd.finish(
            "同意后我会偶尔拉取你其他平台的公开资料写进画像；发 /consent off 随时撤回。"
        )
    await consent_cmd.finish("已撤回跨平台拉取同意（已写入的画像保留）。")


@cost_cmd.handle()
async def _on_cost(bot: Bot, event: Event) -> None:
    inbound = normalize(to_onebot12(event))
    if inbound is None:
        return
    if inbound.chat.scope is not Scope.PRIVATE:
        await cost_cmd.finish("私聊里发 /cost 才有效。")
    if _cost is None:
        await cost_cmd.finish("还没准备好。")
    caps = {
        "reply": SETTINGS.cost_cap_reply,
        "proactive": SETTINGS.cost_cap_proactive,
        "reflection": SETTINGS.cost_cap_reflection,
        "multimodal": SETTINGS.cost_cap_multimodal,
        "embedding": SETTINGS.cost_cap_embedding,
        "delegate": SETTINGS.cost_cap_delegate,
        "tts": SETTINGS.cost_cap_tts,
    }
    await cost_cmd.finish(
        render_cost(
            await _cost.summary(),
            caps,
            month=await _cost.summary(days=30),
            tokens=await _cost.token_summary(),
            cache=await _cost.cache_summary(),
        )
    )


@why_query_cmd.handle()
async def _on_why_query(bot: Bot, event: Event) -> None:
    inbound = normalize(to_onebot12(event))
    if inbound is None:
        return
    if inbound.chat.scope is not Scope.PRIVATE:
        await why_query_cmd.finish("私聊里发 /why_query 才有效。")
    if _memory is None or _weights is None or _service is None:
        await why_query_cmd.finish("检索还没准备好。")
    tail = event.get_plaintext().strip()
    tail = tail.split(maxsplit=1)[1] if len(tail.split(maxsplit=1)) > 1 else ""
    if not tail:
        await why_query_cmd.finish("用法：/why_query <query> [@valence,energy]")
    query, _, mood_raw = tail.partition(" @")
    if _embedder is None:
        rows = await _memory.search_text(
            inbound.chat,
            inbound.sender_id,
            query,
            pool=SETTINGS.recall_candidate_pool,
        )
        await why_query_cmd.finish(render_offline(rows))
    mood = None
    if mood_raw:
        try:
            v, e = [float(x) for x in mood_raw.split(",")]
            mood = (v, e)
        except ValueError:
            mood = None
    if mood is None and _db is not None:
        state = await SqlAffect(_db).effective_fast(
            str(inbound.chat),
            start_hour=SETTINGS.circadian_start_hour,
            end_hour=SETTINGS.circadian_end_hour,
            amount=SETTINGS.circadian_amount,
        )
        mood = (state.valence, state.energy)
    try:
        vector = (await _embedder.embed([query[:200]]))[0]
    except Exception:
        rows = await _memory.search_text(
            inbound.chat,
            inbound.sender_id,
            query,
            pool=SETTINGS.recall_candidate_pool,
        )
        await why_query_cmd.finish(render_offline(rows))
    rows = await _memory.explain_recall(
        inbound.chat,
        inbound.sender_id,
        vector,
        pool=SETTINGS.recall_candidate_pool,
        weights=_weights,
        current_mood=mood,
    )
    await why_query_cmd.finish(render_why_query(rows))


@audit_cmd.handle()
async def _on_audit(bot: Bot, event: Event) -> None:
    from datetime import UTC, datetime

    inbound = normalize(to_onebot12(event))
    if inbound is None:
        return
    if inbound.chat.scope is not Scope.PRIVATE:
        await audit_cmd.finish("私聊里发 /audit 才有效。")
    if not await _is_admin(inbound.sender_id):
        await audit_cmd.finish("只有监护人能看审计。")
    if _audit is None:
        await audit_cmd.finish("还没准备好。")
    tokens = event.get_plaintext().strip().split()[1:]
    export = bool(tokens and tokens[0] == "export")
    if export:
        tokens = tokens[1:]
    limit, chat_id, kind = 50, None, None
    for token in tokens:
        if token.startswith("chat="):
            chat_id = token[5:].strip() or None
        elif token.startswith("kind="):
            value = token[5:].strip()
            if (
                value
                and len(value) <= 32
                and all(c.isalnum() or c == "_" for c in value)
            ):
                kind = value
        else:
            try:
                limit = int(token)
            except ValueError:
                pass
    limit = max(1, min(200, limit))
    rows = await _audit.recent(limit, chat_id=chat_id, kind=kind)
    if export:
        folder = Path(SETTINGS.audit_export_dir)
        name = datetime.now(UTC).strftime("audit-%Y%m%d-%H%M%S.jsonl")
        payload = render_jsonl(rows)

        def _write() -> Path:
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / name
            path.write_text(payload, encoding="utf-8")
            return path

        path = await asyncio.to_thread(_write)
        await audit_cmd.finish(f"已导出 {len(rows)} 条到 {path}")
    await audit_cmd.finish(render_audit(rows))


@admin_cmd.handle()
async def _on_admin(bot: Bot, event: Event) -> None:
    inbound = normalize(to_onebot12(event))
    if inbound is None:
        return
    if inbound.chat.scope is not Scope.PRIVATE:
        await admin_cmd.finish("私聊里发 /admin 才有效。")
    if _guardians is None or _audit is None:
        await admin_cmd.finish("还没准备好。")
    if not await _is_admin(inbound.sender_id):
        await admin_cmd.finish("只有监护人能改名单。")
    args = event.get_plaintext().strip().split(maxsplit=2)
    sub = args[1].lower() if len(args) > 1 else "list"
    if sub == "list":
        ids = await _guardians.all()
        await admin_cmd.finish(
            "监护人：" + ", ".join(ids)
            if ids
            else "名单为空：当前任何人可管理，先 add 一个锁定。"
        )
    if sub not in {"add", "remove"} or len(args) < 3:
        await admin_cmd.finish("用法：/admin [list|add <qq>|remove <qq>]")
    user_id = args[2].strip()
    if not user_id.isdigit() or len(user_id) > 32:
        await admin_cmd.finish("user_id 应为数字 QQ。")
    if sub == "add":
        await _guardians.add(user_id)
        await _audit.write("guardian_added", user_id=user_id, by=inbound.sender_id)
        await admin_cmd.finish(f"已加入监护人：{user_id}")
    removed = await _guardians.remove(user_id)
    await _audit.write("guardian_removed", user_id=user_id, by=inbound.sender_id)
    await admin_cmd.finish("已移除。" if removed else "本来就不在名单里。")


@trial_cmd.handle()
async def _on_trial(bot: Bot, event: Event) -> None:
    inbound = normalize(to_onebot12(event))
    if inbound is None:
        return
    if inbound.chat.scope is not Scope.PRIVATE:
        await trial_cmd.finish("私聊里发 /trial 才有效。")
    if _trial is None or _audit is None:
        await trial_cmd.finish("还没准备好。")
    if not await _is_admin(inbound.sender_id):
        await trial_cmd.finish("只有监护人能改白名单。")
    parts = event.get_plaintext().strip().split()
    sub = parts[1].lower() if len(parts) > 1 else "list"
    if sub == "list":
        items = await _trial.all()
        lines = [
            f"测试模式：{'开' if SETTINGS.trial_mode else '关'}（DXKUMA_TRIAL_MODE）。"
            f"白名单 {len(items)} 个。"
        ]
        lines.extend(items[:50])
        if not SETTINGS.trial_mode:
            lines.append("当前未启用；名单先保留。")
        lines.append(
            "用法：/trial [list|add group <群号>|add private <qq>|"
            "add <platform:scope:id>|remove ...]"
        )
        await trial_cmd.finish("\n".join(lines))
    target = _parse_trial_target(parts[2:])
    if sub not in {"add", "remove"} or target is None:
        await trial_cmd.finish(
            "用法：/trial add group <群号> | add private <qq> | "
            "add <platform:scope:id> | remove <同上>"
        )
    if sub == "add":
        await _trial.add(target)
        await _audit.write("trial_added", chat_id=target, by=inbound.sender_id)
        await trial_cmd.finish(f"已加入测试白名单：{target}")
    removed = await _trial.remove(target)
    await _audit.write("trial_removed", chat_id=target, by=inbound.sender_id)
    await trial_cmd.finish("已移除。" if removed else "本来就不在名单里。")


@notice.handle()
async def _on_notice(bot: Bot, event: Event) -> None:
    if _service is None:
        return
    raw = event.model_dump()
    actor = str(raw.get("user_id") or "")
    if not actor:
        return
    notice = raw.get("notice_type")
    group_id = raw.get("group_id")
    chat = ChatKey(
        "onebot12",
        Scope.GROUP if group_id else Scope.PRIVATE,
        str(group_id or actor),
    )

    async def interaction(ev: Any, text: str) -> None:
        assert _service is not None
        if ev.chat.scope is Scope.GROUP and not ev.is_bot:
            await _ambient_beat(str(ev.chat))
        await _service.submit(
            InboundEvent(
                message_id=f"interaction:{uuid.uuid4().hex}",
                chat=ev.chat,
                sender_id=ev.actor_id,
                sender_name=str((raw.get("sender") or {}).get("nickname", "")),
                text=text,
                is_bot=ev.is_bot,
            )
        )

    ev = to_interaction(raw, bot.self_id)
    if ev is not None:
        text = INTERACTIONS.render(ev.kind, ev.payload)
        if text is None:
            return
        if ev.kind == "reaction" and ev.target_id:
            own = await _service.sent_log.by_message(ev.target_id)
            ev.target_is_self = own is not None
        if ev.target_is_self:
            if _note_source(str(ev.chat), ev.is_bot):
                return
            await interaction(ev, text)
        else:
            if _note_source(str(ev.chat), ev.is_bot):
                return
            if ev.chat.scope is Scope.GROUP and not ev.is_bot:
                await _ambient_beat(str(ev.chat))
            await _service.environment_tick(
                ev.chat, ev.actor_id, text, is_bot=ev.is_bot
            )
        return
    if SETTINGS.read_status and chat.scope is Scope.PRIVATE:
        if notice in {"typing", "input_status"}:
            await _service.typing_notice(actor)
            return
        if notice in {"online", "presence", "friend_online"}:
            await _service.online_notice(chat)
            return
    signal = environment_signal(raw, bot.self_id)
    if signal is None or not signal.significant:
        return
    if _note_source(str(signal.chat), signal.is_bot):
        return
    if signal.chat.scope is Scope.GROUP and not signal.is_bot:
        await _ambient_beat(str(signal.chat))
    await _service.environment_tick(
        signal.chat, signal.actor_id, signal.text, is_bot=signal.is_bot
    )


@matcher.handle()
async def _on_message(bot: Bot, event: Event) -> None:
    if _service is None:
        return
    if event.get_plaintext().strip().startswith(("/forget", "/trial")):
        return
    inbound = normalize(to_onebot12(event))
    if inbound is None:
        return
    if _note_source(str(inbound.chat), inbound.is_bot):
        return
    if inbound.chat.scope is Scope.GROUP and not inbound.is_bot:
        await _ambient_beat(str(inbound.chat))
    inbound.transport = bot
    if _learner:
        _learner.submit(str(inbound.chat), sticker_refs(inbound.segments))
    gate = _ensure_gate(bot.self_id)
    decision = await gate.check(inbound, _service.sent_log)
    if not decision.passed:
        if inbound.chat.scope is Scope.GROUP and decision.reason == "unaddressed":
            await _service.slow_interrupt(inbound)
        return
    if _puller and inbound.chat.scope is Scope.PRIVATE:
        await _puller.preempt(inbound.sender_id)
    if _delegator:
        await _delegator.preempt(str(inbound.chat))
    if _schedule:
        await _schedule.cancel(str(inbound.chat))
    if _drive:
        from datetime import UTC as _UTC
        from datetime import datetime as _dt

        landed = await _drive.land_latest(str(inbound.chat))
        if landed and _affect:
            await _affect.apply_outcome(str(inbound.chat), "landed")
        if landed and _offsets:
            current = await _offsets.get(str(inbound.chat))
            await _offsets.set(
                str(inbound.chat),
                on_outcome(
                    current,
                    landed=True,
                    floor=SETTINGS.proactivity_offset_floor,
                    ceiling=SETTINGS.proactivity_offset_ceiling,
                    up_step=SETTINGS.proactivity_offset_up_step,
                    down_step=SETTINGS.proactivity_offset_down_step,
                ),
            )
        await _drive.reset(
            str(inbound.chat),
            now=_dt.now(_UTC),
            base_seconds=SETTINGS.drive_reconnect_base_seconds,
        )
    if _service.presence:
        await _service.presence.touch(str(inbound.chat))
        await _service.presence.clear_unanswered(str(inbound.chat))
    await _service.submit(inbound)
