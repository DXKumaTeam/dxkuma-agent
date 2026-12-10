# ADR-0003 回复协议与渲染归属：core 拥机制，注册风味

> **移植自**旧规格 `docs/adr/0003-reply-protocol-ownership.md`（2026-12-05）。
> **定性**：改形（语义按下方底物差异改写；代码全部重写）。
> **底物**：Claude Agent SDK 回合、nonebot＋alconna/uninfo/all4one、无通道/CLI/常驻会话。

## 背景

旧实现的回复渲染（XML/括号标签解析、流式增量解析、"一句一条"分句、语音 mai~ 格式化、贴纸解析）全在
一处，且深度写死迪拉熊风味。独立化后需划清"哪些是通用硬机制留 core、哪些是 persona 风味下放本仓"。

## 决策

- **core 拥有通用机制**：括号标签解析器（`{{tag:...}}`，承接 旧 ADR-0004 的 XML→括号迁移）、
  流式增量解析（边生成边分段）、通用分句器（一句一条，可配开关）、outbox 发送节奏/打字延迟。
- **注册风味**（经 persona/资源 port）：具体标签（`sticker_dlx`/`at`…）及其 parser/renderer、
  文本格式化器（mai~ 口癖、【】/（）表达语义）、贴纸/表情目录、TTS。

即：ADR-0004 的括号协议层在 core，标签/格式化器/资源注册是本仓 port。core 输出**抽象回复**（分段 + 结构化意图），
后处理 port 把意图渲染成平台动作。

## 拒绝了

- **本仓全渲染**（core 只吐原始文本 + 结构化意图，全部分句/流式/语音/贴纸由本仓）：最通用，但每次部署
  要重造"分句 + 流式增量解析"这些硬机制，"一句一条 + 边生成边发"的拟人核心体验不再统一。
- **core 全含（含 dlx 风味）**：直接把 mai~/【】（）/sticker_dlx 焊进通用核，与 [0001](0001-standalone-core-and-ports.md)
  "persona 走本仓接口"矛盾。仅作被否决的极端参照。

## 取代/保留

保留 旧 ADR-0004（括号协议），把它归位到 core 机制层并与 persona 资源解耦。

## 更新（2026-07-04 输出工具化，见 ADR-0012）

输出改为工具驱动（多态 `send_message(content)`），本 ADR 的机制归属随之调整：

- **括号协议收缩为仅管 inline 元素**（如 `@`，在 `send_message` 的 text 参数内由 core 解析）；整条 text/sticker/voice
  经多态 `send_message`（sticker/voice 走结构化 content，不再是内联标签）。
- **流式增量分段/通用分句**语义由"模型一轮内多次 `send_message` 调用 + core 按打字节奏顺序执行"承接，不再靠解析流式文本。
- 本仓仍注册风味（inline 标签 renderer、格式化器、资源目录），core 仍拥机制（inline 解析、节奏），归属原则不变。

## 更新（2026-07-09，见 issue #28：标签 renderer 注册表落地）

上一次更新写下"注册风味（inline 标签 renderer）"的意图后，两年多里唯一落地的 inline 标签是 `@all`
（issue #23），且是 core 硬编码的字面子串检测（`runtime_loop._resolve_at_all`），从未真正走过"注册"
这条路。issue #28 排查发现：后续 #22（poke/reaction/profile_like）、#23 的 sticker/voice/quote 全部选择了
独立工具调用或 `send_message` 结构化参数，无一使用 inline 标签——"注册标签 renderer"这句话此前只是
未落地的意图。本次用户明确要新增 `@user:<id>`（指定用户）与 `@face:<id>`（平台特殊表情/内联表情）两个标签，
遂借此把机制补齐并把 `@all` 一并迁移上去。**范围只限本 ADR"回复渲染"管辖的 output 侧**——`send_message`
的 `content` 文本；ingress 侧 `ConversationInput.render()` 那套 `<message>`/`<poke>`/`<reaction>` XML
序列化（ADR-0023 钦定、core 写死）不属于本次范围，未来若要统一格式另开 issue/ADR。

