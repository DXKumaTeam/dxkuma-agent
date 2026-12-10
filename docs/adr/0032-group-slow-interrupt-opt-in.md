# ADR-0032 群内慢中断：能量窗口式插句嘴，opt-in 分层隐私

> **移植自**旧规格 `docs/adr/0032-group-slow-interrupt-opt-in.md`（2026-12-05）。
> **定性**：保留（语义按下方底物差异改写；代码全部重写）。
> **底物**：Claude Agent SDK 回合、nonebot＋alconna/uninfo/all4one、无通道/CLI/常驻会话。

## 背景

issue #37 AC7 当初设想"慢中断"：被交互后一段时间窗内，对非 @ 消息按时间衰减概率接话，建模为
情感态短时高 energy 窗口的自然结果。但该票只交付了纯函数 `slow_interrupt_energy_boost`
（`gating.py`），显式不新增监听群内非 @ 消息的入口——模块文档原话："接入这类消息是新增消息接收面/
成本面的独立决定，留给会真正消费它的后续 ticket 按需评估"。此后全仓零调用方。

> **2026-12-10 二轮复核**：重建后文件为 `gating/pipeline.py`，模块文档已重写，所引原话不在；
> 消费方已按本 ADR 接上（见文末）。

issue #108 grill Q5 核实现状：旧实现完全不接收群内非 @ 消息（唯一反应式入口
`on_message(rule=to_me())`），Drive Tick 也显式跳过所有群聊
（`entry_drive_tick.py` `if not is_private_chat_id(key): continue`）。用户在该轮明确选择
"拆成独立 PRD，本轮不定方向"（issue #155 追踪票），理由是这个决定的下游太多（成本、隐私、消息量、
后续 linger/群聊 drive tick 都压在它上面），不适合在批量 grill 票里顺带定掉。

本 ADR 是 issue #155 独立 grill 会话的产出，正式给 `slow_interrupt_energy_boost` 接上消费方。

## 决策

**顶层姿态：有选择性接收（per-chat opt-in），范围限定为"插句嘴"**

只做 event 驱动的"插句嘴"（收到非 @ 消息时评估要不要接话），不做 periodic 驱动的"冷场接话"，
不建群聊 Drive Tick。理由：冷场接话本质只需要"多久没人说话"这类无内容信号，跟插句嘴"必须读内容
才能判断该不该接"对内容的依赖程度完全不同——先做语义上更需要读内容的插句嘴，把冷场接话留给
真有需要时再单独评估，不在本轮一次性补齐。

**两层隐私姿态（复刻 ADR-0014 tier-1/tier-2 分层哲学）**

- **活跃度信号恒开**：非 @ 消息到达这件事本身（不读内容，只算速率/热闹度）在所有群常态喂进
  情感态 EMA（ADR-0005），不受 opt-in 限制——tier-1 氛围恒感的适用范围从"仅 `EnvironmentSignal`
  （同群其它插件/命令产出）"扩展到"普通群聊非 @ 消息本身的到达信号"（详见 ADR-0014 本轮更新节）。
- **插句嘴（读内容判断是否接话）才需要 opt-in**：这是真正有隐私分量的功能——全群成员的发言都会
  被读取评估（无论最终是否接话），不能常开。

**触发机制：能量窗口模式，正式接线 `slow_interrupt_energy_boost`**

bot 被 @/回复后进入短暂高 energy 窗口（复用 issue #37 交付的纯函数签名：
`peak_boost * recency_decay(seconds_since_interaction, half_life_seconds)`）。窗口内的非 @
消息才评估两级门控（ADR-0029 统一管线，`trigger_kind="event"`，天然满分直通级一，走既有级二
主模型判定）；窗口外零成本、零内容读取。boost 数值叠加到情感态 energy 轴，走既有
`gate_threshold_base`——不是独立于门控之外的判定分支（issue #37 AC7 原文约束）。

bot 自己在窗口内接话也算一次"交互"，会续期窗口——能形成一小段持续互动，而不是接一句就消失；
依赖衰减曲线本身（`peak_boost`/`half_life_seconds`）自然收敛，不额外加"整窗口最多接 N 次"的
人工节流。

**opt-in 同意机制：新建独立的"群管理员"回调，不复用 `IsAdmin`**

新增一个与 `admin.IsAdmin` 无关的独立回调，语义明确限定为"这个人在这个群里是不是（平台原生）
管理员/群主"（类似 `nonebot-plugin-uninfo` 的 `ADMIN()`），不与现有八条管理命令
（`/setmodel`/`/settool`/`/setsticker`/`/reloadprompt`/`/diagnose`/`/cost`/`/why`/`/why_query`）
共用的 `_admin_gate`/`ports.is_admin` 混用。

