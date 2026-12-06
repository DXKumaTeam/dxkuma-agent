#!/usr/bin/env python3
# ruff: noqa: E501
"""一次性：把 arise ADR 原文移植到本仓，附底物差异与落点。

用法：uv run --no-project python scripts/port_adr.py <arise-docs-adr-dir>
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

SRC = Path(sys.argv[1])
OUT = Path(__file__).resolve().parents[1] / "docs" / "adr"
OUT.mkdir(parents=True, exist_ok=True)

STATUS = {
    "0001": "改形",
    "0002": "作废",
    "0003": "改形",
    "0004": "改形",
    "0005": "保留",
    "0006": "改形",
    "0007": "保留",
    "0008": "保留",
    "0009": "改形",
    "0010": "改形",
    "0011": "改形",
    "0012": "改形",
    "0013": "重写",
    "0014": "保留",
    "0015": "保留",
    "0016": "保留",
    "0017": "保留",
    "0018": "保留",
    "0019": "改形",
    "0020": "改形",
    "0021": "保留",
    "0022": "改形",
    "0023": "作废",
    "0024": "保留",
    "0025": "保留",
    "0026": "保留",
    "0027": "保留",
    "0028": "改形",
    "0029": "保留",
    "0030": "改形",
    "0031": "保留",
    "0032": "保留",
}

DELTA = {
    "0001": """
- 宿主固定为 nonebot；适配器不固定，经 `nonebot-plugin-alconna`（`UniMessage`/`Target`/`SupportScope`）、`nonebot-plugin-uninfo`、`plugin-all4one` 隔离，OneBot 11 首个接入。
- 取消 core/host 两方与 `configure`/`get_ports` 公共插件身份；harness 内部只留 storage/embedding/scheduler 三个测试缝 Protocol。
- `get_persona` 不再需要：单人设，人格是全局文本素材。
- 出口原语走 `UniMessage`；工具港由进程内 MCP 承载（0019）。
- import-contract：`dxkuma_agent` 核心模块禁 import 适配器/nonebot。
""",
    "0002": "",
    "0003": """
- 富文本/多媒体解析交给 `UniMessage` 段；人格侧 `@user`/`face` 等标签仍由渲染表换成段。
- 流式解析器与分句器作废：工具调用即整条消息；打字节奏进发送工具，可同轮多次发送。
- 标签注册表保留为适配器表；未注册标签剔除语义不变。
""",
    "0004": """
- `CapabilitySet` 按适配器声明，取值来自 alconna 支持矩阵＋平台差异；降级分支（无 edit→撤回重发、无 voice→文本等）全部保留。
- 发送前门控留在 harness 工具层；出口经 `UniMessage`，能力位为假时在调用前降级。
- 平台管理能力仍不映射。
""",
    "0005": """
- 方程、衰减、传染、昼夜 nudge、未获回应升级、mood_congruent 打分全部无语义变化；实现搬入 harness，测试照搬。
- 注入改为每回合快照中的一段声明性事实；模态仍不写回情感态。
- 消费方（门控、linger、已读延迟、打字节奏、自我披露、召回偏置）逐一接线。
""",
    "0006": """
- drive tick 变调度作业：零 API 本地跳过 → 预算/门控 → light 回合；不再由 core 定时器驱动。
- 反思变批量离线 query（同类弱反馈 chat 聚合，单请求）；有界步长与权威链不变。
- 单一 recall 出口、可抢占、默认低优先、fail-closed、灰度开关全部保留；抢占点在调度器。
- 深挖委托形态见 0020（独立后台作业）。
""",
    "0007": """
- 无语义变化；解锁按 chat 单调推进，门控/沉默预算/召回阈值/已读窗上限照旧。
- 通知文本随回合快照注入。
""",
    "0008": """
- 单人设后关系图为全局单图；per-persona 维度塌缩，四轴与知情-gate 不变。
- 注入分档与每轮显式边上限保留；`lookup_relation` 仍为工具。
""",
    "0009": """
- 取消 message 表：用户侧不留原文，事件记录带选择性原话引用；助理发送记 `sent`。
- 快照每回合从记忆重建；`commit_memory` 是唯一写入，importance/情绪标签/回指解析同负载。
- 四因子（含 mood_congruence）、敏感 fail-closed、archive 拆分、遗忘曲线、向量必备全部保留；embedding 每回合批量一次、上限 16。
- 两层注入改为"固定系统提示 + 每回合记忆前导"，前缀缓存由系统提示承担。
- 原文只进审计转录（30 天），不进上下文。
""",
    "0010": """
