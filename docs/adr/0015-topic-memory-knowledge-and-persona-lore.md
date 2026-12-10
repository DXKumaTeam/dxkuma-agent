# ADR-0015 话题记忆：Knowledge（学习型）+ Persona Lore（声明型）共用触发注入引擎

> **移植自**旧规格 `docs/adr/0015-topic-memory-knowledge-and-persona-lore.md`（2026-12-05）。
> **定性**：保留（语义按下方底物差异改写；代码全部重写）。
> **底物**：Claude Agent SDK 回合、nonebot＋alconna/uninfo/all4one、无通道/CLI/常驻会话。

## 背景

research §A-8「话题记忆与回指」（P2）标了两个不同性质的缺口，本 ADR 只处理前半——话题记忆（回指消解另见
ADR-0016）。既有三因子召回（ADR-0009）在**会话起始**算一次 top-K 就冻结进稳定前缀（保 prefix-cache）；
长对话中途新冒出的相关话题，哪怕向量上强相关，也要等下一次快照刷新才能追加进 context——这是冻结快照架构
的结构性盲区，而不是三因子权重没调好。SillyTavern 式 lorebook（关键词/语义触发式注入）能补上"当轮反应"
这个能力，但落地前必须先厘清内容到底哪来——研究里"话题记忆"实际混了两种不同来源。

## 决策

- **拆两个独立内容来源，共用同一套触发-注入引擎**：
  - **Knowledge（知识）**：**per-chat_id**、系统自动学习。陈述性/指代性知识锚点（群黑话、术语、规则解释——
    "这个词/梗指代什么"），与技能（过程性、"怎么做事"）语义不同，不合并、不共用存储。
  - **Persona Lore（人设密要）**：声明、**全局**（不分 chat_id）。persona port 新增字段
    `lore: LoreEntry[]`，`LoreEntry {trigger_keywords[], content, priority:int=8}`。
  - 两者共用同一套 `trigger_keywords` 匹配算法与同一个**触发注入**prompt 区块，唯一差异是 entry 来源、
    有无 chat_id 作用域、排序权重字段名（见下）。
- **Knowledge 写入**：随 **Delta 压缩管线同一次 LLM 调用**顺带产出——该轮内容含"值得回召的独立知识点"即写，
  **不要求重复提及多次**（零新增 mention_count 状态跟踪，与画像/事件记忆同源同调用）。写入前用检索同一套
  匹配器查询该 chat_id 下是否已有同 trigger_keywords 的条目，命中则**合并更新**（LLM 融合新旧 canonical_meaning、
  importance 取大）而非追加新行。
- **触发匹配 = 纯关键词/字符串匹配（含轻量模糊，如同义词表）**，零 embedding、零 LLM 调用，`assemble_context()`
  时扫描当轮累积消息文本。**不上语义（向量）匹配**：语义匹配需要每轮多一次 embedding 调用，会挤占 embedding
  预算池、给前台回复路径（红线1至高优先级）加延迟，且当前无证据证明关键词版命中率不够。
- **注入位置 = 独立的第三个 prompt 区块「触发注入」**，与冻结快照、可变尾部并列但**不合并**：可变尾部语义是
  "用户显式纠正，权威覆盖"，触发注入语义是"背景软参考"，两种权重对模型不同，混装会稀释可变尾部原本干净的定义。
  触发注入同样不进冻结前缀、不进 prefix-cache（本轮才算出来的，无法预先冻结）。
- **注入上限**：命中按排序权重截断至静态 config 上限 `MAX_KNOWLEDGE_PER_TURN`（保守默认，数字待 QQ 真实数据
  标定，归阈值三层分类的静态层，ADR-0011）。排序权重两个来源用**不同字段名**——Knowledge 用 `importance`
  （LLM 写入时打分，1-10，与事件记忆同套机制），Persona Lore 用 `priority`（本仓手写声明，默认高值 8，
  不填则用默认）。字段名故意不同：数字来源本质不同（人工声明 vs LLM 推断），同名会让 `/why` 调试时分不清
  这条是谁判断"重要"的。
