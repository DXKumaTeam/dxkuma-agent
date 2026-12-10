# ADR-0012 自发消息控制与输出工具化：send/recall/edit 工具 + core 句柄 + send-state 路由

> **移植自**旧规格 `docs/adr/0012-self-message-control-and-tool-driven-output.md`（2026-12-05）。
> **定性**：改形（语义按下方底物差异改写；代码全部重写）。
> **底物**：Claude Agent SDK 回合、nonebot＋alconna/uninfo/all4one、无通道/CLI/常驻会话。

## 背景

需求：让智能体对**自己发出的消息**有控制力——修改 / 撤回。研究底稿 §A-3「口误/补充/更正」(P3) 曾提
`<correction>` 表达、并标注"自撤重发默认关闭 + QQ 风控风险"，但未成一等能力。本 ADR 把它升格为一等能力，
并在 grill 中**由用户提议把"发送"本身也工具化**，从而重塑输出模型。

关键平台事实：QQ/OneBot v11 是**离散消息平台**（无逐字流式 UX），**只有 `delete_msg`、无 `edit_msg`**，
撤回有 **2 分钟窗口 + 频率风控**；TG/Discord 有原生编辑。既有 `caps.recall`（ADR-0004）指**撤回联动**
（感知他人撤回、联动上下文，属 ingress），**不是**智能体撤自己消息（egress 动作）——术语必须拆。

## 决策

### 1. 两 regime，分层

- **pre-send**（还在 Outbox、未发出）：改写/丢弃未发段。**纯 core、无平台调用、总是可用、零风控**。
- **post-send**（已发到平台）：撤回（`delete_msg`）/ 编辑。**能力门控 + 句柄↔message_id 日志 + 速率预算 + 平台窗口**约束。
- 术语拆清：`recall`（撤回联动，ingress，既有）vs 新增 **`self_recall` / `edit`**（egress 动作，本 ADR）。

### 2. 触发：前台输出路径内，含窗口内跨轮

控制意图只在**生成输出的前台轮次**产生（含 drive-tick 主动轮，其生成本身即 mini 回复轮）：改当轮 outbox 段、
或撤/改**近期已发**消息（限当前会话 + 平台撤回窗口，允许"下一轮才反应过来撤上一轮"）。
**反思/后台绝不驱动回溯撤回**——反思若判"不该说"，写**教训**（下次别说），不回头撤（QQ 窗口已过 + 违红线1 前台至高优先级）。

### 3. 输出工具化：send 也是工具，返回 core 句柄（用户提议，取代流式输出模型）

**发送不再是"流式吐字→core 分段→outbox 自发"，而是模型显式调 `send_message` 工具。**

- `send_message(content) → handle`：**立即返回 core 句柄**（如 `m7`），core **异步**把 `句柄→平台 message_id` 核对回填。
  同步可寻址、免 block、保 outbox 节奏。
- `content` **单一多态**：text（内含 `@` 等 **inline 括号**，core 仍解析）/ sticker ref / voice ref，各返回一个句柄；
  任何已发内容（含贴纸/语音）都能被 `self_recall`/`edit` 按句柄引用。**ADR-0003 括号协议收缩为仅管 inline 元素**。
- **"一句一条"** = 模型在**一轮 assistant 消息里批量发多个 `send_message` 调用**，core 按打字节奏顺序执行、一次回全部句柄
  （单 round-trip）；只有"发完要 reactive 撤/改"才进第二轮。
- **打字节奏移入 send 工具**（base + 每字符×段长 + 抖动 + "正在输入"能力门控）；**Outbox 降为 send 工具背后的节奏/持久化层**。
- `send_message` **不计入 `run_limit`**（否则一条多段回复即撞穿前台硬刹车）；`run_limit` 只数真·推理工具迭代。

### 4. 寻址与 send-state 统一路由（消解"注入句柄"方案）

句柄即寻址——来源是 send 工具返回，无需 core 另建注入通道。`self_recall(handle)` / `edit(handle, new)` 由 core
**按目标 send-state 自动路由**：

- 句柄仍在 **outbox（未发）** → 直接丢弃/改写，**零平台调用、零风控**；
- 句柄**已发**（有回填 message_id）→ `delete_msg` / 原生 edit，**能力门控**；
- 天然兜住"决定与执行之间刚好发出去"的竞态（同一句柄，状态变了路由自动切）。

### 5. 编辑降级：recall+resend（core 单一路径）

