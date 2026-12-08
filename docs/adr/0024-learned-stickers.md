# ADR-0024 习得贴纸：被动多模态识别 + Knowledge 治理形状 + 检索工具消费

> **移植自**旧规格 `docs/adr/0024-learned-stickers.md`（2026-12-05）。
> **定性**：保留（语义按下方底物差异改写；代码全部重写）。
> **底物**：Claude Agent SDK 回合、nonebot＋alconna/uninfo/all4one、无通道/CLI/常驻会话。

## 背景

"贴纸收录"提出让智能体对贴纸做多模态识别、纳入某种库供 `send_sticker` 复用，来源拆两条：
**本地贴纸集**（本仓自己的目录）与**他人在对话中发送的贴纸**。前者纯粹是本仓如何填充既有资源 port
`含义` 字段（[ADR-0001](0001-standalone-core-and-ports.md)：贴纸目录 `ID→含义→文件`，目录化无硬编码）的
内部实现细节，不涉及旧实现 core。本 ADR 只覆盖**后者**。

现有 Knowledge（[ADR-0015](0015-topic-memory-knowledge-and-persona-lore.md)）是运行时自主学习 + 治理最贴近
的先例，但它的检索形状（关键词触发、注入成文本供模型阅读语境）服务于"对话语境理解"，跟"挑一个贴纸 ID
发出去"这种目录查找的使用形状不同，不能直接照搬。

## 决策

- **识别复用既有入口，不新增 ingress 机制**：收到的贴纸经 `ConversationInput.media_refs` 已可达，识别经
  既有 `multimodal` 成本池（[ADR-0010](0010-operations.md)）。
- **写入治理复用 Knowledge 形状**：**per-chat_id** 作用域（同 ADR-0015，防跨群语境泄露/未同意采集内容
  外流到无关语境）；sensitivity 分桶 fail-closed 打标；落库前过**人设漂移守护**否决闸
  （[ADR-0021](0021-persona-drift-guard.md)，管辖范围新增此类目，同 profile/skill/Knowledge 三类自主
  写入待遇）；写入前按贴纸文件标识（平台稳定 sticker ID/文件 hash）**精确去重**——区别于 Knowledge 的
  语义模糊匹配，贴纸文件本身就是确定性标识，命中直接跳过重复识别，不必比语义相似度。
- **检索消费走新工具 `search_stickers(query) → [{sticker_ref, meaning}]`，不整份注入、不走触发注入文本**：
  模型需要贴纸而当前 context 里没有合适项时主动调用；计入 `run_limit`（同其余推理工具，非
  `send_message` 类豁免）。**拒绝整份常驻注入**——per-chat 贴纸库的长期增长速率不可预测，一旦超出
  "小规模、可整份塞进 context"的假设，会重演 Knowledge 当初要解决的"目录太大不能整份塞"问题，且贴纸
  收录没有 `MAX_KNOWLEDGE_PER_TURN` 那样的既有先例兜底；检索式设计从架构上直接规避规模风险，不等
  真实数据证明超标后再补救（对照本项目一贯的"阈值留到真实数据标定"原则，这里的选择是**不把规模风险
  本身也一起推迟**，两者不矛盾——推迟的是截断阈值的具体数字，不是要不要有检索这道防线）。
- **默认关闭（opt-in），per-chat 开关**：心智模型同既有 `/settool`（CONTEXT.md 管理命令），尽管触发机制
  不同（本机制被动自动触发 vs `/settool` 管的是模型主动调用的工具）——用户理解上都是"这个 chat 允许
  智能体做 X 吗"。默认关是因为这条采集的是**他人**（非当前对话主体）发送的内容，未经其同意，与项目
  一贯的隐私保守取向（渐进解锁/tier-2 晚解锁/fail-closed 全线）一致。

## 拒绝了

- **整份常驻注入学到的贴纸目录**：不可预测的长期增长曲线是主风险，检索式设计从架构上规避，不依赖
  "等真实数据超标再加固定上限"这类事后补救。
- **套用 Knowledge 的触发注入文本机制**：Knowledge 服务对话语境理解（关键词命中→注入文本让模型读），
  贴纸收录服务"挑一个 ID 发出去"的目录查找，检索出口形状不同，共用会让 `send_sticker` 多一层不必要的
  文本→ID 反解。
- **默认开启（opt-out）**：与"是否收录他人贴纸需要开关"这条顾虑本身冲突——采集他人内容不该默认开启
  再让人发现去关。
- **全局作用域**：跟 Knowledge 当初拒绝全局共享的理由一致——群 A 的内容不该无感传到群 B。

## 取代/关系