- 成本按回合类型记账（result 的 usage），六池与熔断保留；`/cost` 保留。
- `/why` 只解释宿主侧（闸门得分、注入条目、工具调用、thinking 摘要）；`/why_query` 保留。
- `forget` 清短期记忆记录；长期走遗忘曲线。
- 管理命令改由 alconna 解析；监护审批删除，prompt 级权限交 `permission_prompts=none` 一律拒绝。
""",
    "0011": """
- 保留 Postgres/Qdrant/embedding 维度冻结/TTS 可选/三层阈值治理。
- any-llm 与 `on_command` 作废：模型由 SDK 选项指定，命令由 alconna 解析。
- 新依赖钉版本；embedding 默认 API、批量调用。
""",
    "0012": """
- `reply`/`send`、`self_recall`、`edit`、`like_profile` 全变进程内 MCP 工具；句柄与 sent log 留在 harness。
- Outbox 与流式分句作废；打字节奏在发送工具内，每回合发送硬顶与速率预算保留。
- fail-closed（句柄不解析不动）、撤回窗口、edit→recall+resend 降级不变；允许同轮并行多次工具调用。
""",
    "0013": """
- 回合即事务：批次开始即 ack；崩溃不重放；sent log 独立提交实现 at-most-once。
- `commit_memory` 成功后才关回合；崩溃由审计转录跑一次恢复 ingest；下一回合带失败注记。
- 刹车命中走收尾轮并标 `braked`；模型不回复是预期，机制不代发。
""",
    "0014": """
- `EnvironmentSignal`/`AmbientTelemetrySignal` 由适配器 postprocessor 产出；tier-1 速率 EMA、tier-2 候选不变。
- 易逝不入库、智能体源熔断、隐私分型全部保留。
""",
    "0015": """
- Knowledge per-chat、Lore 全局；关键词触发、差异化合并、日期触发、cap、敏感分桶不变。
- 写入并入 commit 负载，合并前查重。
""",
    "0016": """
- 回指解析并入 commit 负载；`resolved_subject` 二元、`null` fail-closed；按目标区别处理照旧。
""",
    "0017": """
- 已读延迟窗按 energy 计算，在批次就绪与起回合之间；倒计时不被新消息重置。
- 覆盖判定（addressed/skipped）从 `quote_message_id` 推导，折进决策快照。
""",
    "0018": """
- 距上次交互挂快照（per-user、低阈值不注入）；时段只进 drive tick light 上下文。
- 均为声明性文本，不驱动方程。
""",
    "0019": """
- 宿主工具变进程内 MCP；按回合上下文决定可见工具集，实质轮计入刹车（reply/send/commit 豁免）。
- 失败即普通 tool result、不自动重试、成本记调用方池。
""",
    "0020": """
- 委托变独立后台 SDK 作业（自进程、独立预算、完成回投）；每 chat 并发 1、全局 8。
- 隔离任务上下文、蒸馏返回、Callback 重入、自然语言取消、按触发源抢占全部保留。
- 不占前台回合，不递归带危险工具。
""",
    "0021": """
- judge 在落库前、用新鲜上下文；静态人格基线、fail-closed、管辖 profile/skill/Knowledge 不变。
- 反思批内候选一次 judge。
""",
    "0022": """
- 固定基线文本置于自定义系统提示最前、零宿主定制；SDK 的 62 字前言仍在其前，接受。
- 反虚构条款保留；与人设漂移守护边界不变。
""",
    "0024": """
- 贴纸识别来自 UniMessage 图片段；per-chat opt-in、精确去重、漂移闸、`search_stickers` 不变。
- 习得贴纸与静态目录并存不合并。
""",
    "0025": """
- `expects_reply` 保留；私聊缩短冷场计时，群聊走独立短窗检查；复用统一门，不新出口。
""",
    "0026": """
- 私聊专属；在线变化缩短冷场计时，输入状态纯参考；能力位独立。
""",
    "0027": """