`caps.edit=true`（TG 等）→ 真·原地编辑；`caps.edit=false`（OB11）→ core 降级为 **撤回旧 + 重发新**（窗口+预算内，
新消息句柄回填）。**"更正消息"不是特殊机制** = 模型改用普通 `send_message` 发纠正文本（更想那样、或 recall 已过窗口/超预算时）。
研究 §A-3 的 `<correction>` 表达被**普通发送吸收**，废弃。QQ 上"对方撤回了一条消息"是正常真人行为，不破坏拟人。

### 6. 治理：默认 ON + 速率预算兜底

- **默认 ON**，**不走渐进解锁晚放**（用户取向：信任硬约束 + 速率预算足够）。**取代 §A-3"自撤重发默认关闭"**。
- **硬约束（结构不变量）**：只针对 **智能体自己的、窗口内**消息；句柄必须解析，否则工具失败**不动**
  （**fail-closed：误撤比不撤更糟**）；**每条消息 `self_recall≤1`、`edit≤N`**（反 edit↔recall↔resend 死循环，接智能体死循环熔断精神）。
- **速率预算**（主兜底）：per-chat 撤回/编辑动作速率上限，尊重 QQ 撤回频控；超预算该能力降级（工具返回 rate-limited，
  模型不带 recall 继续）。此为**动作速率**预算，区别于 ADR-0010 的 LLM token 预算。
- 每次 `self_recall`/`edit` 记**决策快照**（接 `/why`，ADR-0010）。**不接情感态**（YAGNI，模型判断足够，可后加）。

### 7. 基础设施（既定后果）

- **已发日志（Sent Log）**：`句柄 ↔ 平台 message_id / content / chat / time / send-state`，storage port。
  同源治旧 `send_record 时序竞态`（旁路动作统一走此账本）。
- **能力 port 扩项**：`probe()` 增 `self_recall` / `edit`（与 `recall`=联动 拆开）；core 拥降级（无 self_recall→撤回不可用但发送/编辑-as-resend 视情况；无 edit→recall+resend）。
- **后处理 port**：send 原语须把**平台 message_id 回传** core 供句柄核对；send 失败下一轮回灌上下文（`m7 发送失败`）供模型知情。

## 拒绝了

- **括号控制标签**（`{{recall:ref}}`，我的初始推荐）：贴 ADR-0003、流式自然、不吃 run_limit；但用户取 agentic 工具，
  且工具化发送后句柄由 send 返回更统一——故改工具。
- **同步返回原始 message_id**：最贴"id 直接返回"，但平台 id 只有实际发出才有，同步返回逼 send 工具 **block 等发出**
  或**绕过 outbox 节奏**——与打字节奏/持久化解耦冲突。故返回 core 句柄 + 异步核对。
- **发送仍走 core 流式、只回灌 id**：保 ADR-0002/0003 流式/节奏/成本、recall 偏跨轮；但不统一 agentic，用户取全面工具化。
- **注入合成句柄到上下文**（Q4-A）：可行，但工具化发送后句柄源即 send 返回，注入通道多余。
- **后台/反思驱动回溯撤回**：QQ 2min 窗口基本已过、违红线1、scope creep；反思改写教训。
- **编辑降级为"仅追加更正、不动原消息"**：省 recall 风控，但错的原消息一直留着，非真编辑语义。
- **默认 OFF + 晚解锁 / 需 admin 显开**：更保守，契合 A-3；但用户判硬约束+速率预算足够，取默认 ON 更快见真人感。
- **情感态调制纠正倾向**：可做（ADR-0005 中央调节器），但增耦合，YAGNI。

## 取代 / 扩展

- **ADR-0002**：运行时 loop 的"流式解析→分段推 Outbox→自发"**被工具驱动发送取代**（send/recall/edit 进工具循环，
  send 排除于 run_limit）。Outbox 降为节奏/持久化层。
- **ADR-0003**：括号协议**收缩为仅 inline 元素**（@）；整条 text/sticker/voice 经多态 `send_message`；流式增量分段/分句
  语义由"模型多次 send 调用 + core 节奏"承接。
- **ADR-0004**：能力集增 `self_recall` / `edit`，与 `recall`（联动）拆开。
- **研究 §A-3**：升格为一等能力；`<correction>` 表达废弃（被普通发送吸收）；"默认关闭"改为默认 ON + 速率预算。

## 备注（权衡，诚实记录）