- **治理继承**：Knowledge 完整套用事件记忆既有治理——sensitivity 分桶（写入时 LLM fail-closed 打标 + 敏感封
  `source_ctx`）、忘记我命令**不清它**（视同长期记忆，与画像/事件记忆待遇一致，仅清短期上下文/checkpoint 不变）。
  Persona Lore 是本仓直接声明的静态内容，没有 LLM 写入判断环节，天然不适用 sensitivity 分桶（本仓对自己
  声明的内容负责）。
- **显式注记 ADR-0009 边界**："向量必备，无降级分支"仅约束**三因子语义召回路径**（画像/事件记忆/归档）；
  Knowledge 用纯关键词匹配、不进 Qdrant，**不算该原则的降级分支**——两者是不同检索语义（模糊排序 vs 确定性
  触发），本就不该同一套存储。见 ADR-0009 本 ADR 追加的更新注记。

## 拒绝了

- **折成三因子召回内部的 relevance 加权变体**（如关键词命中直接加权/置顶）：治标不治本——frozen snapshot
  在会话起始就冻结，结构上没法响应当轮新出现的关键词，无论怎么调权重公式都绕不开这点。
- **挂在技能（Skill）下的子类**：复用检索基础设施最省代码，但技能是过程性知识（怎么做事），话题记忆是
  陈述性/指代性知识（这个词指代什么），语义类别不同，硬塞会污染 CONTEXT.md 已经选定的"技能"术语边界。
- **挂在事件记忆下的打标变体**（`is_recurring_topic` 标记 + 复用 events 表）：省一张表，但检索语义根本不同
  （确定性关键词触发 vs recency×importance×relevance 排序召回），混一张表会让两种查询各自变复杂、互相牵制。
- **要求"被反复提及多次"才够格写入**（原始"话题(Topic)"提案）：需要新增跨会话 `mention_count` 状态跟踪机制；
  用户改口为"知识(Knowledge)"后确认范围更宽——单次 LLM 判断"值得记"即可写，复用既有 Delta 写入调用，零新状态。
- **语义（向量）匹配 或 关键词+语义双通道**：每轮多一次 embedding 调用，挤 embedding 预算池、给红线1前台
  回复路径加延迟；关键词版收益未被验证不足前不该先上更贵方案。
- **Knowledge 与 Persona Lore 各自独立引擎**：两者都是"关键词→内容→触发注入"同构逻辑，只是来源/作用域不同，
  分别造会重复几乎相同的匹配代码。
- **Persona Lore 与 Knowledge 同权重竞争**（本仓也填 1-10 `importance`）：抹掉"人工声明"与"LLM 推断"两种
  数字的来源区别，调试时分不清这条是谁判断重要的。
- **Knowledge 跨群/全局共享**：破坏 chat_id 已建立的语境隐私边界——一个群的梗不该神秘出现在另一个群，
  与「知情-gate」（ADR-0009）的既有原则冲突。
- **触发注入不设上限，全部命中都注入**：长期群聊 Knowledge 累积量不可控，某轮命中过多会撑爆触发块、
  稀释冻结快照本身的信息密度。
- **写入盲目追加，不查重**：同一 trigger_keyword 会被反复写入措辞不同的重复条目，污染检索结果、
  依赖读时排序截断掩盖问题而非从源头解决。

## 取代 / 关系

- **填补** research §A-8 话题记忆半（回指消解半另见 ADR-0016）。
- **扩** ADR-0001 persona port（新增 `lore: LoreEntry[]` 字段，七项不变）。
- **扩 + 明确边界** ADR-0009：新增 Knowledge 作为第三种结构化记忆对象（与画像/事件记忆并列，但不进 Qdrant）；
  显式注记"向量必备"只管三因子语义召回路径。
- **复用不扩**：红线2 fail-closed（Knowledge sensitivity 打标）、ADR-0010 忘记我仅清短期（Knowledge 视同长期）、
  ADR-0011 阈值三层分类（`MAX_KNOWLEDGE_PER_TURN`/`priority` 默认值归静态 config 层）。

## 备注（实现期跟进，不属本决策）

- `MAX_KNOWLEDGE_PER_TURN`、`priority` 默认值（暂定 8）具体数字按 QQ 真实场景实测标定。
- `trigger_keywords` 的模糊匹配规则（同义词表？前缀匹配？）、Persona Lore 是否需要比 Knowledge 更复杂的触发
  语法（正则/AND-OR 组合）留待实现期按本仓实际需求评估——当前两者共用同一套简单匹配器，够用为止。