- per-user 同意、自发目标候选、委托作业执行、两段抢占、profile 产出、consent 命令全部保留。
- 抓取工具经 MCP 注册；成本进 delegate 池。
""",
    "0028": """
- 媒体以 UniMessage 段到达并落盘；主模型支持则给文件路径，不支持则一次兜底描述调用，再不行文本占位。
- 媒体不进记忆管线；逐条 kind 判断不变。
""",
    "0029": """
- 全部触发源共用两级门与沉默预算；事件走全上下文、周期走 light，冷启动下限不变。
- 触发入口只剩：适配器事件、调度作业、Callback、环境候选。
""",
    "0030": """
- `kind` 由适配器能力＋MCP 工具承载；`target_is_self` 由适配器判，旁观转 EnvironmentSignal。
- 未登记 kind 整条丢弃；出站交互仍走工具。
""",
    "0031": """
- `search_memory` 仍为工具，绕过快照、查询截断、计实质轮。
- 检索走 Qdrant 四因子，不新增出口。
""",
    "0032": """
- per-chat opt-in、能量窗、tier-1 恒开、群管理员判定、过后即焚不变。
- 窗口由调度器维护，接话续期。
""",
}

LANDING = {
    "0001": (
        "`src/dxkuma_agent/{adapters,ports,affect,memory,presence,agency,gating,storage,scheduler,runner}/`",
        "`tests/test_import_contract.py`",
        "0",
    ),
    "0002": (
        "`src/dxkuma_agent/runner/pipeline.py`",
        "`tests/test_round_pipeline.py`",
        "0",
    ),
    "0003": (
        "`adapters/segments.py`, `runner/pacing.py`",
        "`tests/adapters/test_renderers.py`, `tests/runner/test_pacing.py`",
        "1",
    ),
    "0004": ("`adapters/capabilities.py`", "`tests/adapters/test_degradation.py`", "1"),
    "0005": (
        "`affect/{state,decay,contagion,nudge,render}.py`",
        "`tests/affect/*`（自 `tests/test_affective_state*.py`）",
        "3",
    ),
    "0006": (
        "`agency/{drive_tick,reflection,goal,offset}.py`, `scheduler/jobs.py`",
        "`tests/agency/test_drive_tick.py`, `tests/agency/test_reflection.py`",
        "4/5",
    ),
    "0007": ("`presence/cold_start.py`", "`tests/presence/test_cold_start.py`", "3"),
    "0008": ("`memory/relationship.py`", "`tests/memory/test_relationship.py`", "2"),
    "0009": (
        "`memory/{recall,commit,archive,sensitivity,embedding}.py`",
        "`tests/memory/test_recall.py`, `test_forgetting.py`, `test_sensitivity.py`",
        "1/2",
    ),
    "0010": ("`ops/{cost,why,forget,admin}.py`", "`tests/ops/*`", "6"),
    "0011": (
        "`config.py`, `storage/`, `memory/embedding.py`",
        "`tests/test_config.py`",
        "0",
    ),
    "0012": (
        "`tools/{send,self_recall,edit,like}.py`, `memory/sent_log.py`",
        "`tests/tools/test_send.py`, `tests/memory/test_sent_log.py`",
        "1",
    ),
    "0013": ("`runner/transaction.py`", "`tests/runner/test_crash_recovery.py`", "1"),
    "0014": (
        "`presence/environment.py`, `adapters/postprocessor.py`",
        "`tests/presence/test_environment.py`",
        "4",
    ),
    "0015": ("`memory/{knowledge,lore}.py`", "`tests/memory/test_knowledge.py`", "2"),
    "0016": ("`memory/anaphora.py`", "`tests/memory/test_anaphora.py`", "2"),
    "0017": ("`presence/read_delay.py`", "`tests/presence/test_read_delay.py`", "3"),
    "0018": ("`presence/temporal.py`", "`tests/presence/test_temporal.py`", "3"),
    "0019": ("`tools/registry.py`", "`tests/tools/test_visibility.py`", "1"),
    "0020": ("`agency/delegate.py`", "`tests/agency/test_delegate.py`", "5"),
    "0021": ("`agency/drift_guard.py`", "`tests/agency/test_drift_guard.py`", "5"),
    "0022": ("`persona/security_baseline.py`", "`tests/persona/test_baseline.py`", "1"),
    "0023": ("—", "—", "—"),
    "0024": ("`memory/stickers.py`", "`tests/memory/test_stickers.py`", "5"),
    "0025": ("`presence/followup.py`", "`tests/presence/test_followup.py`", "4"),
    "0026": ("`presence/status.py`", "`tests/presence/test_status.py`", "4"),
    "0027": (
        "`agency/cross_platform.py`",
        "`tests/agency/test_cross_platform.py`",
        "5",
    ),
    "0028": ("`adapters/media.py`", "`tests/adapters/test_media.py`", "5"),
    "0029": ("`gating/pipeline.py`", "`tests/gating/*`", "1"),
    "0030": (
        "`adapters/interactions.py`, `tools/interactions.py`",
        "`tests/adapters/test_interactions.py`",
        "4",
    ),
    "0031": ("`memory/search_tool.py`", "`tests/memory/test_search_tool.py`", "2"),
    "0032": (
        "`presence/slow_interrupt.py`",
        "`tests/presence/test_slow_interrupt.py`",
        "4",
    ),
}

CUSTOM = {
    "0002": """# ADR-0002 运行时基座：CC 回合取代自研 loop（作废）

