# ADR-0028 原生多模态路由

> **移植自**旧规格 `docs/adr/0028-native-multimodal-routing.md`（2026-12-05）。
> **定性**：改形（语义按下方底物差异改写；代码全部重写）。
> **底物**：Claude Agent SDK 回合、nonebot＋alconna/uninfo/all4one、无通道/CLI/常驻会话。

## 背景

`docs/design.md` 上线路线第三阶段名为"能力与多模态"，其中"能力 port + 优雅降级"已由
[ADR-0004](0004-capability-abstraction.md) 及三次更新（[ADR-0012](0012-self-message-control-and-tool-driven-output.md)
的 `self_recall`/`edit`、[ADR-0023](0023-directed-interaction-primitives.md) 的 poke/reaction、
[ADR-0026](0026-realtime-presence-status.md) 的实时状态感知）完整覆盖，但"原生多模态路由"从未被
单独 grill 过——`ConversationInput.media_refs: list[str]` 自 Phase 1 起就存在于 schema 里，却从未被
下游任何逻辑消费；`any-llm` completion 的 `messages` 也一直是纯文本 `dict`，从未构造过多部分内容块。
这是 design.md 自己点名、但从未拍板的缺口，也是 [ADR-0024](0024-learned-stickers.md)（习得贴纸）
"识别经既有 `multimodal` 成本池"这句话背后一直缺失的前置机制。

## 决策

**三级级联路由（声明 → 路由 → 文本降级）**，归入 design.md 架构图的 **Routing 层**（模型池/按模型
熔断/限流/per-能力预算同一层），**不算能力 port**——能力 port（ADR-0004）管"适配器所在平台是否支持
某个交互原语"（戳一戳/贴纸/撤回…），本 ADR 管"配置的 LLM 是否能吃下某种媒体内容"，决策依据、
拒绝方（适配器平台 vs. LLM 选型）完全不同，两者不共用 `probe()` 机制：

1. **声明**：每个配置模型在 config 里按媒体 `kind`（`image`/`video`/`audio`）静态声明是否原生支持
   （同 [ADR-0011](0011-technology-selection.md) embedding 维度冻结"选型时定死、不做运行时探测"的
   风格）。当前会话主模型声明支持某 `MediaRef` 的 `kind` → 直接把该媒体内容块拼进本轮请求，原生喂
   给主模型，不换模型。
2. **路由**：主模型不支持、但适配器配置了兜底的"多模态模型" → 本轮请求整体路由到该兜底模型（而非
   主模型）。
3. **文本降级**：既没有原生支持、也没有兜底模型可用（或兜底模型本身也不支持该 `kind`）→ 该媒体
   降级为一段文本占位（具体占位文案留待实现期定，如「[图片]」/「[视频]」/「[语音]」），不阻塞回复、
   不报错中断。

**`MediaRef` 结构化类型取代 `ConversationInput.media_refs: list[str]`**：

```
MediaRef {
  kind: Literal["image", "video", "audio"]
  mime_type: str
  url: str | None
  data_base64: str | None
}
```

`url`/`data_base64` 二选一，由适配器按自己实际拿到的媒体形态填其一。

**适配器/core 边界（沿用 [ADR-0001](0001-standalone-core-and-ports.md)"适配器做平台特有解析"先例）**：
适配器在前处理 port 里把平台原始媒体（QQ 图片消息、语音消息等）解析成 `MediaRef`——取到一个可直接
喂给 any-llm 的 URL 或 base64 内容 + `mime_type`。**core 全程不碰任何平台 SDK、不发起任何媒体下载/
转码的 HTTP 请求**，拿到 `MediaRef` 就能直接拼进 any-llm 的多部分消息内容。

**输入范围**：图片、视频、语音输入三种 `kind` 均在范围内（区别于语音**输出**——TTS，
[ADR-0011](0011-technology-selection.md) 已定引擎无关 port，与本 ADR 是完全独立的输出/输入两侧机制，
不要混淆）。具体 provider 对某个 `kind`（尤其视频）的原生内容块支持与否是实现期需要逐一确认的技术
细节；某 provider 形状不支持时天然落进上面"文本降级"分支，不需要旧实现自己维护一份"谁支持视频"的
黑名单。