- Knowledge 写入去重时"LLM 融合新旧说法"的具体 prompt 设计属实现细节。
- 决策快照（`/why`，ADR-0010）应记录本轮触发注入命中了哪些 Knowledge/Persona Lore 条目，复用既有决策快照基建。

## 更新（2026-07-09，见 ADR-0024）：习得贴纸复用写入治理，不复用触发注入

习得贴纸（对他人发送贴纸的多模态识别记录）复用本 ADR 的写入治理形状（per-chat_id、sensitivity fail-closed、
查重后合并/跳过），但**不进本 ADR 的触发-注入引擎**——习得贴纸服务"挑一个 ID 发 `send_sticker`"的目录查找，
不是"注入文本供模型阅读语境"，检索出口改用新增工具 `search_stickers(query)`。两者写入治理同源，消费出口
分道。详见 [ADR-0024](0024-learned-stickers.md)。

## 更新（2026-07-10 第三方项目对照 grill 第二轮）：日期临近触发 + 合并契约精确化

延续第三方项目对照第二轮（见 `docs/research/2026-07-10-other-projects-survey-2.md`）。两条独立更新：

- **触发引擎新增第二种触发模式——日期临近**：现有触发只有"关键词命中时注入"，新增"日期临近时注入"——
  Knowledge/Persona Lore 条目可以带一个可选 `date` 属性，`assemble_context()` 装配时检查是否有条目
  日期临近（如用户生日快到了、之前提过的重要事项日期临近）即触发注入。**明确定为声明性文本注入，不
  驱动情感态数值方程**——呼应 [ADR-0018](0018-temporal-awareness.md)"距上次交互"声明性-only 的既定
  默认，同一份边界哲学套用到这里。日期数据来自本仓（不是 core 自己能算的），不新开 port，只加一种
  触发条件到既有引擎。来源：Drivesoid 的结构化日历事件通道（生日/旅行/经期/考试/聚会），但旧实现
  采用声明性版本而非 Drivesoid 原本的数值耦合版本（Drivesoid 直接把这类事件当增量喂情感态方程，
  旧实现判定这类外部人生事件不该开情感态之外的第二输入源，见 [ADR-0005 本轮更新](0005-affective-state.md)）。
- **合并契约精确化——差异化保留而非隐含整体重写**：现有"命中则合并更新（canonical_meaning 融合+
  importance 取大）"的描述不够精确，容易被合并时的 LLM 调用图省事整体重写掉没被新信息触及的旧细节
  （如旧知识"豆豆是只猫，2岁，很粘人"，新信息只更新了年龄，不精确的合并可能把"很粘人"弄丢）。**显式
  补充合并契约**：合并时默认保留旧信息里没被新信息明确否定/取代的部分，只有被新信息实际覆盖的那一
  小块才算被取代（差异化合并，非整条替换）。仍是同一次 LLM 调用产出结构化输出，零新增字段/新增机制。
  来源：mochibot 的实体关系图谱 + 时效字段（`valid_from`/`valid_to`）想解决的真实问题（旧事实被新
  事实覆盖导致细节丢失），但判定不需要引入 mochibot 那套 typed graph 重装备——现有机制的合并契约
  精确化已经能吸收同样的价值。

两条更新均不改变本 ADR 既有的"两个独立来源共用同一套触发-注入引擎""不进 Qdrant"等核心决策。

## 更新（2026-08-14，issue #134）：合并契约落地——port 契约反转，LLM 差异化融合真正生效

origin/main 上 `knowledge.py::merge_knowledge` 此前是一句确定性字符串拼接（新说法不在旧说法
里就用"；"接在后面），过期事实与新事实并列单调堆积，且合并逻辑活在存储层、发生在 LLM 调用
返回**之后**——这个位置本身就使"仍是同一次 LLM 调用产出结构化输出"（2026-07-10 更新节）无法
成立：存储层根本没有渠道在写入前把已有 `canonical_meaning` 喂给同一次压缩 LLM 调用，"融合"
就只能靠机械字符串操作近似。issue #134 把合并决策从存储层上提到编排层（`delta.py`），落地
2026-07-10 更新节定的差异化保留契约：