> **移植自** arise `docs/adr/0002-runtime-substrate.md`（2026-12-05）。
> **定性**：作废（决策被底物替换，阶段顺序下沉到 runner）。
> **底物**：Claude Agent SDK 回合；每回合新会话；无 CLI/channel。

## 原决策

自研极简状态机：组装上下文 → 流式 LLM → 增量解析 → Outbox → 工具循环 + `run_limit` 硬刹；substrate 定 any-llm。

## 作废原因

CC 已拥有 loop、prompt、工具循环、compaction、权限与用量。再自研一层等于双循环，且 prompt 顺序也拿不回来。

## 接替决策

- 回合 runner 固定阶段：`assemble → sdk → tools → sends → commit → embed → archive`。
- `run_limit` 变实质轮刹车：6 轮尾注提醒、10 轮只许 reply/commit；`max_turns=50` 仅安全网；墙钟 120 秒。
- 流式解析与 any-llm 见 ADR-0003、ADR-0011。

## 落点

- 模块：`src/dxkuma_agent/runner/pipeline.py`
- 测试：`tests/test_round_pipeline.py`
- 门：0
""",
    "0023": """# ADR-0023 定向交互原语（作废，并入 0030）

> **移植自** arise `docs/adr/0023-directed-interaction-primitives.md`（2026-12-05）。
> **定性**：作废（已被 ADR-0029/0030 取代）。
> **底物**：nonebot 适配器事件＋MCP 工具。

## 原决策

`ConversationInput.interaction` 事件、固定 kind、能力港 send/receive 拆分。

## 作废原因

固定 kind 与能力位已被 ADR-0030 的开放登记取代；触发统一并入 ADR-0029。本仓不单独继承。

## 接替

见 ADR-0030（交互登记）与 ADR-0029（统一触发）。

## 落点

无独立模块；由 ADR-0030 的落点承接。
""",
}


def main() -> None:
    for path in sorted(SRC.glob("0*.md")):
        num = path.name[:4]
        if num not in STATUS:
            continue
        if num in CUSTOM:
            text = CUSTOM[num]
        else:
            body = path.read_text(encoding="utf-8")
            body = re.sub(r"^# \d{4} ", f"# ADR-{num} ", body, count=1)
            lines = body.splitlines()
            header = [
                lines[0],
                "",
                f"> **移植自** arise `docs/adr/{path.name}`（2026-12-05）。",
                f"> **定性**：{STATUS[num]}（语义按下方底物差异改写；代码全部重写）。",
                "> **底物**：Claude Agent SDK 回合、nonebot＋alconna/uninfo/all4one、无 channel/CLI/常驻会话。",
                "",
                *lines[1:],
            ]
            mod, test, gate = LANDING[num]
            lines2 = [
                *header,
                "",
                "## 底物差异（本仓）",
                DELTA[num].strip("\n"),
                "",
                "## 落点",
                "",
                f"- 模块：{mod}",
                f"- 测试：{test}",
                f"- 迁移门：{gate}",
                "",
            ]
            text = "\n".join(lines2)
        (OUT / path.name).write_text(text, encoding="utf-8")
        print(f"wrote {path.name}")


if __name__ == "__main__":
    main()