- **语法定型为 `@` 前缀家族，取代此前"括号协议"的表述**：`@all` 裸写；带参数标签用冒号，如
  `@user:12345`、`@face:178`。此前"括号包裹 `{{tag:...}}`"只是背景提及的历史机制（旧 ADR-0004，
  已被 ADR-0012 工具化输出取代），从未在本仓库实际使用，不再是候选语法，`CONTEXT.md`/`design.md` 里
  "inline 括号解析"的措辞按此更新为"`@` 前缀标签"。
- **机制从"未指定"落地为动态注册表，不是 `EgressPort` 具名方法**：`Ports` 新增
  `tag_renderers: dict[str, TagRenderer]`，启动时注册；`TagRenderer` 含一个同步
  `render(param: str | None) -> str | None`（`@all` 场景 `param=None`）+ 一句供模型阅读的用法说明。
  拒绝了"仿照 `poke_send` 那样每个标签加一个 `EgressPort` 具名方法"——3 个已知标签（`all`/`user`/`face`）
  里 `face` 是纯本仓风味、`user` 也无需 core 知道平台细节，逐个改 core 的 Protocol 定义维护成本高于
  一份注册表。
- **`@all` 迁移，`EgressPort.send()` 去掉 `at_all` 参数**：`all` 变成注册表里的普通一员，注册的
  renderer 直接返回该平台"@全体"的原生内联语法，由 core 拼回 `content` 原位置后统一走
  `send(chat_id, content, ...)`，不再有独立布尔参数与文本内容分离处理的特例。
- **能力门控收敛为单一信源**：不新增 `CapabilitySet` 布尔位（`at_all` 也一并移除）——"registry 里有没有
  注册"本身就是该平台支不支持这个标签的完整信号，避免布尔位与注册表状态不同步。
  `CapabilitySet` 继续只管非标签类能力（poke/reaction/sticker/voice 等）。
- **工具 schema 按注册表动态生成**：`send_message` 的 `content` 字段描述遍历当前已注册标签拼出用法
  提示，未注册的标签不出现在模型可见的描述里——补齐 ADR-0023/#22 定的"能力为假 = 模型看不到"哲学在
  inline 标签这里此前缺失的一环（旧实现里 `@all` 的用法提示是硬编码常驻文案，不看能力值）。
- **失败路径**：`render()` 返回 `None`（参数不合法/不可渲染）时，core 把该标签**整体从文本中剔除**，
  不留占位文字——区别于 sticker/voice 降级成 `"[贴纸]"`/`"[语音]"` 那种整条内容替换，inline 标签是句子
  中间的片段，剔除比硬塞占位文字更不容易读起来突兀。
- **多参数标签，留待未来消费者出现时再落地**：目前 3 个标签（`all`/`user`/`face`）都只需要零或一个
  参数，`TagRenderer.render(param: str | None)` 签名够用。多参数的候选形状（如
  `@reaction:msg_id:emoji`）倾向**改 `render` 签名为 `render(params: list[str])`**，正则同步拆成多个
  `:`-分隔捕获组——比"参数槽内部塞分隔符、本仓自己 `split`"更结构化，代价是协议改动。在真正出现第一个
  需要多参数的标签之前不动这处——3 个已知标签都用不上，提前改是投机。

## 更新（2026-08-17，issue #101 文档批）：文本格式化器——留痕

决策节（本文件第 12-13 行）"注册文本格式化器（mai~ 口癖、【】/（）表达语义）"这条
截至本次核实（2026-08-17）**尚未实现**：`旧包/` 全目录 grep
"格式化器|formatter|Formatter" 零命中。它与上面 2026-07-09 更新节（issue #28）落地的
`@` 前缀 inline 标签渲染表（`tag_renderers`，挂在 `Ports` 上）是**两个不同的机制**，
不能算彼此取代：标签渲染表明确排除括号语法（"括号包裹协议……从未在本仓库实际使用，
不再是候选语法"，见上），"mai~ 口癖"这类发音 override 也另有归属——
[ADR-0011](0011-technology-selection.md) 第 56-57 行把它划给"persona 侧预处理文本或用
引擎特性"，这条路径同样从未落地为独立机制（`Persona.speech_patterns` 字段只是把说话
习惯渲染成文本行喂给 LLM，不做确定性文本替换）。**"【】/（）表达语义"这一半完全无人
接手**，2026-07-04 更新节"本仓仍注册风味……格式化器……归属原则不变"这句仍然成立，
只是从未真正建过。留痕：格式化器机制（发音 override + 括号表达语义）与已落地的
`@` 标签渲染表是并列的两件事，前者尚未实现，不因后者落地而算完成。