- **压缩前预筛**：`_compress_one_chat` 先 `storage.get_knowledge(chat_id)` 读该 chat 全部
  已有 Knowledge，用触发注入既有的 `trigger_injection.match_and_rank`（本 ADR"决策"节定的
  同一套关键词匹配器）对当轮 delta 原文预筛出相关子集，作为 `current_knowledge` 喂给同一次
  Delta 压缩 LLM 调用（`_build_prompt` 新增"已知话题记忆"输入块，形状同既有的"已知画像"块）
  ——LLM 因此能看到旧含义，写出真正差异化保留（而非猜）的完整融合 `canonical_meaning`。
- **查重决策留在关键词交集，不给 LLM 一个"合并目标 id"字段**：实现前一版设计考虑过给
  `_EXTRACT_MEMORIES_TOOL.knowledge[]` 加"合并目标 entry id"出口，让 LLM 显式指认要更新
  哪一条——三路独立对抗校验推翻了这个方向，理由有二：(1) 直接撞上本 ADR 2026-07-10 更新节
  明文"仍是同一次 LLM 调用产出结构化输出，**零新增字段/新增机制**"——这条约束当时是为差异化
  保留契约本身写的，但同样覆盖"要不要为了合并目标识别新开一个字段"这件事；(2) `write_
  knowledge` 本就无条件做 `find_matching_entry` 查重（"拒绝了"节"写入盲目追加，不查重"），
  让 LLM 的判断结果失效时退回同一套关键词匹配兜底，等于新机制的"失败路径"与"不加这个机制"
  完全等价，只是多了一次"LLM 编造/搞错 id 时怎么办"的防御性代码，用更粗的机制（关键词交集）
  去否决更精确的判断（LLM 显式指认）方向也反了。**最终形状**：合并目标继续 100%由
  `find_matching_entry`（候选自己的 `trigger_keywords` 与该 chat 全部已有条目比对，**不是**
  只比对预筛喂给 LLM 看过的那个子集——子集会被 `max_items` 截断，只查子集等于查重形同虚设）
  决定；LLM 只负责借助"已知话题记忆"提示写出更准的 `trigger_keywords`（自然复用/扩展旧关键
  词）与差异化保留的完整 `canonical_meaning`，不负责"这是不是同一话题"这个判断本身。
- **port 契约反转**：`KnowledgeStoragePort.write_knowledge` 不再"内部负责查重合并"——
  `KnowledgeCandidate` 新增 `target_id: str | None` 字段（**纯 Python 内部字段，不是 LLM
  schema 输出**，由编排层跑完 `find_matching_entry`/`merge_knowledge` 后填入），存储层收到
  非 `None` 的 `target_id` 就按 id 更新四个可变字段，`None` 就插入新行，不再自己判断"新建
  还是更新"。`find_matching_entry`/`merge_knowledge` 两个纯函数本身未删除、仍在 `knowledge.py`
  ——只是调用点从存储层（`storage.py`/`sent_log.py`）搬到编排层（`delta.py`），满足 ADR-0009
  "合并候选内容不能被默默丢弃"的机械兜底纪律要求"保留"的字面约束。
- **`merge_knowledge` 的 `canonical_meaning` 逻辑跟着换挡**：不再猜"新旧说法怎么拼"，改为
  信任 `candidate.canonical_meaning` 已经是差异化保留后的完整融合结果（因为产出它之前 LLM
  已经看过旧含义）——只有候选给出空 `canonical_meaning`（解析异常等明显失败情形）才退回升级
  前"保留 `existing` 原样不动"的行为，防止一次异常把整条已有知识的旧内容也一并清空。
  `trigger_keywords` 取并集、`importance` 取大、`sensitive` 粘性三条机械合并规则不受影响。