工具化发送的代价：失掉 token 级流式 → **time-to-first-message** 由"边生成边发"退化为"批量 send 前先composed"；
多段回复的顺序 reactive 场景有 round-trip 税（成本治理下"前台回复优先保"仍适用）。在 QQ（离散消息、本无逐字流式、
且有打字延迟）上此代价基本可接受；换来统一 agentic 输出 + 句柄寻址 + 自发消息控制。非离散/需强流式的平台若接入，需重估。

## 更新（2026-07-06 system.md 迁移 grill，见 ADR-0022）

审查旧实现仓库的 `system.md` 时发现："多话题时仅回应最感兴趣一点"这条 persona 层限制，用户确认
其历史成因是**成本 + 刷屏顾虑**（旧单消息输出模型下的工程限制），不是人设特质。但重新核对本 ADR 第3
节发现：`send_message` **排除于 `run_limit`** 是刻意设计（服务"一轮批量多发"），这意味着"单轮到底能发
几条"目前**只受 persona 文字软引导约束，没有任何结构性硬上限**——ADR-0010 的成本熔断按天/月计，管不住
单轮失控；`run_limit` 又明确不数 `send_message`。这是本 ADR 原文的一个真实空白，非新增顾虑，本次一并
补上：

- **新增静态硬顶 `MAX_SENDS_PER_TURN`**（归 [ADR-0011](0011-technology-selection.md) 阈值三层分类的
  静态 config 层，与 `MAX_KNOWLEDGE_PER_TURN` 同类模式：软判断 + 硬 config 兜底）：单轮 `send_message`
  调用次数的结构性上限，独立于 `run_limit`（`run_limit` 排除 `send_message` 是不占推理工具份额，不
  代表不设限）。正常情况下应远低于此顶，persona 层"挑最感兴趣的一点"之类的软引导继续保留、继续引导
  模型在顶以下自然收敛；硬顶只是防失控的最后一道线。
- **长度控制的作用域 = 每次 `send_message` 调用**，不是整轮汇总：每条消息各自保持简短、独立压缩，
  不要求模型在多条之间做"整轮预算分配"的心算。`MAX_SENDS_PER_TURN`（管条数）与单条长度（persona/平台风格自定，core 不做限制或校验）是两个正交旋钮，各自独立生效，乘积天然构成整轮输出量的软上限。
- 具体数字（`MAX_SENDS_PER_TURN` 取值）按 ADR-0011 惯例推迟到真实 QQ 场景数据标定，保守默认起步。

## 更新（2026-07-09，扩展平台读写 + 即刻追问）：`send_message` 新增 `quote_message_id`/`expects_reply`

同一批"扩展平台读写"（[ADR-0004](0004-capability-abstraction.md) 更新节）与"即刻追问"
（[ADR-0025](0025-immediate-follow-up.md)）grill 各给 `send_message` 加了一个可选参数，延续本 ADR
"模型显式声明意图、core 只管执行"的一贯模式，不新起协议：

- **`quote_message_id`**（可选）：引用既有 `message_id` 发消息，能力门控 `quote`，无该能力退化为
  不带引用的普通发送。
- **`expects_reply`**（可选，布尔）：模型显式声明"这条在等回应"，供即刻追问判定短窗口未回应是否
  值得追问；拒绝用文本启发式（问号结尾等）推断，模型自己标记更准确。

`send_message` 当前完整签名：`send_message(content, quote_message_id?, expects_reply?) → handle`。

## 更新（2026-07-30，issue #95 实现期）：§7"send 失败回灌"落地，附三条边界

§7「基础设施（既定后果）」那句"send 失败下一轮回灌上下文（`m7 发送失败`）供模型知情"
**此前完全没有实现**：`_send_pending` 是裸调用，`runtime_loop.py` 全文只有两处 `except`
且都是 `PoolExhausted`、都不在发送路径。而后果比本 ADR 描述的更重——`_append_delta` 在
`_flush` **之后**才跑，所以一次平台侧失败会让这一轮对话在智能体的记忆里**彻底不存在**
（既不知道发失败，也不记得说过什么）。QQ 的禁言/风控/频控让这条路径是常态而非异常。
[ADR-0013](0013-crash-recovery-and-side-effect-contract.md) 不覆盖它：那份管进程崩溃，
不管"平台 API 返回错误但进程活着"。

落地为三层，其中**第二层比本 ADR 原文要求的更强**：