> **2026-12-10 复核**：已由下方 2026-12-09 节与 12-10 节落地，见 [gaps.md](../gaps.md)。

## 更新（2026-12-09，重建版落地）：`@` 标签 registry

重建版此前发送是纯文本段，`@` 家族完全没有。本次按 2026-07-09 节补齐：

- 新增 core 解析器 `runner/inline_tags.py`：`TagRegistry` 持 `{name: TagRenderer(usage, render)}`，
  `segments(text)` 按 `@all`/`@user:<id>`/`@face:<id>` 切段；未注册标签与 renderer 返回 `None`
  都整体剔除。
- 适配器 `adapters/onebot11.py` 注册三个渲染器，分别产出 `at(qq=all)`、`at(qq=id)`、
  `face(id)` 段，并在 `send` 前调用解析。
- `reply` 工具的文本描述由已注册标签的 `usage` 动态拼出；未注册不出现，沿用"注册即支持"的
  单一信源，不设能力位。

**底物偏离**：renderer 返回的是 OneBot 消息段 dict，不是 ADR 原文的字符串内联语法——
重建版发送本来就走段数组，直接产出段省一次再解析。`@all` 在文本里仍是裸写，模型侧语法不变。

## 更新（2026-12-09，重建版落地）：文本格式化器

补上 2026-08-17 节留痕的格式化器机制，按 ADR-0011 §6"全归人格素材、不进通用 port"归位：

- **只作用于 TTS 输入**：`runner/speech.py` 的 `SpeechFormatter` 在 `send_voice` 合成前跑；
  `reply` 的显示文本不动，`【】/（）` 作为可见的表达标记原样保留。
- **括号语义**：`【…】`心理独白与`（…）`动作表情都是"没说出口"的内容，合成前整段剔除；
  只剩标记时兜底去掉括号保留内容，避免合成空串。
- **发音/错写 override**：`DXKUMA_SPEECH_FIXES`（JSON 二元组数组，默认
  `mai→mai1`、`滴蜡熊→迪拉熊`）。ASCII 键按字母数字词边界匹配，`mai` 不命中 `maimai`；
  非 ASCII 键按子串替换。人格不在本仓时整表置空即可。
- 归属仍是 persona 侧预处理，不是引擎 `hot_fix`——换引擎不丢规则；代价是读音提示是
  字面替换，引擎需能读 `mai1` 这类写法。

## 更新（2026-12-10）：显示语义可选 `strip`

- "显示原样"仍为默认（`DXKUMA_SPEECH_DISPLAY=raw`）；`strip` 时 `reply`/`edit` 发送前
  同样剔除 `【】/（）` 只留内容，供不想要标记的部署，等同一份括号语义的两个渲染面。
- 读音/错写替换（`DXKUMA_SPEECH_FIXES`）仍只作用于 TTS；显示面不清读音。
- 取值不在 `raw/strip` 内、替换表条目不是非空二元组，启动即 `ValueError`（此前坏条目
  静默跳过）。

## 底物差异（本仓）

- 富文本/多媒体解析交给 `UniMessage` 段；人格侧 `@user`/`face` 等标签仍由渲染表换成段。
- 流式解析器与分句器作废：工具调用即整条消息；打字节奏进发送工具，可同轮多次发送。
- 标签注册表保留为适配器表；未注册标签剔除语义不变。

## 落点

- 模块：`adapters/segments.py`, `runner/pacing.py`
- 测试：`tests/adapters/test_renderers.py`, `tests/runner/test_pacing.py`
- 迁移门：1
