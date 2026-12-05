# ADR-0031 记忆深度搜索：习得贴纸形状的按需 search_memory 工具

> **移植自** arise `docs/adr/0031-on-demand-memory-search.md`（2026-12-05）。
> **定性**：保留（语义按下方底物差异改写；代码全部重写）。
> **底物**：Claude Agent SDK 回合、nonebot＋alconna/uninfo/all4one、无 channel/CLI/常驻会话。


## 背景

对照 MemPalace（本地优先 AI 记忆项目）的 4 层记忆栈设计（详见
[docs/research/2026-07-10-mempalace-survey.md](../research/2026-07-10-mempalace-survey.md)）：L0 身份
（静态）/ L1 精华故事（会话起始自动生成 top-N，常驻）/ L2 按需检索（话题/wing 触发）/ **L3 无限深度
语义搜索**（模型主动查询，不受 top-K/触发词限制）。

arise 现有三块注入——安全基线/persona（≈L0）、冻结快照（≈L1，三因子召回 top-K，会话起始冻结，
[ADR-0009](0009-memory-engineering.md)）、触发注入（≈L2，Knowledge/Persona Lore 关键词/日期命中，
[ADR-0015](0015-topic-memory-knowledge-and-persona-lore.md)）——**没有 L3 等价物**：冻结快照只在会话
起始算一次就冻结，触发注入只认关键词/日期精确匹配。用户提到模糊回指（"还记得我们聊过的那个想法吗"，
不命中任何 `trigger_keywords`、也可能没进当轮 top-K）时，模型没有任何主动深挖手段——这正是 MemPalace
创始人在其 MISSION.md 里描述的自身原始痛点（"记得模糊聊过的事，但关键词搜索找不到"）。

## 决策

- **新增 core 原生推理工具 `search_memory(query: str)`**，供模型在明确意识到"当前上下文缺信息、但怀疑
  存在相关历史"时主动调用。复用既有三因子召回基建（[ADR-0009](0009-memory-engineering.md) 的 Qdrant
  relevance 向量余弦 + recency + importance），但**不受冻结快照 top-K/会话起始时点限制**——每次调用
  即时查询。不进冻结前缀、不进 prefix-cache（同触发注入"本轮才算，无法预先冻结"的性质）。
- **不经工具港**（[ADR-0019](0019-tool-port.md)）：这是 core 自己的存储（三因子召回同一套基建），同
  `search_stickers`（[ADR-0024](0024-learned-stickers.md)）先例，core 原生实现、自己维护数据，不假手
  host handler。
- **计入 `run_limit`**（同 `search_stickers`/深挖任务委托同一性质，推理工具，非 `send_message` 类豁免）。
  **不新开成本池**——记进调用它的那条路径已有的池子（同 ADR-0019 工具港既有原则）。
- **查询净化（截断兜底版）**：参考 MemPalace `query_sanitizer.py` 实测的故障模式——搜索查询若意外裹挟
  大段无关文本（如把当轮完整对话上下文而非精炼后的一句话传进 embedding 调用），会导致查询向量被稀释，
  召回率断崖式下跌且是**静默失败**（不报错，只是搜不到，调试者难以第一时间意识到问题出在查询构造）。
  tool-calling schema 里对 `query` 参数加长度约束描述（"一句简短的搜索意图，不超过 N 字符"）；core 侧
  对超长 `query` **硬截断到尾部 N 字符**兜底，防止模型未遵守 schema 描述时静默拖垮召回质量。
- **归类为触发注入之外独立的第四种记忆消费出口**：与冻结快照（自动装配 top-K）、可变尾部（用户显式
  纠正）、触发注入（关键词/日期自动命中）并列，但这个是**模型主动调用**而非 core 自动装配，消费形状
  是工具调用返回值。

## 拒绝了

- **MemPalace 式四级语义抽取查询净化**（问句提取/尾句提取/兜底截断三级降级）：不需要应对"模型可能把
  2000+ 字系统提示词拼进查询"这种极端场景——工具本身只对模型开放极简 `query: str` 参数，没有系统提示词
  混入查询字符串的路径，纯截断兜底更简单、足够。
- **每轮自动触发的深度搜索**（不经模型主动调用，例如每轮都跑一次全量语义搜索作为第四层自动注入）：违
  红线1前台廉价原则，且没有证据证明冻结快照+触发注入两层不够用到需要每轮兜底——模型主动调用已经是
  最小必要的介入方式。
- **纳入触发注入同一 prompt 区块**：触发注入语义是"背景软参考，自动装配"；本机制语义是"模型自己去
  查"，消费形状是工具调用返回值而非自动拼进 context 的文本块，混装会模糊两者边界。

## 取代/关系

- **扩** ADR-0009：复用三因子召回基建，新增一个不受冻结快照约束的即时查询入口。
- **对照** ADR-0019 边界：明确 `search_memory` 与 `search_stickers` 同属 core 原生推理工具，不经工具港
  （工具港服务 host 注册的任意 schema 业务/MCP 工具，core 不理解语义；`search_memory` 是 core 自己实现
  并理解语义的原生能力）。
- **对照** MemPalace 项目（[docs/research/2026-07-10-mempalace-survey.md](../research/2026-07-10-mempalace-survey.md)）
  L0-L3 记忆栈设计，填补 arise 三块注入模型里 L3（无限深度搜索）的结构性缺口。

## 备注（实现期跟进，不属本决策）

- `query` 参数的具体字符数上限 N、`search_memory` 返回结果的具体结构（是否带 `occurred_at`/`importance`
  等字段供模型判断可信度）留实现期定。
- 是否需要在 `/why` 决策快照里记录本轮是否调用过 `search_memory` 及查询内容，供 admin 观测，留实现期
  按需加，复用既有决策快照基建。

## 更新（issue #112）：接入渐进解锁——`search_memory` 也受三因子召回闸

[issue #112](https://code.srcz.one/ProjectKuma/arise/issues/112) 把"是否也给 `search_memory` 接渐进
解锁"列为开放设计问题（本 ADR 全文零字提及冷启动/渐进解锁）。裁定：**接**——冷启动期未解锁时，
`search_memory` 的 schema 不出现在模型可见的工具列表里（同 `note_pending_intent` 既有先例，"能力/
解锁为假=模型看不到"，不在 `_handle_search_memory` 内部重复防御）。

理由：本 ADR"决策"节把 `search_memory` 定位为"冻结快照之外独立的第四种记忆消费出口"，但消费的是
**同一份** 三因子召回基建（[ADR-0009](0009-memory-engineering.md)），底层风险与冻结快照的被动召回
完全一致——事件池全局可见（[ADR-0009](0009-memory-engineering.md)），档位 0 的新群第一轮不该因为
换成"模型主动查"这个消费形状就绕开"不该召回其它 chat 的非敏感事件"这条冷启动保守渐启的立场。
被动/主动只是消费**形状**不同，不是风险面不同，没有理由只闸一半。

## 底物差异（本仓）
- `search_memory` 仍为工具，绕过快照、查询截断、计实质轮。
- 检索走 Qdrant 四因子，不新增出口。

## 落点

- 模块：`memory/search_tool.py`
- 测试：`tests/memory/test_search_tool.py`
- 迁移门：2