**不摸记忆管线**：`DeltaCompressor` 那次 LLM 调用仍然只吃文本（[ADR-0009](0009-memory-engineering.md)
既有形态不变）——图片/视频/语音只作为**当轮** vision/audio content 喂给主模型这一次；用户当轮对话里
主模型对媒体的文字转述/回应，才会作为普通文本参与后续 Delta 压缩。换句话说，"机器人看得懂这张图"与
"机器人以后还记得这张图"是两件独立的事，本 ADR 只解决前者；后者（如让 Knowledge/Profile 直接从媒体
内容本身提炼，不依赖当轮转述文字）需要单独一轮 grill 与 ADR，不在本次范围。

## 拒绝了

- **core 自己发起 HTTP 请求解析媒体字节内容**：违反 ADR-0001"适配器做平台特有解析"先例，且 core 会
  因此背上一堆平台/CDN 的网络可靠性问题（超时/重定向/鉴权），跟"core 平台无关"的定位矛盾。
- **运行时探测模型多模态能力**（类似能力 port 的 `probe()`）：LLM provider 没有统一的"运行时探测自己
  支持什么媒体 kind"API，且这属于选型阶段就该钉死的静态决策（同 ADR-0011 embedding 维度冻结的风格），
  不是运行时要处理的不确定性。
- **把媒体内容也接入 `DeltaCompressor` 的多模态输入**：本阶段范围明确排除，避免这次调用的输入/输出
  schema 在一轮 PRD 里同时扩两个维度（[ADR-0015](0015-topic-memory-knowledge-and-persona-lore.md)/
  [ADR-0016](0016-reference-resolution.md) 已扩过一次文本侧输出 schema，多模态输入是另一个维度的
  扩展，留给未来单独评估是否值得）。

## 更新（2026-07-09，实现期反馈：级联粒度改为逐条媒体 kind 判断）

实现期（issue #21）跑完第一版三级级联（本 ADR 原文"按当轮消息里出现的媒体 kind 集合整体判断一次，
不逐条媒体单独判断"）后，用户在 review 时指出该设计过粗：一次触发若同时出现两种媒体（如图片+视频），
即便主模型/兜底模型分别能各自原生处理其中一种，只要没有单一模型同时覆盖两种，两条媒体都会被降级为
文本占位——浪费了本可用的原生能力。本次更新**推翻原"整轮一个模型覆盖全部 kind 否则全部降级"的设计**，
改为**逐条媒体 kind 独立路由 + 描述旁路**：

- **技术前提不变**：一次 `LLMClient.complete()` 请求仍然只能发给一个模型——不能把图片发给模型 A、
  视频发给模型 B，合并成同一次回复。这条约束本 ADR 原文已经点出，本次更新不推翻它，只是不再要求
  "同一个模型覆盖全部 kind"，而是让**主模型始终保持唯一驱动者/唯一发送方**身份，其余模型只负责
  "看懂"它们各自支持、而主模型不支持的那部分媒体，产出文字描述喂回主模型。
- **逐条判断**：每个媒体 `kind` 独立判断——主模型支持 → 原生拼进请求；不支持但某个兜底模型（按
  config 声明顺序，第一个支持该 kind 的候选）支持 → 对**这条媒体**发起一次**无工具**的旁路描述请求，
  返回文本代替原始媒体内容拼进主模型请求；都不支持 → 该条媒体降级为文本占位（三档结果与原文一致，
  只是判断粒度从"当轮 kind 集合整体"收窄到"单条媒体"）。
- **旁路描述请求的地位**：完全在主模型的工具循环之外——不占 `run_limit`（ADR-0011 阈值三层分类的
  推理类工具调用轮次），不能调用任何工具（含 `send_message`），新鲜上下文、不与主模型的推理链共享
  （同 [ADR-0021](0021-persona-drift-guard.md) 独立调用防污染的先例，但这里防的是内容混淆而非自我
  橡皮图章）。同一批需要旁路的媒体并发发起，不串行拖慢整轮延迟。