理由：`IsAdmin` 是全仓统一的单一鉴权语义（"能不能管这个机器人"），可以选择实现成"只有
部署者"——直接复用会让这个本该"群主管自己的群"的场景被连累成"只有部署者能开"，违背 opt-in
想要的"代表全群做决定"的意图。具体命名/签名（Protocol 形状、`Ports` 字段名）留给实现票；
不提供这个能力时，opt-in 功能整体不可用（同 `set_model`/`set_sticker` 的能力门控先例：
如实说明不支持，不假装生效）。

**未接话内容的隐私处理：过后即焚**

能量窗口内被评估但没有触发接话的非 @ 消息，内容只用于当次评估，不写入任何 RecallEvent/长期
存储（同 ADR-0014 tier-2 原始信号"易逝不入库"先例）。被接话的那条消息不需要单独设计——一旦
决定接话，走正常对话记忆路径（send + 他人回复自然沉淀），跟其余触发源一致。

**沉默窗口（发送前礼让延迟）：天然复用，不需要额外设计**

`SilenceWindow`（`silence_window.py`）是决定要发之后、真正 flush 前的通用可撤销延迟，不区分
调用来源（按 chat_id 粒度，不关心私聊/群聊/`trigger_kind`）。插句嘴一旦决定要发消息，自然复用
同一套逻辑，不属于本 ADR 的设计范围。

**留给实现票自定的**：上下文构造的具体路径（轻量滑窗 vs 完整 `_full_frozen_snapshot` 召回）、
能量曲线具体参数值、群管理员能力的具体命名/签名、门控接线细节。

## 拒绝了

- **全量接收（不设 opt-in）**：所有群所有非 @ 消息都进反应链路评估。功能最完整，但隐私/成本面
  最大——群成员没有同意的情况下 bot 就开始 judge 要不要插嘴，容易变成骚扰体验。
- **只做无内容信号（不读文本判断要不要接话）**：仿 ADR-0014 tier-1，只统计消息速率/热闹度调整
  情感态。成本和隐私最小，但解决不了票面提出的"插句嘴"核心场景——不知道聊了什么没法判断该不该
  接、该说啥。
- **暂不做，维持现状**：会让 issue #37 当初的设计投入（`slow_interrupt_energy_boost`）继续悬空，
  且用户在 issue #108 grill 时特地把这条从"作废"里保出来、拆成独立 PRD，说明这是真需求，不是
  要否决。
- **持续评估模式（不设能量窗口，opt-in 的群里所有非 @ 消息不分窗口与否都过一次评估）**：能覆盖
  "没人 @ 过 bot 也主动看气氛接话"的场景，但成本和隐私面都更大，且与
  `slow_interrupt_energy_boost` 的"短暂窗口"设计意图不完全匹配。
- **两者都做（插句嘴+冷场接话一次性补齐）**：范围最大，但设计和实现量也最大，不符合先做语义上
  更必要的插句嘴、按需再评估冷场接话的取舍。
- **opt-in 开关复用现有 `IsAdmin`**：见上"opt-in 同意机制"节的理由，会被 `IsAdmin` 的
  通用实现连累。
- **未接话内容全部/轻量摘要留痕**：曾讨论"留下轻量痕迹（不存原文，只存热闹度信号）"，但这条已
  被"活跃度信号恒开、不受 opt-in 限制"这个更早、更泛化的机制覆盖——未接话内容本身不需要额外
  留痕，活跃度这个维度已经在更前一步（消息到达本身）就被常态化处理了。

## 取代 / 关系

- **更新** [ADR-0029](0029-unified-trigger-pipeline.md)：新增一个事件触发源——能量窗口内的
  群内非 @ 消息（"插句嘴"），`trigger_kind` 仍是 `"event"`，不新增 `TriggerKind` 取值，走既有
  两级门控。
- **更新** [ADR-0014](0014-environmental-awareness.md)：tier-1 氛围恒感的适用范围从"仅
  `EnvironmentSignal`（同群其它插件/命令产出）"扩展到"普通群聊非 @ 消息本身的到达信号"，仍是
  同一套"无内容、常开、喂情感态 EMA"模式。
- **接线** issue #37 AC7 交付的 `slow_interrupt_energy_boost`（`gating.py`）：本 ADR 是它此前
  "留给后续 ticket 按需评估"那句话所指的后续 ticket，正式给它接上消费方（此前全仓零调用方）。
