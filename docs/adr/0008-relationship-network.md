# ADR-0008 关系网：保留两层网 + 采纳关系多轴

> **移植自**旧规格 `docs/adr/0008-relationship-network.md`（2026-12-05）。
> **定性**：保留（语义按下方底物差异改写；代码全部重写）。
> **底物**：Claude Agent SDK 回合、nonebot＋alconna/uninfo/all4one、无通道/CLI/常驻会话。

## 背景

旧 ADR-0009 定关系网为两层（显式声明边即 fact + 隐式同群/同事件共现查询时派生）、不上图子系统、
知情-gate 统一原则、注入分档（显式边+同事件自动、同群 `lookup_relation` 按需）、warmth 加权排序。
研究 A-6 提出把 agent↔user 从单一 warmth 扩为多轴。本轮"全部重新 grill"下再确认。

## 决策

- **保留 旧 ADR-0009 全部结构**：两层关系网、不上图（1-hop 主力 + 递归 CTE ≤2 或 `lookup_relation`）、
  知情-gate（敏感数据私聊例外 ⇔ current 是某知情者私聊）、注入分档 + 独立封顶。
- **agent↔user 关系扩为四轴（A-6）**：`familiarity`（互动次数/时长客观派生，不靠 LLM）、`trust`（门控自我披露
  深度）、`affinity`（≈旧 warmth，注入排序键）、`tension`（近期冲突，自然衰减防记仇）。**4 轴封顶防膨胀**；
  排序键从单 warmth 换成 affinity，其余轴服务语气/门控/披露。

## 拒绝了

- **保 0009 原样（单 warmth）**：最省，但关系维度扁平，信任/张力无建模，自我披露深度无门控。
- **简化 0009**（去隐式共现或 warmth 加权）：更好调试，但丢"熟人关系更上心/同事件连点"活人感——用户当初正是
  推翻"正交、亲密度只管语气"选了加权，不应回退。

## 取代

保留并扩展 旧 ADR-0009。关系亲密度慢变量从 [0005](0005-affective-state.md) 情感态分置到此（易变情绪 vs
慢变关系，两个时间尺度不混）。多轴客观派生优先，减少 LLM 主观打分漂移与成本。

## 更新（2026-07-06，情感模型选型 grill 联动）：与慢情感态的重叠排查 + 作用域细化

情感模型选型 grill 新增了"慢情感态"层（per-user + per-group，天级，valence/energy/dominance，见
[ADR-0005 本轮更新](0005-affective-state.md)），与本 ADR 的关系多轴有潜在重叠，逐条排查：

- **affinity vs 慢情感态.valence(user)**：两者数值上大概率高度相关（都近似"对这人有多 warm"）。
  **考虑过合并**（排序键直接读 slow_valence(user)，省一套参数），**用户否决**：affinity 要的是一个
  更稳、不因一两天情绪波动就回落的**长期累积量**，慢情感态是连续衰减、更易受近况影响的中时标量，
  两者时间尺度不同，**保留独立**，接受潜在数值相关性/未来可能漂移不一致的代价——真被数据证明冗余
  再收敛，不凭猜测先合并。
- **慢情感态.dominance(user) vs trust**：两者都隐含"对这人有多敢强势/自我暴露"。**考虑过不对称
  方案**（per-user 慢情感态降 2 维去掉 dominance、per-group 保 3 维，因为群没有对应 trust 可重复），
  **用户否决**，两个作用域对称保 3 维，同样是"数据没证实冗余前不先合并"的取向。
- **tension**：与"慢情感态低谷"排查后判定**不重叠**——tension 专门标记"这是冲突导致的"，慢情感态
  是全部互动的混合平均（用户单纯倾诉心情不好也会拉低它，但那不是冲突），两者回答不同问题，均保留。
