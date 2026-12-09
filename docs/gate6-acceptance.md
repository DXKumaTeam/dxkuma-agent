# 门 6 验收（进行中）：运营加固

日期：2026-12-08。已交付切片与未完成项记录。

## 范围

六池成本记账与查询：`/cost` 私聊只读汇总、`delegate` 池超限拒绝、`reflection`/`reply`/`proactive`
计数与 token 用量、30 天与 `/forget` 清理。上限口径为“点数”（1 次 = 1 点，1k tokens = 1 点）。`/why_query` 假设性
检索：给定 query 与可选模拟情感坐标，召回候选并展示 recency/importance/relevance/mood 分维度
得分与 id（不产生回合）；无 embedding 时回退字面匹配。沙盒配置 fail-closed：启动前校验，`enabled+failIfUnavailable` 下缺网络
白名单/未开 strict 直接拒绝启动，非致命问题按列表返回。reef 契约入口：套件本身已按
`DXKUMA_CC_BIN` 可切换，新增 `scripts/contract_both.py` 双跑与 CI 条件 reef job（二进制缺失
如实跳过）。`/audit` 私聊只读最近审计摘要（默认 50，夹 1–200），支持 `chat=`/`kind=` 过滤与 `export` 导出 JSONL 文件，不进上下文。`/admin` 私聊增删监护人。

## 证据

| 项                       | 命令                                                  | 结果       |
| ------------------------ | ----------------------------------------------------- | ---------- |
| 单测                     | `uv run pytest -m "not contract and not integration"` | 198 passed |
| 集成（真 PG 19／Qdrant） | `uv run pytest -m integration`                        | 7 passed   |
| 契约（真 claude）        | `uv run pytest -m contract`                           | 13 passed  |
| 静态                     | `uv run ruff check .`                                 | 通过       |

## 已定行为

- 六池常量 reply/proactive/reflection/multimodal/embedding/delegate；上限走静态 config，0 为无限；
  比较口径为 `次数 + tokens/1000`。
- `/cost` 只私聊、只读、不回显历史明细；每池带“上限/无上限”与当日 token 数。
- 委托、跨平台拉取、reply/proactive、reflection、multimodal（贴纸识别与媒体描述）、embedding
  在各自池到上限时跳过或拒绝，均写 `cost_rejected` 审计（delegate 另有 `delegate_over_budget`）。
- token 用量取自 SDK `ResultMessage.usage`（input/output/cache 合计）；embedding 无 usage 时只计次。
- prompt cache 遥测：usage 拆分 input/cache 读/cache 写，成本行分列落库；每轮写 `cache_usage`
  审计（含命中率），`/cost` 当日附读/写/未缓存与命中率。缓存只观测，不参与六池熔断判定。
- 成本行带 `chat_id`，进 30 天清理与 `/forget` 短表。
- 默认沙盒声明 `network.allow=[api.anthropic.com]` + `strictAllowlist=true`；校验是纯函数，
  平台是否真的提供沙盒仍由 SDK 在回合内报错（Windows 即如此）。
- 会话工作目录（ADR-0035）：每 chat 一个 `data/workspaces/<sha256>` 作为 cwd，沙盒写入边界
  跟随该目录；`/forget` 删除、30 天 prune，`DXKUMA_WORKSPACE_ISOLATION=0` 回退进程 cwd。
- `/setmodel <模型名|default>`（per-chat 持久覆盖，成功提醒多模态静态声明）、`/settool
  <外部工具名> on|off`（per-chat 禁用集，core 工具不受影响）、`/reloadprompt`（重读人格，
  下回合生效）落地；群内限群管/群主、私聊限监护人，均写审计。
- `/diagnose model` 另探主模型三态（`up`/`down`/`skipped`，15s 超时，写 `model_probe` 审计）。
- `/audit` 只私聊、只读、按时间倒序；payload 截 120 字；可按 `chat=`/`kind=` 过滤，
  `export` 把同样过滤结果写成 JSONL 到本地目录；审计仍 30 天清理、绝不进模型上下文。