不新增 port——写入落**存储 port**（同 Knowledge 一样的持久化位置）；`search_stickers` 是**core 原生推理
工具**（同 `self_recall`/`edit` 一类，core 自己实现、自己维护数据），**不经工具 port**（ADR-0019 那套是
注册自己业务/MCP 工具的通道，习得贴纸数据是 core 自己的存储，不该假手 工具 handler）。治理复用
ADR-0015（Knowledge 查重合并模式，改精确匹配版本）+
ADR-0021（人设漂移守护管辖范围扩展）。与资源 port 的静态贴纸目录（ADR-0001）**并存不合并**——本仓
声明的是 authoritative 目录（通常整份注入，规模可控），这条是运行时学习的补充目录（检索式，规模不可控）；
两者共同构成 `send_sticker` 的可选项全集，一份来自 context 常驻，一份来自按需检索。

## 更新（2026-07-30，issue #102 实现期）：那个 opt-in 开关终于有命令可以打开了

决策第 4 条「**默认关闭（opt-in），per-chat 开关**：心智模型同既有 `/settool`」**落地了一半
就停在那儿了**：`set_sticker_learning_enabled` 在 issue #70 建好，但 `src/` 里**零调用点、
也没有任何管理命令**。而 `get_sticker_learning_enabled` 无行时返回 `False`——于是识别 → 去重
→ 人设漂移守护 → 落库整条链**从落地那天起一次都没执行过**，`search_stickers` 恒查空库。
249 行 `learned_sticker.py` + 一张存储表 + 一个 Qdrant collection + 工具 schema + 一整套
测试，**产出为零**。

`learned_sticker.py` 把这条跟进挂在"[ADR-0010](0010-operations.md) 运营面建好后"，而运营面
在 issue #83 就宣布全部落地——**前置早就满足了，只是没人回来接这根线**。这是"标成已知却没
写归宿"那类缺口最纯粹的一个样本：文档里写了、代码里留了 setter、测试也齐，唯独没人负责
把最后一根线接上，而任何单点检查（ADR 有没有写？存储有没有？测试有没有？）都会答"有"。

- **命令 = `/setsticker on|off`**（第八条管理命令，走 `ports.is_admin`，形状同其余管理命令）。
  纯布尔开关，所以参数就是 `on|off` 本身；与 `/settool <名字> on|off` 共用同一条大小写不敏感
  规则（`admin.parse_on_off`，issue #102 起抽出，不各写一份）。
- **平台没声明 `capabilities.sticker` 时拒绝开启、且不写库。** `_learn_stickers` 第一道闸就是
  这个能力位，而 `CapabilitySet` 全字段默认 `False`——照写照回"好，开始学了"就是"命令承诺了
  它没兑现的事"（同 `/settool` 打错工具名当场拒绝、`/setmodel` 本仓不接受就如实说的取向）。
  存一个恒不生效的 `True` 只会让下一个排查的人以为开关是好的。**关闭方向不设这道闸**——
  能力位可能刚从真变假，而那条记录还留着。
- **开启时的回复如实说明在采集什么**（他人发的内容、未经其同意，本 ADR 明确拒绝了 opt-out），
  别让管理员以为自己只是打开了一个无害的小功能。有断言钉住这句话在。
- **验收断言走 `search_stickers` 工具本身**，不是存储里那个布尔、也不是存储层的检索方法：
  "开关写进去了"与"链路真的通了"是两件事，只断前者分不出后者。

## 更新（2026-08-21，全ADR设计合理性对抗审查）：贴纸学习共享 multimodal 池无速率限制，如实记录

`_spawn_sticker_learning` 是每条消息各自 fire-and-forget 的后台任务，去重只按贴纸文件标识
（永久生效），完全没有按时间的速率限制。识别调用恒进 `multimodal` 成本池（[ADR-0010](0010-operations.md)），
熔断闸 `_pool_is_broken("multimodal")` 是全局唯一开关，无per-chat子配额——一个活跃群刚打开
开关、或短时间内刷过大量未学过的贴纸，会短时间内并发触发多次 VLM 调用，可能拖累其它群
共享的看图请求（熔断触发后"降级不报错"，别群用户求描述会退回占位）。

**处置：与 [ADR-0032](0032-group-slow-interrupt-opt-in.md) 插句嘴的同类问题一并排期，追踪于
[issue #180](https://code.srcz.one/ProjectKuma/arise/issues/180)。**

## 更新（2026-12-08）：并发/速率闸落地

`submit` 先过每分钟滑动窗（`DXKUMA_STICKER_LEARN_PER_MINUTE`，默认 20），超额候选直接丢弃、
不排队（下条消息还会再遇到）；`_learn` 再受 `DXKUMA_STICKER_LEARN_CONCURRENCY`（默认 2）
信号量约束。目的是别让突发贴纸刷屏把共享 multimodal 池拖进熔断。

## 底物差异（本仓）

- 贴纸识别来自 UniMessage 图片段；per-chat opt-in、精确去重、漂移闸、`search_stickers` 不变。
- 习得贴纸与静态目录并存不合并。

## 落点

- 模块：`memory/stickers.py`
- 测试：`tests/memory/test_stickers.py`
- 迁移门：5