- **作用域细化**：`familiarity/trust/affinity/tension` 显式定为 **per-persona + per-user**（此前
  只写"agent↔user"，隐含单人设）。现只有迪拉熊一个人设时行为不变，为未来多人设预留：同一用户与不同
  人设的关系轴各自独立，不跨人设共享。

## 更新（2026-07-08 第三方项目对照 grill）：trust 轴输入信号

对照第三方项目 kimi-core（AGPL-3.0-or-later）的 `depth-judge`（专门 LLM 二分类器判断"自我展露 vs
流水账"）设计后明确否决其路径——与本 ADR"多轴客观派生优先，减少 LLM 主观打分漂移与成本"的既定
原则相悖。`trust` 的更新改为**复用 Delta 压缩管线已有的 `sensitive`/`sensitive_category` 打标**
（[ADR-0009](0009-memory-engineering.md)，写入时 LLM 打标本就发生，零额外调用）作为"自我展露深度"
的代理信号——命中 sensitive 的对话内容对 trust 的正向贡献权重高于普通闲聊。**不新增 depth-judge
式专门调用**。

### 拒绝了（本轮追加）

- **depth-judge 式专门 LLM 二分类器**（kimi-core）：会重新引入本 ADR 明确要减少的"LLM 主观打分"，
  且是额外调用，成本/漂移代价不划算，用既有 sensitive 打标已够代理。

## 更新（2026-07-10 MemPalace 项目对照 grill）：familiarity 增长按自然日边际递减

对照 MemPalace `dynamics.py` 的连接强度模型（Hebbian 共同访问强化 + Ebbinghaus 指数衰减 + **Cepeda
间隔效应**——同样次数的强化，分散发生比扎堆发生带来更强的抗衰减稳定性，详见
[docs/research/2026-07-10-mempalace-survey.md](../research/2026-07-10-mempalace-survey.md)）。核实后
判定**完整三件套嫁接不上**：`familiarity`/`trust`/`affinity` 三轴目前都只封顶、不衰减（唯一显式"自然
衰减"的是 `tension`，而且方向是"防记仇"而非"忘记熟悉度"），MemPalace 的"稳定性"概念只在"存在衰减"时
才有意义——照搬等于要先给这三轴引入一个旧规格从未做过的衰减决定，再叠加间隔效应调它的衰减速度，两层
新决策叠加超出"借鉴一个点子"的范围，不采纳完整版。

但间隔效应背后的洞察可以脱离"衰减速度"单独用在**增长侧**：同样总互动量，一次性扎堆刷屏 vs 分散在
不同天，不该带来同样的 familiarity 增量。这与旧规格已采纳的"重复同向刺激衰减"（快情感态 delta 按
时间窗内同类刺激打折防刷好感，见 [ADR-0005](0005-affective-state.md) 2026-07-10 更新）是同一个精神
在防同一类问题（防"量"冒充"质"），只是那条决策的范围此前锁定在快情感态，没覆盖 familiarity 的增长。

**决策**：familiarity 的客观派生增量按**自然日分桶**——同一天内的互动对 familiarity 的边际贡献递减，
不同天的互动始终按满额计。零 LLM（familiarity 本就纯客观派生，不像快情感态那样借道 Delta 压缩的 LLM
分类打标）、零新状态字段（用现有互动时间戳即可分桶计算）、**不引入衰减概念**——trust/affinity/tension
现状不变，本次只动 familiarity 的增长函数，不新增衰减。

### 拒绝了（本轮追加）

- **MemPalace 原版 Hebbian strength + Ebbinghaus decay + Cepeda stability 完整三件套移植**：需要先给
  familiarity/trust/affinity 引入此前没有的衰减机制才有意义，超出借鉴范围，见上。

## 更新（2026-07-13，issue #36 实现反馈）

issue #36 落地本 ADR 全部决策面（两层网+知情-gate 沿用旧 0009，四轴新增），实现期内两处修正

- 一处需要作者确认的口径分歧，记在这里：