- `/diagnose` 仅监护人：四个只读健康探针（高 importance 积压、tentative 未晋升比、零支撑关系轴、
  embedding 积压），阈值走 `DXKUMA_HEALTH`，触发项写 `health_signal` 审计；不修复、不探主模型。
  另有两项技能索引探针（缺失/陈旧，需向量库，阈值键 `skill_index_*_threshold`）。
- 每日健康摘要：本地时间到 `DXKUMA_HEALTH_DIGEST_HOUR`（默认 9）后首轮把当天阈值触发项写成一条
  `health_digest` 审计；每天最多一条，无触发不写，重启按日期去重；`/diagnose digest` 只读回看最近
  7 条。探测间隔 `DXKUMA_HEALTH_DIGEST_INTERVAL_SECONDS`（默认 300）。覆盖：`tests/test_health_digest.py`。
- `/why_query` 只私聊；query 截 200 字；`@valence,energy` 可显式给坐标，缺省取当前有效情感态；
  可见性过滤与正式召回同源；只读 top 10，不改任何状态。无 embedding 或调用失败时按空白切词做
  description 字面匹配（同样过可见性），并明确标注是离线回退；在线/离线候选都展示 id。
- 监护人名单落 `guardian` 表，`/admin [list|add <qq>|remove <qq>]` 增删；仅名单为空时用
  `DXKUMA_ADMIN_IDS` 播种，两侧都空则开放管理（先 add 一个锁定）。
- reef 双跑入口 `scripts/contract_both.py` 已备；CI reef job 只在 workflow_dispatch 触发，
  找不到二进制时如实 notice 跳过。

## 未完成

- reef 本地环境无二进制，双跑脚本本次实际只跑了 claude；CI job 也未有真实 reef 可执行文件验证。
- 沙盒只在配置层 fail-closed，未在 Linux 目标机实测；Windows 无能力位，已知会在回合内报错。
- embedding token usage 由 `AnyLlmEmbedder` 读取 `usage.prompt_tokens` 上报，经
  contextvar 计量后按实际 token 记 `embedding` 池；缺 usage 时仍按调用计次。
- turn 超时时已拿到的 usage 仍会入账。
- 门 5 委托的 token 用量、reflection 冷却/灰度等其余开放项见门 5 文档。
- 真实 QQ 冒烟。

## 复核（2026-12-08）

- 本节旧“未完成”里的监护人管理与 reef 双跑脚本实为已交付，已移入“已定行为”。
- 当前证据：单测 264 passed、集成 7 passed、契约 15 passed（1 skip、1 xfail）；
  `ruff check`、`ruff format --check`、`ty check .` 全绿。
- 仍开放：reef 实测、Linux 沙盒实测、embedding usage、真实 QQ。

## 复核（2026-12-09，prompt cache 遥测）

- 落地 ADR-0010 2026-07-08 更新节：`sdk_text.usage_split` 归一化
  input/output/cache_read/cache_creation，`RunText` 与 `Round` 携带缓存字段；成本表迁移 0021
  增三列，`/cost` 显示命中率，每轮写 `cache_usage` 审计。
- 计量口径：`tokens` 仍为四项合计供熔断权重使用，缓存仅新增列与展示，不改判定。
- 覆盖：`tests/test_sdk_text.py`（拆分/汇总）、`tests/test_cost.py`（缓存汇总/渲染）、
  `tests/test_service.py::test_round_tokens_charged`（入账与审计）。

## 复核（2026-12-09，embedding usage）

- `memory/embedding.embed_meter`（contextvar）收集 token，`AnyLlmEmbedder` 从
  `usage.prompt_tokens` 上报；service 在 commit/archive 嵌入后按量记 `embedding` 池，
  不再只计次。fake embedder 不报 usage 时行为不变。
- 覆盖：`tests/test_side_llm.py::test_embed_reports_usage`、
  `tests/test_service.py::test_commit_embeds_then_archives`。

