# ADR-0004 平台能力抽象：能力 port + core 拥降级策略

> **移植自** arise `docs/adr/0004-capability-abstraction.md`（2026-12-05）。
> **定性**：改形（语义按下方底物差异改写；代码全部重写）。
> **底物**：Claude Agent SDK 回合、nonebot＋alconna/uninfo/all4one、无 channel/CLI/常驻会话。


## 背景

旧 ADR 全默认 OneBot v11。独立发布面对 OneBot v11/v12、QQ 频道、Satori、Telegram 等多适配器。
UniMessage（alconna）已抽象跨平台**消息渲染与发送**；缺口在**非消息能力**——输入态、戳一戳、撤回联动、
at_all、贴纸、语音——各适配器有无与语义差异巨大。这是独立发布最硬门槛之一（研究头号遗漏）。

## 决策

**能力 port + core 拥降级策略**：core 定义抽象能力集，host 经 `probe() → {typing, poke, recall, at_all,
sticker, voice, ...}` 声明支持哪些并提供原语执行；core 按能力门控优雅降级：

```
if caps.typing: send_typing() else: skip
if caps.voice:  render_voice() else: fallback_text()
if caps.recall: enable_recall_linkage() else: disable   # 撤回联动影响上下文，故降级逻辑归 core
if not caps.sticker: sticker → 转文本或丢弃
```

core 真平台无关；OB11 外的适配器只实现子集也能跑。

## 拒绝了

- **OB11 基线 + host 覆盖**（core 默认写死 OB11 能力，其它 override/stub）：v1 最省，但 core 绑 OB11 语义，
  "通用核"名不副实，跨平台需回头重构。
- **host 全接管平台动作**（core 只吐意图，host 全决定）：降级策略散到每个 host，而撤回联动等影响 core 上下文的
  逻辑本属 core，一致性难保，与"core 拥有上下文/记忆逻辑"矛盾。

## 更新（2026-07-04 自发消息控制，见 ADR-0012）

能力集新增 **`self_recall` / `edit`**（智能体撤/改**自己**已发消息，egress 动作），**与既有 `recall`（撤回联动，
感知他人撤回、ingress）拆开**——原 `caps.recall` 语义保持"联动"，不含自撤。core 拥降级：无 `edit`→recall+resend；
无 `self_recall`→post-send 撤回不可用（pre-send outbox 丢弃仍可用，纯 core）。`probe()` 相应扩项。

## 更新（2026-07-09，见 ADR-0023）：`poke` 语义澄清 + 新增 `reaction_receive`/`reaction_send`

原文 `poke` 从未区分发送（egress）与接收（ingress），与 `recall`/`self_recall` 拆分前的状态同构。本次同理拆开：
`poke` 保留给接收（ingress，沿用裸名习惯），新增 `poke_send`（egress）；新增 `reaction_receive`（ingress）/
`reaction_send`（egress）覆盖消息回应表情。接收侧（`poke`/`reaction_receive`）不落 `EnvironmentSignal`——那是
第三方旁观噪音语义，这两个是直接命中智能体本人的定向信号，走 `ConversationInput` 新增的 `interaction` 字段、
reactive 主路径，core 渲染固定 tag（`<poke>`/`<reaction>`）。详见 [ADR-0023](0023-directed-interaction-primitives.md)。

## 更新（2026-07-09，扩展平台操作工具续）：`quote` + `profile_like`

同一轮里另两条低复杂度扩展，不构成新架构分叉，未单开 ADR：

- **`quote`**（egress-only）：`send_message` 新增可选参数 `quote_message_id`，引用既有 `message_id` 发消息。
  接收侧无需新增能力——`ConversationInput.reply_ref`（ADR-0001 原有字段）已经承载"收到的消息引用了哪条"，
  这条只补发送侧空白。无 `quote` 能力则退化为不带引用的普通发送。
- **`profile_like`**（egress-only）：新增独立工具 `like_profile(user_id)`（点赞用户主页），仿 `self_recall`/
  `edit` 先例单独开工具而非塞进 `send_message`——这个动作不挂靠任何 chat/message，语义上不是"发一条消息"。
  无该能力则工具不可用（host 注册）。

## 更新（2026-07-09，见 ADR-0026）：`read_online_status` + `read_typing_status`

新增两个**私聊专属**能力位（`ingress`，host push、非模型 pull）：`read_online_status`（在线状态变化，
触发 Recall 冷场计时缩短）、`read_typing_status`（输入状态，纯被动参考，不触发任何评估）。拆两个独立位
延续本轮颗粒度先例；无群聊等价物（平台通常不提供、也无法按成员粒度查询）。详见
[ADR-0026](0026-realtime-presence-status.md)。

## 更新（2026-07-10 idea grill，见 ADR-0030）：`poke`/`poke_send`/`reaction_receive`/`reaction_send` 移除

这四个能力位被 [ADR-0030](0030-open-interaction-registry.md) 移除——ingress 侧（`poke`/
`reaction_receive`）改为 host 注册的开放 registry，"注册了即支持"取代能力位判断；egress 侧
（`poke_send`/`reaction_send`）改走 [ADR-0019](0019-tool-port.md) 工具 port，作为 host 自定义工具
注册，不再是 core 认识的具名能力位。本条更新之前的 `quote`/`profile_like`/`read_online_status`/
`read_typing_status` 等能力位不受影响。

## 更新（2026-08-17，issue #101 文档批）：`probe()` 措辞订正，纯文档回填