* **隐式关系此前只在测试里被验证，生产从未真正调用**：`lookup_relation`/`get_known_chat_ids` 在
  code review 前只有单测覆盖，`RuntimeLoop.run()` 从未实际调用，AC1"隐式同群/同事件共现查询时派生"
  形同虚设。补了 `gather_implicit_relations()`，在每轮组装冻结快照时对当轮批次里共现的发言人对
  做一次隐式关系查询，结果喂进 `render_relationship_snapshot(..., implicit_pairs=...)`；已有显式边
  的用户对不重复渲染隐式行（显式优先）。
* **Delta 压缩重跑会无限堆积重复关系边**：`run_delta_compression_cycle` 原实现每次压缩循环都无条件
  `write_relationship_edge`，同一对用户被反复提及会在存储里堆出大量内容相同的边。改为写入前先按
  `(user_a_id, user_b_id)` 查已有边，命中且 `label` 相同则跳过；`label` 不同（如"同事"与"室友"）
  仍分别保留——同一对用户允许并存多条不同标签的边，只去重完全重复的声明。
* **familiarity 的 `interaction_date` 曾读墙钟**：`RuntimeLoop.run()` 最初用 `datetime.now()` 作为
  分桶用的互动日期，与 ADR/AC 反复强调的"不读墙钟，用消息自身时间戳"原则不符（尤其在批处理/重放
  场景下，墙钟时间与消息实际发生时间可能不是同一天）。改为按发言人分组、取该发言人在本批次内最新
  一条消息的 `.time` 作为 `interaction_date` 输入。

**待作者确认的口径分歧（AC5"零新增状态字段"）**：AC5 原文"familiarity 分桶逻辑零新增状态字段
（用现有互动时间戳计算）"，本 ADR 此前的更新也写"零新状态字段（用现有互动时间戳即可分桶计算）"。
实现时检查过 `RelationshipAxesModel`（本 ticket 新建的表）——除四轴标量外，并**没有**任何已存在的
"最近一次互动时间"列可复用（`tension_updated_at` 语义是"最近一次冲突"，None 表示"从未记录过冲突"，
不等价于"最近一次互动"，两者混用会让 tension 衰减在无冲突但高频聊天时被错误地不断重置）。据此在
`RelationshipAxesModel` 新增了 `familiarity_last_date`/`familiarity_same_day_ordinal` 两列，作为维持
"同一天边际递减、不同天满额计"这个分桶语义所需的最小状态——**读的解释是**"零新增状态"约束的是不为
此另建一张独立的互动日志表（那样才是真正的"新增状态"规模），这两列本身就是分桶状态自身而非额外日志；
但这仍然是字面意义上的"新增字段"，与 AC5/本 ADR 原文的字面表述有出入，未单方面改写 AC5 或 CONTEXT.md
的"关系亲密度/关系多轴"条目——按 `docs/agents/domain.md` 的"发现 ADR 冲突时应显式标记而非静默绕过"
原则记在此处，留给下一次 grill 或作者确认这个解读是否就是原意，或该改成别的最小化方案。

权威代码落盘：`relationship.py`（`RelationshipAxes`/`FamiliarityBucketState`/
`RelationshipAxesRecord`/`gather_implicit_relations`/`record_familiarity_interaction`/
`record_trust_disclosure`/`decayed_axes` 等）+ `delta.py`（`run_delta_compression_cycle` 关系边
去重）+ `runtime_loop.py`（`RuntimeLoop.run()` 内 familiarity/trust/tension 驱动 + 隐式关系收集 +
`latest_message_time_by_sender`）+ `storage.py`/`sent_log.py`（`RelationshipAxesModel`/
`RelationshipEdgeModel` 及内存态实现）。测试：`tests/test_relationship.py`、
`tests/test_relationship_storage.py`、`tests/test_runtime_loop.py`、
`tests/test_delta_compression_cycle.py`。全量 381/381 passing，pyright 干净（1 条无关既有告警
未动）。