1. **单条发送失败不中断整个 flush 序列**：各自 try，只 `continue`，同批其余消息照常发。
2. **对话内容无条件进 Delta 缓冲**，用 `run()` 的 `try/finally` 保证——不只是发送路径。
   `_run_tool_loop` 里还有若干裸的平台调用（`recall` ×2 / `edit` / `like_profile`
   ——`poke_send`/`reaction_send` 已随 ADR-0030 删除，见 issue #104），它们跑在
   `_flush` **之前**，抛出来后果一样。
   `finally` 不吞异常，原异常照常上抛。**那几处仍然是裸的**：把它们各自的异常翻译成
   工具结果涉及"模型该看到什么"，是独立决定；而"用户说了什么不能丢"跟失败发生在哪儿无关。
3. **待告知记录 + context 多一段**，措辞照本 ADR 原文的 `m7 发送失败` 形状。

### 三条边界（都踩过一次才定下来）

- **失败的句柄不进 Sent Log**，另立 `SendFailureRecord` + `DXKUMA_SEND_FAILURES` 表。
  失败的句柄没有 `message_id`，混进已发日志会让 `self_recall`/`edit` 去撤/改一条根本
  不存在的平台消息；不写反而让那两个工具自然回 `handle not found`——对一个从没发出去的
  句柄那正是正确答案。另外这是一次性通知，混进永久账本还得再加个"已告知"标志位。
- **读与清分两步**（`list_send_failures` + `clear_send_failures`），模型真看过
  （context 已进过一次 `complete()`）才清。合成"取完即消"的窗口大得多：反应式那条路是
  可被下一条消息 `cancel()` 掉的裸 task，先清后跑就等于通知被静默吃掉。
- **积压有上限、措辞不说"上一轮"**。消费方只有反应式入口（事件驱动那几条不消费，免得
  一次"它自己想说话"就把告知机会用掉），于是"对方把机器人拉黑了"这种 chat 会一直攒不消
  ——所以有条数上限；也因此这些失败可能来自若干次周期触发之前，写"上一轮"是在陈述一件
  核实不了的事。

### 仍然欠着的一条

**决策快照不含"发送失败"这个事实**：整批发失败时 `sends=0` 且
`skipped_message_ids=整批`，与"模型选择沉默"不可区分，于是 `/why` 会答成"它选择没理你"。
加字段要改三处 + 两个行映射（见 `gating.GateEvaluation` 的提示），属
[ADR-0010](0010-operations.md) 决策快照那条线，留给后续 ticket。

> **2026-12-10 落地**：outcome 快照新增 `send_failed` 计数（`RoundTransaction.failed`），
> `/why` 把"整批发失败"与模型选择沉默分开表述。

## 更新（2026-08-12，issue #115）：撤回窗口/速率预算落地，quote_message_id 顺带吸收

§6"硬约束"与"速率预算（主兜底）"这两条此前只是**决策文字，代码没有真正兑现**：
`SentLogEntry` 没有时间字段，`self_recall`/`edit` 对"是否在平台撤回窗口内"这句话
无从判定；速率预算模块整个不存在。issue #102 已经落地的只是"chat 归属"那半句
硬约束（`entry.chat_id != chat_id` 检查），窗口那半句、以及整条速率预算，都是空转
到本次才补上：

- **§7"已发日志" `time` 字段落地**：`SentLogEntry.sent_at: datetime | None`，
  唯一写入点 `RuntimeLoop._flush()` 真实发送时盖章。**可空**——本仓不随包分发
  alembic 迁移，存量行没有值可回填；`None` 显式定义为"视同已超窗口"（fail-closed，
  同"误撤比不撤更糟"），不是"待标定的默认值"，这个状态本身随时间自愈。
- **§6 平台撤回窗口硬约束落地**：新增 `platform_recall_window_seconds` 配置
  （默认 120 秒，OneBot v11 撤回时限本身的取值，不是保守占位），`self_recall`/
  `edit` 在能力位分叉**之前**（同 issue #102 归属闸的闸位）先查窗口，过期一律
  fail-closed 拒绝、不产生任何平台调用。
- **§6 速率预算落地**：新增独立模块 `action_rate_budget.py`——形状仿
  `gating.SilenceBudgetState` 令牌桶先例但不复用（服务的是不同决策：一个管"要不
  要开口"，这个管"撤回/编辑动作能不能被平台接受"）。`self_recall`/`edit` **合计**
  消费同一个 per-chat 令牌桶，降级为 recall+resend 时的 `egress.recall` 也走这
  同一个桶，不是两个独立预算。