- **失败处理**：旁路描述请求失败（超时/异常）时该条媒体退回文本占位，不中断整轮请求——与"都不支持"
  分支同一降级路径，呼应本 ADR 原文"不阻塞回复"的原则，只是新增了一种触发降级的场景（调用失败，
  而非声明不支持）。
- **兜底模型的地位改变**：兜底模型**从不驱动对话**——它只应答一次性的"描述这段媒体"请求，不接触
  persona/安全基线/工具集，也永远不会成为某一轮的发送方。原文"整轮请求路由到该兜底模型"的表述
  作废——那个设计里兜底模型会完整替代主模型的工具循环身份，本次更新后不再有这种情况。
- **兜底模型允许配置多个**（本次一并更新，同一会话稍早的反馈）：`DXKUMA_FALLBACK_MULTIMODAL_MODELS`
  从单个 provider/model/kinds 改为列表，列表顺序即优先级——不做"覆盖面最小的候选优先"之类更复杂的
  择优策略，配置顺序足够直观、可预期。

权威代码落盘：`multimodal.py`（`route_media_kind`/`native_content_block`/`placeholder_content_block`/
`description_content_block`）+ `runtime_loop.py`（`RuntimeLoop._resolve_media_content`/`_describe_media`，
`FallbackMultimodalModel`）+ `config.py`（`FallbackMultimodalModelConfig`，
`DXKUMA_FALLBACK_MULTIMODAL_MODELS: list[...]`）。本次更新未改变"输入范围三 kind"/"适配器/core 边界"/
"不摸记忆管线"三条决策，仍按原文有效。

## 更新（2026-07-10 第三方项目对照 grill 第二轮）：MediaRef 新增第四态 file

对旧实现仓库（`agent_impl_old`，非第三方，本轮当"缺口再审计"对象，见
`docs/research/2026-07-10-other-projects-survey-2.md`）做缺口再审计时发现：旧实现确实处理过通用文件
附件（小文本文件内联 + vision 模型 fallback），而本 ADR 的 `MediaRef.kind` 是封闭三态
`image`/`video`/`audio`，连"不支持文件、静默丢弃"的书面决定都没有——QQ 场景发文件很常见，这是一个
真实存在但从未被正视过的空白。

**`MediaRef.kind` 扩展为封闭四态，新增 `file`**：套用**同一套三级级联**（声明→路由→降级），不是新
机制——模型静态声明原生支持该文件格式（部分 provider 已经原生支持部分文档格式，如 PDF）则直接原生
路由；不支持则降级，但降级目标与既有三态的"文本占位"不同：**降级为 适配器前处理 的责任**（抽取
文本内联/转成截图走 `image` kind/描述性文本占位）——通用文件不像 image/video/audio 那样有一个通用的
"占位符"能直接替代，适配器更清楚怎么把一份文档变得可读。**仍不是能力探测**（不因新增 `file` kind 而
改变本 ADR"不共用 `probe()` 机制"的既定判断，见 CONTEXT.md"原生多模态路由"术语 `_Avoid_` 一节）。

本次更新不改变"逐条媒体独立判断"（2026-07-09 更新）、"适配器/core 边界"、"不摸记忆管线"三条既有决策，
仅追加第四种 kind 及其降级路径归属。

## 更新（2026-08-11，issue #100）：「第四态/封闭四态」的计数已被证伪

