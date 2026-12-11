# 门 5 验收（进行中）：反思 offset 与氛围能力

日期：2026-12-07。已交付切片与未完成项记录。

## 范围

proactivity offset 的有界容器（floor −0.2／ceiling +0.3）、不对称步长（落空 +0.04、landed
−0.02）、朝零衰减、hit-rate 纯函数、per-chat 持久化与驱逐、周期门注入、结局两路接线
（真人回复 = landed，跟进窗无回应 = fell_flat）、决策快照记录 offset、`/why` 私聊人话渲染
（最近一次决策快照与覆盖结果）、LLM 离线反思批量（弱反馈+命中率 → 教训 JSON）、独立判断的漂移
否决闸（失败 fail-closed，conflict/judge_failed 留痕）、profile/skill/offset 三类候选写入与
`reflected` 标记、深挖委托（ADR-0020）：后台带工具子智能体、隔离任务上下文、每 chat 单任务、
全局并发闸、真中断取消、结果经 Callback 无门控再入全量上下文、drive 发起委托的新消息抢占、贴纸学习（per-chat `/setsticker on|off`、去重、识别后
独立漂移判断、失败静默）与 `search_stickers`/`send_sticker` 工具、`inject_skills` 两级披露、
`register_callback`/`cancel_callback`/`note_pending_intent`、媒体按 kind 独立路由（`MediaRef` 结构化、模型媒体 kind 静态声明、
主模型原生不支持的 kind 交兜底模型旁路描述、连描述也没有则文本占位）、跨平台拉取（per-user
`/consent on|off`、平台线索候选、隔离后台任务、drift 后写画像、起点活跃/执行中可抢占）。

## 证据

| 项                       | 命令                                                  | 结果                                             |
| ------------------------ | ----------------------------------------------------- | ------------------------------------------------ |
| 单测                     | `uv run pytest -m "not contract and not integration"` | 489 passed                                       |
| 集成（真 PG 19／Qdrant） | `uv run pytest -m integration`                        | 7 passed（含迁移 0005 往返）                     |
| 契约（真 claude）        | `uv run pytest -m contract`                           | 22 passed（含 judge 逐条判定与显式 quote）       |
| 迁移 0005–0009 往返      | upgrade head → downgrade base                         | 通过                                             |
| 静态                     | `uv run ruff check .`                                 | 通过                                             |

## 已定行为

- offset 只加在周期触发的阈值上（`base + offset`），事件触发仍走级一满分直通。
- landed 减小 offset（更敢说，步长小），落空/烦增大 offset（更安静，步长大）——噪声坍缩是主风险。
- offset 夹在静态 `[floor, ceiling]`；无信号时按每小时 0.01 向零松弛，衰减按 drive 循环间隔
  连续折算。
- 结局只在主动尝试上产生：真人发言把最近未结尝试记 landed；主动发送短窗无人应答记 fell_flat。
  fell_flat 同时施加 −0.05 快态 delta，landed 同时全量重置重连冷却。
- hit-rate 纯函数消费 landed/fell_flat/annoyed；反思批量按 chat 聚合、单 chat 单次调用、
  最多 8 条教训；解析失败/模型失败保留 `reflected=false` 下轮重试并记 `reflection_error`。
- 漂移守卫是独立第二次调用（不承接反思推理链）：本批候选一次判断、逐条结局；提示词带安全基线、
  已知事实与来源，判冲突与编造两项；conflict/fabricated/判断异常都不落库；非 pass 结局带理由
  写 `drift_veto` 快照。offset 不送判，直接夹回 `[floor, ceiling]`。
- 委托工具 `delegate_task`/`cancel_delegate_task` 在 `delegator` 可用时注册；同 chat 重复请求
  回"还在弄"，取消是 asyncio 真中断（未启动的任务也落 cancelled）；失败也会送回一条说明。
- 贴纸：默认关闭；私聊任何人、群内监护人可开关；平台未声明 `sticker` 能力时拒绝开启且不写库。
  按 `chat_id+sticker_ref` 精确去重；识别与 judge 各一次独立调用，冲突/异常不落库并写
  `drift_veto` 留痕；
  `search_stickers`/`send_sticker` 只在开关打开时注册。
- 媒体：适配器把图片/语音/视频归一成 `MediaRef`（URL 或 base64）；逐 kind 路由——主模型支持的
  原生 content block，仅兜底模型支持的逐条走无工具旁路描述（计 multimodal 池），都不支持的用
  声明性文本占位；旁路失败退回占位，不中断整轮。
- 媒体 kind 声明走静态 config `DXKUMA_MODEL_MEDIA_KINDS` / `DXKUMA_MULTIMODAL_MODEL` /
  `DXKUMA_MULTIMODAL_MODEL_MEDIA_KINDS`，不做运行时探测。