**`gather_implicit_relations` 这一段记录已被 issue #114 取代**——上面这个函数与它描述的"每轮
自动查询"行为已删除，见下一节。

## 更新（issue #114）：2026-07-13 那次是无意推翻，本次恢复注入分档 + 新建按需工具 + 独立封顶

本 ADR"决策"节与背景引用的 旧 ADR-0009 原文明确写的是**注入分档**：显式边 + 同事件共现
**自动**，同群关系走 `lookup_relation` **按需**——三种数据源里只有"同群共现"这一档设计成按需
查询,不进每轮自动组装。2026-07-13 那次更新（见上一节）为了"补上隐式关系从未被生产代码真正调用"
这个缺口，选择把它接成 `_full_frozen_snapshot`/`_run_event_driven_turn` 每轮自动查询——这是把
"该修的缺口"（从未调用）与"该恢复的分档"（自动 vs 按需）弄混了：接上调用没错，接成自动档不对，
是一次无意的推翻，不是重新拍板。诊断依据：该实现落地时，`_run_event_driven_turn` 的
`sender_ids` 至多 1 个 id（`[subject_id] if subject_id else []`），`gather_implicit_relations`
开头 `len(unique_ids) < 2` 即返回——这条调用点本身在那次实现里就是**空转**，从未真正查询过任何
东西，侧面印证当时接线时没有真正校验过"这一档到底该不该自动"这个问题。

**本次落地**：

- **摘除两处自动调用**：`_full_frozen_snapshot`（`run()`/`run_callback()` 两个入口共用）与
  `_run_event_driven_turn`（后者本就空转，摘除零行为变化）。`gather_implicit_relations` 函数
  本身因此再无生产调用方，直接删除（不是改造成批量路径——新工具是单对查询语义，批量列表返回值
  的形状没有消费者）。`render_relationship_snapshot` 的 `implicit_pairs` 参数与对应的
  `implicit_lines` 渲染段同步删除——那段渲染逻辑的唯一输入源没了，留着是死代码。
- **新建 core 原生工具 `lookup_relation(user_a_id, user_b_id)`**：恢复 旧 ADR-0009 原定的
  "同群 `lookup_relation` 按需"这一档，同 `search_stickers`/`search_memory` 一样不经工具港、
  计入 `run_limit`；恒可见（不受渐进解锁/能力位门控——关系轴/显式边本来就无条件渲染进冻结快照，
  按需查询同一份数据不该比自动注入更严格）。判定逻辑复用 `relationship.py` 已有的
  `lookup_relation`/`has_implicit_relation`/`RelationInfo` 纯函数，但**存储读取方法与自动路径
  不同**：自动路径走 `gather_relationship_edges`/`storage.get_relationship_edges`（按 sender
  批量取全部边），这个工具走 `storage.lookup_relationship_edge`/`get_known_chat_ids`（按用户对
  精确查一条）——只是概念上同一份底层数据，不是共用同一次存储读取（早先版本这里的措辞不准确，
  两轴 review 订正）。知情-gate（`is_relationship_edge_visible`）在这个工具里同样生效：查到但
  对当前 chat 不可见的显式边，退回隐式共现判断而不是直接暴露——主动工具调用不能绕过被动注入
  已经守住的敏感数据闸。返回值只报 `label`，不回传 `sensitive`/`source_ctx` 这类知情-gate内部
  治理元数据，避免"可见但知道它被标记敏感"这种隐性信息泄漏。