- **复用** ADR-0010 运营面 `IsAdmin`/`_admin_gate` 的 Protocol/可选 port 字段设计惯例（新回调
  形状照抄，但判断结果不共用）。
- **不与** issue #133（群聊追问结局接入反思闭环）合并：#133 是 event-driven 的"bot 自己发消息
  后的追问检查"（`expects_reply` 消息短窗口未回应才触发），与本 ADR"主动旁观群消息、决定要不要
  先开口"是不相关的机制，边界见 issue #155 票面原文。

## 更新（2026-08-19，issue #159 实现期）：四项"留给实现票自定"已定案，回填

issue #159（PR #168，已合并入 main）落地时对本文件"留给实现票自定的"四项做出以下决定：

- **群管理员能力**：`admin.py` 新增 `IsGroupAdmin = Callable[[str, str], Awaitable[bool]]`，
  `Ports.is_group_admin: IsGroupAdmin | None = None`——与 `IsAdmin` 同形状但独立字段，
  未接线时 opt-in 命令如实说明不支持。管理命令 `/setslowinterrupt` 经独立的 `_group_admin_gate`
  校验（`entry_admin.py`），不经 `_admin_gate`/`ports.is_admin`。
- **能量曲线参数值**：静态 config `DXKUMA_SLOW_INTERRUPT_PEAK_BOOST`（默认 0.1）、
  `DXKUMA_SLOW_INTERRUPT_HALF_LIFE_SECONDS`（默认 60.0）、`DXKUMA_SLOW_INTERRUPT_WINDOW_SECONDS`
  （默认 120.0），按 ADR-0011 阈值三层分类惯例声明。
- **上下文构造路径 / 门控接线细节**：留给实现票自定的部分按 `trigger_kind="event"` 接入既有
  两级门控，未引入新的裁决分支——与本文件决策节"不是独立于门控之外的判定分支"一致。

本节只回填实现期定案，不改变本文件任何决策本身。

## 更新（2026-08-21，全ADR设计合理性对抗审查）：burst无节流 + 与@提问共享预算无区分，如实记录

经独立agent对抗式反驳后确认两处问题成立：

- **burst 未节流**：决策节声称插句嘴发生频率"依赖衰减曲线本身自然收敛"，据此不加"整窗口最多
  接N次"的人工节流。但按 [ADR-0029](0029-unified-trigger-pipeline.md) 事件触发满分直通规则
  （`trigger_kind="event"` 时级一分数直接顶格），短时间内密集触发不受衰减曲线之外的任何限制。
- **与@提问共享预算无区分**：插句嘴接入既有两级门控 + 沉默预算，未新开成本池——于是 opt-in
  群里纯属可选、氛围性的主动搭讪，跟同一 chat_id 里"被直接 @ 提问、理应必答"的严肃诉求共享
  同一个沉默预算令牌桶，budget_capacity/refill_rate/cost 完全不按触发源区分。

**处置：与 [ADR-0024](0024-learned-stickers.md) 贴纸学习的同类问题一并排期，给这类氛围性触发源
统一加阶性节流/优先级机制，追踪于 [issue #180](https://code.srcz.one/ProjectKuma/arise/issues/180)。**

## 更新（2026-12-08）：burst 节流与预算分池落地

`DXKUMA_SLOW_INTERRUPT_MAX_PER_WINDOW`（默认 3，0＝不限）按 chat 记录当前能量窗内已放行次数，
超限的消息直接不触发。

沉默预算同步拆池：`slow_interrupt` 路径不再消费与 @ 提问共用的默认池，改用自己的
`interrupt` 池（`DXKUMA_SLOW_INTERRUPT_BUDGET_CAPACITY` 默认 2、
`DXKUMA_SLOW_INTERRUPT_BUDGET_REFILL_PER_SECOND` 默认 1/1800，即约 30 分钟回 1 枚）。
两池在 `silence_budget` 行内以独立列互不影响，NULL 视为满格；默认池列首次由插句嘴建行时也保持
NULL，不会因此被清零。linger 到点也复用 `TriggerPath.SLOW_INTERRUPT`，同样只动 `interrupt` 池。
tier-2 环境信号（`ENVIRONMENT_SIGNAL`）同池，见 ADR-0029 同日更新。issue #180 至此关闭。

## 底物差异（本仓）

- per-chat opt-in、能量窗、tier-1 恒开、群管理员判定、过后即焚不变。
- 窗口由调度器维护，接话续期。

## 落点

- 模块：`presence/slow_interrupt.py`
- 测试：`tests/presence/test_slow_interrupt.py`
- 迁移门：4