决策节"host 经 `probe() → {...}` 声明能力"这句里的 `probe()` 从未落地为一个真实的可调用
方法——`capabilities.py` 里 `CapabilitySet` 的文档字符串明写"host 在插件加载时声明的平台
能力集……不做运行时探测"，即实际机制是 host 在 `configure()` 时**静态声明**一份能力集
（进程生命周期内不变），不是 core 主动调用一个 `probe()` 方法去问。这句话此前出现在五处
（本文件、ADR-0012、ADR-0030、design.md、CONTEXT.md），残留的"`probe()`"措辞会让读者去
找一个不存在的 host 侧方法。CONTEXT.md/design.md 已就地订正为"host 在加载时声明的静态
能力集"（issue #101 文档批，`git log` 可追溯到本片）；ADR 类文件（本文件、ADR-0012、
ADR-0030）按既定规则不就地改写决策节，仅在此留痕说明真实机制。

## 更新（2026-08-17，issue #101 文档批）：`at_all` 遗留，纯文档回填

决策节与本文件背景节列举的能力位（本文件第 7、11 行）里的 `at_all` 已被
[ADR-0003](0003-reply-protocol-ownership.md) issue #28 更新节判定移除——"能力门控收敛为
单一信源：不新增 `CapabilitySet` 布尔位，`at_all` 也一并移除，'registry 里有没有注册'
本身就是该平台支不支持这个标签的完整信号"。`@all` 迁移进标签渲染表（`tag_renderers`）
后走注册表判断，不再是能力探测集合的一员。CONTEXT.md/design.md 的能力探测封闭集合此前
一直漏跟进这条更早的移除（`at_all` 仍原样保留），已就地订正（issue #101 文档批）。
[ADR-0019](0019-tool-port.md) 第 12 行的背景节引用同样是旧集合，作为历史背景陈述保留，
不追加更新节（不涉及本 ADR 自己的决策）。

## 更新（2026-08-20，issue #163）：新增 `file` + `EgressPort.send_file`

同一轮"低复杂度扩展"，未单开 ADR：新增能力位 `file`（egress-only）+ 配对方法
`EgressPort.send_file(chat_id, content: str, *, filename: str) -> str`，形状仿
`sticker`/`voice`（能力位 + 方法成对出现，位管"这个平台协议层面能不能做"，方法管
"具体怎么做"，位为假时 core 在调用前就不走这条路径）。

**消费方**：`inject_skills` 全文级（issue #154）内容超过 `arise_skill_full_text_
max_chars` 时，`capabilities.file` 为真才改经这个方法发送，否则维持既有的截断+
提示降级路径（详见 [ADR-0006 本轮更新](0006-agency-and-drive.md)）。

**接线细节**（与 `quote`/`profile_like` 那次"塞一个参数/开一个新工具"不同，本次
接线更重，值得记一笔）：待发文件真正流经既有的 `_PendingSend`/`_flush`/
`_send_pending` 管线（[ADR-0012](0012-self-message-control-and-tool-driven-output.md)
的 `MAX_SENDS_PER_TURN` 预算 + Sent Log 句柄 + [ADR-0013](0013-crash-recovery-and-side-effect-contract.md)
崩溃恢复契约），不是对 `egress.send_file` 的一次孤立裸调用——裸调用会绕开发送
预算（模型能在一轮里对每条超阈值技能各并行调一次 `inject_skills`，无限发文件）、
也会制造 ADR-0013 点名的"孤儿消息"（平台已发出但 Sent Log 未落盘，进程崩溃后
core 再也认不出这条消息）。`_PendingSend` 因此拆出 `filename`/`file_payload`
两个字段，与既有的 `content` 分开——`content` 只放一句人类可读的短摘要（记进
Sent Log/Delta），真正要发给平台的原文只在 `file_payload` 里，避免技能全文
经 `_append_delta` 原样写回下一轮上下文，把"转文件省 token"这件事自己抵消。

## 更新（2026-08-21，全ADR设计合理性对抗审查）：能力抽象至今零host验证，如实记录

本 ADR"背景"节把多适配器需求（OneBot v11/v12、QQ频道、Satori、Telegram）称为"独立发布最硬
门槛之一"，"拒绝了"节否掉"OB11基线+host覆盖"方案的理由是"跨平台需回头重构"。经独立agent
对抗式反驳后确认：从本ADR建立至今（至少6周以上），全项目从未出现过第二个平台的host实现——
连 ADR-0001"决策"节唯一点名的consumer `dxkuma-bot-ob11` 自己也从未真正接入过 arise，其
LLM交互入口自2026-07-04起就是一段写死的占位文案，`configure()` 从未被真实调用过（见
[project_arise_zero_host_integration.md] 独立佐证）。"拒绝了"节担心的"跨平台需回头重构"这个
成本，至今一次都没有被真实偿还过的机会。这是"事实需求已存在但尚未进入下一阶段"的情况——不
推翻既有能力抽象设计，只如实记录这条风险评估从未在真实场景里被检验过这一事实。

## 底物差异（本仓）
- `CapabilitySet` 按适配器声明，取值来自 alconna 支持矩阵＋平台差异；降级分支（无 edit→撤回重发、无 voice→文本等）全部保留。
- 发送前门控留在 harness 工具层；出口经 `UniMessage`，能力位为假时在调用前降级。
- 平台管理能力仍不映射。

## 落点

- 模块：`adapters/capabilities.py`
- 测试：`tests/adapters/test_degradation.py`
- 迁移门：1