- **独立封顶**：新增静态 config `DXKUMA_MAX_RELATIONSHIP_LINES_PER_TURN`（默认 10），穿
  `RuntimeLoopConfig` 只接上 `render_relationship_snapshot`（截断渲染的显式边行数，**在知情-gate
  过滤之后**截断——先决定可见性再取前 N 条）。**`gather_relationship_edges` 不截断**：两轴
  review 抓到早先版本让它也按同一个上限截断一次，而它不知道 `current_chat_id`、没有能力做
  知情-gate 过滤——两层复合后，一条来自别的 chat、对当前 chat 不可见的边可能在 gather 层就抢占
  了截断名额，导致最终渲染的可见边数少于上限，即便系统里还有更多真正可见的边。这正是"封顶多少条
  取决于恰好有多少条不可见，结果不确定"本身要避免的问题，只是发生在 gather 层而非最初以为的
  render 层——按知情-gate 过滤可见性之后再截断，唯一安全的位置只有 `render_relationship_snapshot`
  一处。这一项与 agent↔user 四轴状态本身天然有界（per-turn 不超过唯一发言人数）无关，只管显式边
  这一段；也刻意不与画像注入的无界策略合并——[ADR-0009](0009-memory-engineering.md) 对画像的
  治理方向是自然遗忘曲线，明文否决硬上限，本项方向相反。

**不改动**：显式边 + 同事件共现仍然自动（`gather_relationship_edges` 的拉取+去重逻辑本身一行
未动）；四轴状态的驱动/衰减公式（`record_familiarity_interaction` 等）不受影响；"待作者确认的
口径分歧"（AC5"零新增状态字段"那条）不在本片范围，仍待后续处理。

测试：`tests/test_relationship.py`（`render_relationship_snapshot` 的封顶用例，含"封顶在知情-gate
过滤之后生效"的顺序守卫）、`tests/test_lookup_relation_tool.py`（新工具的 handler 级测试，含
知情-gate/自查/空参数/非字符串类型校验）、`tests/test_runtime_loop.py`（两条原"自动注入隐式关系"
测试改造进 `test_lookup_relation_tool.py`，同一条断言换成主动工具调用触发，不是静默删除；新增
`test_invisible_edges_do_not_steal_the_cap_from_visible_ones` 端到端复现上面那个复合截断 bug，
只有跑完整 gather→render 流水线才抓得到，单独测任一函数都测不出）。经两轴 review（Standards+Spec
轴，sonnet）+ 对抗性复核，4 处发现（复合截断 bug、handler docstring 失实、两处弱断言、参数类型
校验偏离既有 `isinstance` 模式）均已修复。全量 1588 passing，ruff 干净，全部新守卫（含修复后的
复合截断场景）均过变异测试验证。

## 更新（2026-08-14，issue #126）：affinity/tension 双轴驱动落地 + 订正一处归属描述

`affinity`（≈旧 warmth，注入排序键）与 `tension`（近期冲突，自然衰减防记仇）驱动函数此前在
生产里零调用点——两轴恒 0.0，"warmth 加权排序"退化成插入顺序，"紧张"恒渲染 0.00，"自然衰减
防记仇"整条兑现路径一次都走不到。`familiarity`/`trust` 两轴已驱动，边界收敛纯函数
（`apply_affinity_delta`/`apply_tension_conflict`）issue #36 就已落地，只是从未接上产出方。