- **人设漂移守护判定对象裁决**：送去 `judge_and_maybe_veto` 的仍然是 `candidate.
  canonical_meaning`——即将写入存储、以后会被触发注入进 prompt 的那份内容（如果是对已有条目
  的更新，这份内容此时已经是差异化保留后的完整融合结果，含大量此前已经通过判断的旧内容）。
  不改判"新增了什么"：`persona_drift_guard.py`/`drift_veto.py` 的既有接口契约本就是"候选
  描述应该等于通过后会被落库的内容"，且本次给 schema 加的出口只有一个 `canonical_meaning`，
  没有另开"新增部分"字段可判。代价是随 Knowledge 条目规模增长，合法小幅更新被整体判否拦下
  的概率会累积上升——但判否不影响存储里的旧内容（`write_knowledge` 判否时根本不被调用，旧
  条目原样保留），只是这次更新不生效、下一轮对话重提可重试，接受这个代价而非为了规避它单独
  设计"只判新增部分"的方案（那需要新开一个 schema 字段，同样撞上"零新增机制"的约束）。
- **`skill.py::merge_skill` 显式不动**：该函数与 `SkillStoragePort` 的 docstring 明确写着
  "查重合并复用 Knowledge 的模式"——这句引用的是升级前那套确定性拼接近似，本次只升级
  `knowledge.py` 侧，`skill.py` 继续停留在旧机制，两者查重合并的具体实现从此分道，design.md/
  CONTEXT.md"技能自改进"词条"复用 ADR-0015 Knowledge 查重合并模式"这句需要读成"复用的是
  升级前的机械版本"，不是本次落地后的 LLM 差异化融合版本。
- **不碰 ADR-0028 媒体路由边界**：`DeltaCompressor` 那次 LLM 调用的输入端仍然只喂文本
  （新增的"已知话题记忆"块是纯文本渲染），未接入 `MediaRef` 多模态内容块。

## 更新（2026-08-17，issue #101 文档批）：日期临近触发——尚未实现

上一条 2026-07-10 更新节引入的"日期临近"触发模式（Knowledge/Persona Lore 条目可选带
`date` 属性）截至本次核实（2026-08-17）**尚未实现**：`旧包/
knowledge.py::KnowledgeEntry`/`persona.py::LoreEntry` 均无 `date` 字段，
`trigger_injection.py::match_and_rank` 只做关键词字符串匹配，`runtime_loop.py::
_triggered_injection` 没有任何检查条目日期临近的分支。设计归属不变：它是触发注入
区块的**第二种触发条件**，产出声明性文本、不驱动情感态方程、**不抬主动开口优先度**；
`date` 由 提供，core 不自算。未实现的现状原因是目前没有 提供 `date`。

> **2026-12-10 复核**：已落地——`KnowledgeEntry.date` 解析与 `memory/trigger.py::_near`
> 日期临近分支均在，见 [gaps.md](../gaps.md)。

## 更新（2026-12-09，本仓实现）：日期临近触发落地

2026-07-10 更新节定的"日期临近"第二种触发模式在本仓实现，声明性-only 边界不变：

- **条目字段**：`KnowledgeEntry` 增 `date: date | None`；commit 工具 knowledge schema 增可选
  `date`（ISO `YYYY-MM-DD`，描述提示生日/纪念日/约定日子）。`commit_parse._date` 解析，坏值
  落 `None`（不 fail 整条）。写入合并时 `date=k.date or row.date`（新值覆盖，缺省保留旧值）。
- **触发**：`trigger.match` 增 `now`/`window_days` 入参，条目 `date` 与今日相差
  `≤ window_days` 天即命中，无需关键词；关键词命中与日期命中对同一条目只产出一条。窗口归
  ADR-0011 静态 config 层 `DXKUMA_KNOWLEDGE_DATE_WINDOW_DAYS`（默认 3，`≤0` 关闭日期触发）。
- **Persona lore**：声明配置条目同样可带 `date`，入口解析后与 Knowledge 共用同一匹配器。
- **不做数值耦合**：只进触发注入区块，不改情感态方程、不抬主动开口优先度（维持 2026-07-10
  更新节裁决）。

## 底物差异（本仓）

- Knowledge per-chat、Lore 全局；关键词触发、差异化合并、日期触发、cap、敏感分桶不变。
- 写入并入 commit 负载，合并前查重。

## 落点

- 模块：`memory/{knowledge,lore}.py`
- 测试：`tests/memory/test_knowledge.py`
- 迁移门：2