- **quote_message_id 跨 chat 引用校验顺带吸收**：`send_message` 的
  `quote_message_id` 是模型直给的平台 id，不经 Sent Log，唯一能核实"这条属于
  本会话"的依据是本次触发**自带**的真实来信批次——`run()` 传入当批
  `message_id` 集合，`run_light()`/事件驱动路径（回调/环境信号/即刻追问）没有
  真实来信可核对，一律按"不属于"处理。不属于就丢，降级为不带引用的普通发送，
  同能力位为假时的既有降级模式，不是错误。

## 更新（2026-08-17，issue #101 文档批）：`self_recall`/`edit` 记决策快照——留痕

「决策 → 6. 治理」节"每次 `self_recall`/`edit` 记决策快照（接 `/why`）"这条截至本次
核实（2026-08-17）**尚未实现**。这是治理四件套里唯一可以缓的一条：它是可观测性而非
护栏，缺了不产生错误行为，只是 `/why` 答不出"它刚才为什么把那条撤了"。`/why` 刚在
issue #83 落地，还没有任何真实用户问过这个问题；改动面也不小——现有 `DecisionSnapshot`
按"一轮触发"建模，撤/改是轮内动作，塞进去要动数据形状或另开一张表。留痕：别让后来者
按"`/why` 已覆盖自撤回"去援引。若上面已落地的其余治理项（速率预算/撤回窗口/quote 校验）
做完仍有观测需求，再单独评估。

> **2026-12-10 复核**：已落地——`self_recall`/`edit` 工具内各写 `decision()` 快照（含 mode），
> `/why` 可读，见 [gaps.md](../gaps.md)。

## 更新（2026-08-20，issue #163）：`MAX_SENDS_PER_TURN` 新增第三个消费方

`send_message`（`_handle_send_message`）与 `edit` 无原生能力时的降级路径（`_handle_edit`，
撤回+重发）本就共用同一个 `state.accepted_sends`/`_max_sends_per_turn` 预算——预算是 turn
级别的，不分工具。`inject_skills` 全文级的文件降级路径（`_handle_inject_skills`，见
[ADR-0004 本轮更新](0004-capability-abstraction.md)）新增为第三个消费方，不各自另开一份。
`inject_skills` 触发的文件发送因此真正流经既有的
`_PendingSend`/`_flush` 管线，跟一次普通 `send_message` 地位相同；预算耗尽时不
报错，退回既有的截断+提示降级路径（`inject_skills` 是信息检索工具，有截断内容
可给，不照搬 `edit` 降级那种"没有等价兜底内容"下的硬错误）。

## 底物差异（本仓）

- `reply`/`send`、`self_recall`、`edit`、`like_profile` 全变进程内 MCP 工具；句柄与 sent log 留在 harness。
- Outbox 与流式分句作废；打字节奏在发送工具内，每回合发送硬顶与速率预算保留。
- fail-closed（句柄不解析不动）、撤回窗口、edit→recall+resend 降级不变；允许同轮并行多次工具调用。

## 更新（2026-12-08，本仓实现）：post-send 自控与速率预算

本仓以同步 `reply` 落地 ADR 的工具化输出切片：

- `reply` 返回 core `handle`（sent 日志主键）与平台 `message_id`；新增 `self_recall(handle)`、
  `edit(handle, text)`、`like_profile(user_id)` 工具。
- 句柄经 sent 日志按会话校验；只对智能体自己的消息、撤回窗口内生效，`self_recall` 每消息一次，
  `edit` 有每消息上限；另有 per-chat 分钟级动作预算（`DXKUMA_SELF_RECALL_PER_MINUTE` /
  `DXKUMA_EDIT_PER_MINUTE`），超限返回 rate-limited。
- 无原生编辑能力时 `edit` 走撤回+重发并返回新句柄；失败如实回灌。动作写 `decision` 快照与审计。
- **底物差异**：`reply` 同步等发送完成，故 pre-send outbox 改写退化为“发送成功后的 post-send
  撤回/重发”；句柄在失败时释放，不进入 pre-send 路由。handle 仅在本轮工具结果里可见，跨轮撤回
  需模型保留句柄。

## 落点

- 模块：`tools/{send,self_recall,edit,like}.py`, `memory/sent_log.py`
- 测试：`tests/tools/test_send.py`, `tests/memory/test_sent_log.py`
- 迁移门：1