**订正"issue #36 实现反馈"节"权威代码落盘"段一处归属描述**：该段把 trust 驱动归给
`runtime_loop.py`（"`runtime_loop.py`（`RuntimeLoop.run()` 内 familiarity/trust/tension
驱动……）"），但 `record_trust_disclosure` 全仓仅有的两个生产调用点实际都在 `delta.py::
_compress_one_chat`（候选命中 sensitive 时、事件命中 sensitive 时各一处），不在
`runtime_loop.py`——`runtime_loop.py::RuntimeLoop.run()` 只驱动 familiarity（`record_
familiarity_interaction`），trust 的接线点从一开始就在 `delta.py`。同一段落"tension 驱动"
的表述同样不准确：截至本次之前，`RelationshipAxesRecord.tension_updated_at` 全仓没有任何
写入点（只有 `decayed_axes` 两处读），tension 衰减公式路径从未被真实数据触发过——那段描述
的"tension 驱动"更准确的说法是"tension 的读侧衰减惰性计算已接进 `gather_relationship_axes`
（`runtime_loop.py` 消费），但产出方尚未接线"，不是"驱动"已完整落地。原段落文字不改（同本文件
既有先例，如上方"两轴 review 订正"注记），归属以本节为准。

> **2026-12-10 复核**：产出方已接（`speaker_conflict`、`write.py:587` 写 `tension_updated_at`）；
> 读侧衰减已在同日后段落地（`memory/relationship.py`、`SqlMemory.axes`），见 [gaps.md](../gaps.md)。

**affinity（issue #126，改动面比原估计小得多——信号已在库里）**：

- **不需要新 LLM schema 字段**：`speaker_polarity`（issue #94 已产出的逐发言人互动极性）就是
  affinity 需要的"本批互动的亲和倾向"信号，与慢层 per-user valence 共用同一份原始信号。
- **新增驱动函数 `relationship.py::record_affinity_interaction`**（仿 `record_trust_disclosure`
  的"读现值→算新值→写回"三段式，纯函数换成 `apply_affinity_delta` 的有符号 delta 制），接入
  `delta.py::_compress_one_chat`——与慢层 valence 更新相邻但**独立**的一段循环，不依赖 `valence`
  是否接线（`speaker_polarity` 是否为空是唯一的门槛，空字典时循环零次迭代，天然不多打一次
  存储读写）。
- **A 型陷阱钉住**：本 ADR 上方"更新（2026-07-06……）"节否决的是"排序键直接读 slow_valence(user)"
  这个**合并方案**本身（"affinity 要的是一个更稳、不因一两天情绪波动就回落的长期累积量"），
  不是禁止两者共用同一个原始输入信号——affinity 仍是独立存储（`RelationshipAxesModel.affinity`
  列）、独立累积（无衰减，只受 `apply_affinity_delta` 的有界 delta 驱动），满足决策要求。
- **新增 config**：`DXKUMA_AFFINITY_POLARITY_SCALE`（默认 0.05，`DXKUMA_AFFINITY_BOUND` 已在
  issue #36 落地，不重复新增）——刻意远小于 `DXKUMA_VALENCE_POLARITY_SCALE`（0.3）：affinity
  没有衰减机制，系数太大会让单次对话的极性摆动主导这个本该缓慢移动的长期排序键。
- **非空转测试**：`test_users_are_ordered_by_affinity_descending`（`test_relationship.py`）
  早已直测 `render_relationship_snapshot` 排序纯函数本身；本次新增
  `test_the_sort_key_actually_reorders_with_real_nonzero_affinity`
  （`test_delta_compression_cycle.py`）覆盖**整条**从 LLM 抽取到落库到渲染的管线，用真实非零、
  彼此不同的 affinity 值驱动排序确实换序——不是"渲染函数本身能排序"这条早已过关的断言。

**tension（issue #126，本组唯一真需要新 LLM schema 字段的）**：

- **新增独立冲突信号字段 `speaker_conflict`**（逐发言人，`[0,1]`）：与既有 `interaction_
  polarity`/`speaker_polarity` 明确区分语义——"是否存在冲突/对立/争执"这件事本身，不是"心情
  好坏"（本 ADR 上方"tension 与慢情感态低谷不重叠"这条排查结论的直接延伸：单纯倾诉心情不好
  不算冲突，真实的争执/对立才算）。解析函数 `_parse_speaker_conflict` 完全照抄 `_parse_
  speaker_polarity` 的 fail-closed 模式（缺失整条跳过，不补中性 0；给了但非法则钳制到 `[0,1]`）。
- **新增驱动函数 `relationship.py::record_tension_conflict`**（仿 `record_trust_disclosure`
  的"读现值→算新值→写回"形状，纯函数换成 `apply_tension_conflict`），接入 `delta.py::
  _compress_one_chat`（与 affinity 驱动相邻的另一段独立循环）。**写回时一并把 `tension_
  updated_at` 戳成调用时刻的 `now`**——`decayed_axes` 的"为 `None` 则跳过衰减"短路意味着不写
  这个字段，`decay_tension` 那条自然衰减路径会继续从未被真实数据触发过，"自然衰减防记仇"这条
  AC 会形同虚设。`now` 由 `run_delta_compression_cycle`/`_compress_one_chat` 既有的 `now`
  参数原样传入，驱动函数本身不读墙钟（ADR-0010 核心逻辑与调度驱动分离，同 `gather_
  relationship_axes`/`decayed_axes` 既有做法）。
- **不复用极性信号**：`speaker_polarity` 再怎么正面/负面都不推动 tension——两个信号源严格
  独立，新增回归测试 `TestTensionIsBumpedFromSpeakerConflict::test_a_positive_polarity_
  batch_does_not_bump_tension` 一类的负向断言钉住这条边界。
- **新增 config**：`DXKUMA_TENSION_CONFLICT_GAIN`（默认 0.3，`DXKUMA_TENSION_CAP`/`DXKUMA_TENSION_HALF_LIFE_SECONDS` 均已在 issue #36 落地，不重复新增）。

**"4 轴封顶防膨胀"文档核对（issue #126 AC 验收清单，无独立改动面）**：回读 `CONTEXT.md`
"关系亲密度/关系多轴"条、`docs/design.md`"关系多轴（ADR-0008）"条、本 ADR"决策"节第 2 条，
三处"4 轴封顶"字面均指"四个关系轴（familiarity/trust/affinity/tension）各自有独立数值上限"
这一状态量纲约束，与 issue #114"独立封顶"（`DXKUMA_MAX_RELATIONSHIP_LINES_PER_TURN`，显式边
渲染进冻结快照的**行数**上限，注入侧机制）是两件不同的事——两者字面都用"独立封顶"这个词组，
但所指对象不同，本次核对确认现有措辞未混淆两者，无需改动。

测试：`tests/test_relationship.py`（`TestRecordAffinityInteraction`/`TestRecordTensionConflict`
两个驱动函数的读写往返、累积、tension_updated_at 锚点覆盖）、`tests/test_delta_compression_
cycle.py`（`TestAffinityIsBumpedFromSpeakerPolarity`/`TestTensionIsBumpedFromSpeakerConflict`
端到端接线，含上述非空转排序测试与"极性不推动tension"负向测试）。全量 1763 passing，ruff 干净。

**两轴 review 订正**：`record_tension_conflict` 最初实现无条件把 `tension_updated_at` 戳成
`now`，即便 `delta` 为 0（`speaker_conflict` 给了 `conflict=0`——模型明确判断"这批没有冲突
迹象"，与没提这个人不同）。Spec 轴复核用具体数值复现：tension=0.8 在真实冲突后 3 小时被判定
一次 `conflict=0`，若无条件推锚点，6 小时后（一个半衰期）只衰减到 0.8*0.5^0.5≈0.566，而不是
正确的 0.4——一次"确认无冲突"的评估反而让紧张状态多保留了约 40% 的相对幅度，与"自然衰减防
记仇"的立意相反。已改为 `delta == 0.0` 时锚点原样保留（`apply_tension_conflict` 对该情形
本身也是数值 no-op，语义一致），新增 `TestRecordTensionConflict::test_a_zero_delta_does_not_
move_the_anchor` 用同一组数值钉住。

## 更新（2026-08-21，全ADR设计合理性对抗审查）：两处问题

经独立agent对抗式反驳后确认两处：

**① trust 轴归因方向性 bug**：trust 的更新信号（复用 Delta 压缩管线的 sensitive/sensitive_category
打标）按事实的 `scope_id`（主体）或事件的 `participant_ids`（涉及者）归属，不按"是谁向 bot
透露的"归属——谈论第三方隐私（八卦）会把 trust 加分算给这个从未对 bot 说过话的第三方，而不是
真正做出披露行为的发言人。trust(X) 门控的是机器人自己要不要对 X 敞开心扉，这是互惠模型，
必须反映"X 自己袒露过多少"，不是"机器人从别人那听说了多少关于 X 的事"。**处置：开修复票，
追踪于 [issue #181](https://code.srcz.one/ProjectKuma/arise/issues/181)。**

**② familiarity/trust/affinity 三轴"只封顶、永不衰减"从未被独立论证过合理性**：唯一两次
相关讨论——2026-07-06 节的论证范围只支持"不该像慢情感态那样对短期波动敏感"这个更弱的结论，
却被当成"永不衰减"的依据；2026-07-10 MemPalace grill 节用"完整移植超出借鉴范围"这个与"该不该
衰减"无关的理由把问题整个搁置，从未正面回答"关系是否该随长期疏远变淡"这个问题。项目从未
真正部署过，无真实长期使用数据支撑衰减参数标定，本条只如实记录这个缺口，不排期实现。

> **2026-12-10 裁定**：familiarity 衰减、trust/affinity 不衰减，理由见本文件 2026-12-10 节。

## 更新（2026-12-10，重建版落地）：#181 trust 归因改记说话人

- `FactEntry` 增可选 `speaker_id`（commit 工具 schema 同步，描述明确"谈第三方隐私必须填
  说话人"）；信任加分记 `speaker_id`，缺省才回退主体 `user_id`，保持旧行为。
- familiarity 仍记事实主体；信任与熟悉度从此可以落在不同人身上。
- `_axes` 拆成 familiarity 专用的 `_axes` 与 `_trust`，两条更新各自选目标。

## 更新（2026-12-10）：tension 读侧惰性衰减落地

补上 2026-08-14 节留下的"写作在、读者无"：`tension_updated_at` 此前无任一读取点。

- 新增纯函数 `memory/relationship.py::decayed_tension`：按距上次冲突的时间做半衰，往 0 折；
  `SqlMemory.axes` 在读取时应用，写库仍保留原值。无 `tension_updated_at` 不衰减（旧行行为不变），
  时间戳在未来按年龄 0 处理。
- 半衰期走 `DXKUMA_TENSION_HALF_LIFE_SECONDS`（默认 604800 秒=7 天），必须在 Settings 校验为正。
- 惰性读而非写回：没有后台扫描，快照/门控读到的都是折后的值；下次冲突会以新原值和时间戳覆盖。
- familiarity/trust/affinity 是否也衰减仍不在此片范围，维持上文 2026-08-17 的未裁定状态。

## 更新（2026-12-10）：familiarity/trust/affinity 三轴衰减裁定

逐轴回答 2026-08-17 留下的"关系是否该随长期疏远变淡"，不照搬记忆衰减：

- **familiarity 衰减**：按 `last_familiarity_date`、`DXKUMA_FAMILIARITY_HALF_LIFE_DAYS`
  （默认 90 天）半衰惰性折减。理由：它是"相处量"的代理并直接进周期门控权重（0.3），
  长期消失后不回落会让旧熟人恒占高优先。没有日期（旧行）不衰减。
- **trust 不衰减**：trust 门控的是 bot 对 X 的敞开深度，是互惠累计；长期沉默不应让 bot
  重新设防、重复索要已经说过的事。
- **affinity 不衰减**：维持 2026-08-14 的"长期排序键"语义，靠累积缓慢移动，短时极性不主导。
- 三者都只在读取侧折/不折，写库不变；半衰期留待真实数据标定。

## 底物差异（本仓）

- 单人设后关系图为全局单图；per-persona 维度塌缩，四轴与知情-gate 不变。
- 注入分档与每轮显式边上限保留；`lookup_relation` 仍为工具。

## 落点

- 模块：`memory/relationship.py`
- 测试：`tests/memory/test_relationship.py`
- 迁移门：2