## 复核（2026-12-09，技能索引探针）

- `/diagnose` 增 `skill_index_missing`/`skill_index_stale` 两项只读探针，复用
  `audit_index`；无向量库或校验异常时不输出（不误报）。启动 rebuild 仍是修复路径，探针只报。
- 覆盖：`tests/test_health.py::test_skill_index_signals`、
  `test_skill_signals_absent_without_vectors`。

## 复核（2026-12-09，模型探针）

- 补 ADR-0010 2026-12-09 节"仍缺"的 `diagnose model`：`ops/model_probe.py` 三态探针，
  未配模型 skipped、异常/超时 down、收到消息流 up；仅监护人。
- 覆盖：`tests/test_model_probe.py`（skipped/down）、
  `tests/contract/test_contract_probe.py::test_main_model_up`。

## 复核（2026-12-09，全仓审查修复）

- 补齐 ADR-0010 issue #80 三条运行时管理命令：`/setmodel`、`/settool`、`/reloadprompt`；
  新增 `chat_setting` 表（迁移 0023）持久化 per-chat 模型与外部工具禁用集，executor 按 chat
  读取；`/settool` 只过滤 ToolRegistry 外部工具，builtin 与 core 工具不受影响。
- 关系边补 `sensitivity`/`category` 落库与 schema（类目硬覆盖）；注入过滤 `knowing=false`；
  `lookup_relation` 改为恒注册并与注入共用同一可见性 gate（含私聊知情者例外）。
- 决策快照补预算余量、命中意图、召回/归档注入标识（proceed 行与 outcome 行都记），`/why`
  相应渲染；主回合启用 builtin 工具，cwd/沙盒恢复有效（ADR-0035 边界）。
- 覆盖：`tests/test_entry.py`（三条命令）、`tests/test_executor_relations.py`（恒注册/模型
  覆盖/builtin/经济钩子）、`tests/test_service.py`（knowing/gate 注入、快照字段）、
  `tests/test_write.py`（类目硬覆盖）、`tests/test_explain.py`（渲染）。

## 复核（2026-12-09，Standards 审查修复）

逐条核实 14 条判断性发现：12 条确认并修，1 条不适用，1 条部分保留。

- 阶段顺序与实际对齐：删去从未进入的 `TOOLS`/`SENDS` 阶段与 `Pipeline.done()`，design §3
  改为 `sdk（内含工具/发送循环）`。
- 滑动窗口限流三份合为 `RateBudget(limit, window_seconds)`；服务插句嘴与贴纸学习共用。
- `storage.upsert` 助手补到 affect/presence/archive/skills 的残留手写 select→update/insert。
- 段渲染三份合为 `segments.py`（adapter/context/media_lines 共用）。
- 快照 light/else 重复的 time_since/cold_start/intents 段收成一份。
- 新增 `tests/conftest.py` 共享 `db` 夹具，12 个文件的重复定义删除。
- 删死代码：`adapters/base.py`、`executor_noop.py`、`CapabilitySet.edit_or_resend`、
  `spawn()` 后的 `raise AssertionError` 保留（返回类型收口）除外；`BrakeCounter.allows`
  改为 executor 实际调用。
- 参数收口：`SdkRoundExecutor` 的调参项归入 `ExecutorConfig`，`RoundService` 直接读
  `RoundConfig`（不再摊成同名属性）；`chunk` 改名 `subject_kind`，重复 import 清理。
- 不修：根 `GLOSSARY.md` 缺失——docs/agents/domain.md 明确允许静默；`Database.transaction`
  虽语义等同 `session()`，保留命名（ADR-0013 ①层入口）；`evaluate` 第二个返回值仍只测试
  读，作为冷启动 floor 断言保留。
- 覆盖：`tests/test_pipeline.py`、`tests/test_capabilities.py`、`tests/test_brake.py`、
  `tests/test_entry.py`（命令拆到 `entry_commands.py` 后的导入）、`tests/conftest.py`。