- 跨平台：同意按 user 不做清库，`last_pulled_at` 撤回也保留；线索来自画像中的平台名/`@handle`；
  24 小时间隔；起点要求 `dispatcher` 不忙，执行中私聊新消息可中断（`PREEMPTIBLE=0` 可关）；
  每条产出整批过独立 judge（来源带抓取摘要），失败/冲突跳过并写 `drift_veto` 留痕；写 user scope confirmed 画像。
- 子智能体只带任务描述+原生读写/Bash 工具集、不带人设；结果截断 4000 字，经 callback 表由
  30 秒扫描器再入，忙 chat 顺延不丢；再入回合用全量上下文并把结果附在批次之后，由主模型按
  人设组织发送（子智能体不直接说话）。
- `/why` 只读最近一条快照：静默/通过渲染 trigger_path、得分/阈值/offset、情感态；outcome 渲染
  发出数与 addressed/skipped；群聊不发（私聊专属），无记录如实说明。
- `callback` 送达失败按次数退避重试（`DXKUMA_CALLBACK_MAX_ATTEMPTS`，默认 3），
  超限置 dead 并写 `callback_dead` 审计。
- 漂移否决/反思错误除 decisions 快照外已同步导出 audit；无独立的 drift_veto 表。
- 贴纸学习有并发闸（默认 2）与每分钟速率上限（默认 20，超额丢弃）；识别支持 URL 与 base64
  （data URI）并计 multimodal 池。
- 原生多模态可选契约 `tests/contract/test_contract_vision.py`：网关不支持视觉时 xfail；
  底物裁定为仅文本与图像，语音/视频恒走文本占位；描述兜底用
  `DXKUMA_MULTIMODAL_FALLBACKS` 有序链取第一个支持者。
- 委托成本池按任务计数并在发起前查上限（拒绝写 `delegate_over_budget` 审计），但不记 token。
- 委托任务持久化 `preemptible` 与运行态 id：重启后取消/抢占可回落到库里最新 running 行，
  启动恢复把遗留 running 统一标 `interrupted`。

## 未完成

- 反思冷却与灰度开关（当前固定间隔，无暂停/回放）。
- `delegate` 只记次数、不记 token 用量；子智能体按触发源抢占无优先级。
- hit-rate 尚未参与除逐次 offset 外的聚合裁决（如把 rate 直接折算为批量步长）。
- 跨平台拉取未接主模型轮内决策（当前由 drive 循环直接起任务）；无工具港，抓取靠子智能体
  Bash/WebFetch；无关卡/频控上限，无 persona_id 维度；失败不重试。
- 反思写 profile 一律 chat scope，未按发言人归属。
- 真实视觉仅靠可选契约，本机网关可能 xfail。
- 真实 QQ 冒烟。

## 复核（2026-12-08）

- 本节旧“其余能力尚未开始”已过期；漂移守护、委托、跨平台、贴纸、多模态、`/why` 均已交付，
  上面已按现状重排“已定行为/未完成”。
- 当前证据：单测 264 passed、集成 7 passed、契约 15 passed（1 skip、1 xfail）；
  `ruff check`、`ruff format --check`、`ty check .` 全绿。
- 仍开放：reflection 冷却/灰度、skill 向量合并、delegate token 计量与优先级、hit-rate 聚合、
  跨平台轮内决策与频控、profile 归属、真实 QQ。
- 2026-12-08 补技能消费侧：`inject_skills` 两级披露（候选列表/全文，超限转文件或截断）、
  `register_callback`/`cancel_callback`/`note_pending_intent` 工具；技能检索仍是 PG `ILIKE`，
  Qdrant 向量合并继续开放。

## 复核（2026-12-09，技能向量查重合并）

- 反思 skill 写入改走 `SkillWriter`：候选名+正文 embedding，第三向量 collection 取 top-1，
  cosine ≥ `DXKUMA_SKILL_SIMILARITY_THRESHOLD`（默认 0.85）即机械融合进原条目（子串不重复追加），
  否则新建；写后重建该条索引。embedder/向量库失败均退回按名 upsert，不阻断反思。
- 启动时反思循环先 `backfill_skills()` 给既有技能补索引；collection 名
  `DXKUMA_SKILL_COLLECTION`（默认 `skill`），Qdrant/sqlite-vec 均建第三表。
- PG 仍是技能唯一真相源；向量作写时查重索引，`inject_skills` query 同样向量检索，
  embedder/向量库失败或空结果退回 `ILIKE` 并标注离线。
- 启动时反思循环对齐技能索引：`audit` 比对 PG id 与向量 id，删陈旧点、补缺失项；
  不整表重嵌。覆盖：`tests/test_skill_dedup.py::test_rebuild_removes_stale_and_fills_missing`。
- 其余覆盖：`tests/test_skill_dedup.py`（新建/近义融合/幂等/远义新建/失败回退/环接线/
  向量候选与字面回退）。