上一节写的「`MediaRef.kind` 扩展为**封闭四态**，新增 `file`」与「新增第四态」——这两个
计数在写下的当时就已经不对。`MediaKind` 在代码里的实际取值是
`image`/`video`/`audio`/**`sticker`**（issue #70，ADR-0024，早于本节写下的
2026-07-10）；第四态的位置已经被 `sticker` 占了，`file` 若要落地，实际是**五**态，不是
第四态，也不是封闭四态。

这不是文档滞后一步（"决定了但没写代码"），是**计数本身算错了**——两套名单从来没重叠过：
上一节列的是"扩展前三态 + file"，代码里实际存在的是"image/video/audio/sticker 四态"，
`file` 不在其中任何一份清单里同时出现过。issue #100 核实过：`MediaKind.file` 本体是否
落地仍是**未决问题**（ADR-0028 有三处设计空白：声明粒度掉到 file format 而路由函数只吃
kind、file 内容块的线格式未定、"降级为 适配器前处理 的责任"既非 describe 也非
placeholder 且没说怎么通知适配器），本次更新**不对这件事表态**，只纠正上一节那两个
算错的数字——`sticker` 早已存在这件事本身与 `file` 该不该做是两个独立问题。

CONTEXT.md 与 design.md 的对应措辞已同批就地修订（两处不适用本 ADR 的更新节体例）。

## 更新（2026-08-21，全ADR设计合理性对抗审查）：措辞订正——"套用同一机制"不准确

2026-07-10 更新节用"套用同一套三级级联（声明→路由→降级），不是新机制"来定性 file kind 的
引入，但同一段话紧接着承认 file 的降级分支与既有三态的"文本占位"不同，改为"降级为适配器前
处理 port 的责任"——这不是套用同一机制，而是新增了一个此前不存在的"降级职责转交适配器"分支。
经独立agent对抗式反驳后确认这处措辞不准确，订正为：file kind 复用三级级联的**声明→路由**
两层，但**降级层**引入了新的处理路径（职责转交适配器），不是"不是新机制"这个整体断言所暗示的
完全复用。不改变任何决策本身，也不影响 issue #100 记录的三处设计空白仍为未决问题。

## 更新（2026-12-08）：底物裁定——仅文本与图像

Claude Code 及其使用的 Anthropic Messages API 只接受文本与图像输入。据此：

- 原生 kind 实际只可能是 `image`；`audio`/`video` 即使配置声明也不再生效，恒走文本占位。
- 兜底描述请求同样只能携带图像块，故描述分支也只对 `image` 生效。
- 兜底模型从单值改为 `DXKUMA_MULTIMODAL_FALLBACKS` 有序链，逐条媒体取声明顺序里第一个支持者
  （原 ADR 更新节本就要求"按 config 声明顺序"，此前实现只有单模型）。

## 更新（2026-12-10，定案）：`MediaKind.file` 落地

issue #100 留的三处空白按以下裁决补齐，不再悬置：

- **声明粒度**：仍按 kind 声明，`file` 是一个独立 kind，可出现在主模型/兜底 kind 集合；
  不建 "kind × 格式" 矩阵——provider 支持哪种文档格式是该实现自己的事，core 不探测、不拆解。
- **线格式**：`MediaRef` 增 `name`；kind=`file`、`mime_type` 取段上的值（缺省
  `application/octet-stream`），`file` 段的 `url`/`file` 字段进 `url`。媒体行渲染为
  `[文件 {name}] {url}`（无 name 则 `[文件]`），本轮 prompt 的占位段同形。
- **降级责任**：当前底物只吃文本与图像（2026-12-08），故 `file` 不走原生、也不进兜底描述，
  恒落占位并带地址与文件名；适配器若要把它变成可读内容，转成 `image` 段即可，core 不加新
  port 方法，也不改变"逐条媒体独立判断"。
- 实现：`domain.MediaRef.name`、`onebot12._media` 的 file 映射、`segments.media_line`、
  executor 占位渲染；测试覆盖提取、媒体行、路由恒占位。

## 底物差异（本仓）

- 媒体以 UniMessage 段到达并落盘；主模型支持则给文件路径，不支持则一次兜底描述调用，再不行文本占位。
- 媒体不进记忆管线；逐条 kind 判断不变。

## 落点

- 模块：`adapters/media.py`
- 测试：`tests/adapters/test_media.py`
- 迁移门：5
