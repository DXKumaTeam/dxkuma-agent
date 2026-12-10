# ADR-0006 能动性：drive tick + 自发目标并入单一出口 + 离线反思闭环

> **移植自**旧规格 `docs/adr/0006-agency-and-drive.md`（2026-12-05）。
> **定性**：改形（语义按下方底物差异改写；代码全部重写）。
> **底物**：Claude Agent SDK 回合、nonebot＋alconna/uninfo/all4one、无通道/CLI/常驻会话。

## 背景

旧实现纯反应式（被@才说话），回调复用 requesting_task、正跑就静默丢弃。能动性最大空缺是"无反思循环"。
研究提出 drive tick 架构、自发目标生成、离线反思——但须与 旧 ADR-0007"私聊主动出口收敛为单一 recall"
及红线（前台短循环、fail-closed、衰减可抢占）协调。

## 决策

- **Drive Tick**：跑在 **isolated/light context**（只注 persona + 情感态 + 未决意图 + 近期摘要，不背全量历史）；
  **无 due 任务整轮跳过、零 API**；决定沉默输出**静默令牌**；**开工先读状态**防重复关心；**不与真人抢 lane**
  （busy defer，修旧"回调撞 request_task 静默丢弃"→重排下一 tick）。群事件驱动 / 私聊冷场定时。
- **自发目标并入单一出口**：允许 core 本地启发式触发候选（熟人久未联系/话题新进展/冒出不懂的梗），主模型
  **轮内**决定是否成 **context 模式 pending_intent**（不新起循环），**走 旧 ADR-0007 既有 inject_intents +
  recall 单一出口消费，不新增独立主动出口**。默认低优先 + 强衰减 + 可被真人抢占 + fail-closed + 灰度可一键关。
- **离线反思闭环**：**离线**（用户不在等）廉价 auxiliary 模型，复用 Delta 管线，消费**弱反馈**（被无视/被"别烦"/
  主动开口后冷场/energy 下滑/被@追问）产自然语言教训（带证据指针），**自主写**三处——门控阈值（**有界步长 +
  收敛护栏**防跑飞）、per-chat 画像、技能——全程 **fail-closed + 可回溯可撤销 + 灰度**。**在线反思绝不做**。
- **后台受控深工具链 / 真子智能体**：前台 run_limit 不动；深工具链只在后台离线任务/子智能体放开（受限工具集 +
  独立上下文 + 独立预算 + 强蒸馏返回契约）。

## 拒绝了

- 自发目标**新增独立主动出口**（好奇心→独立主动私信/群发）：违 ADR-0007 收敛、最高刷屏/出戏/隐私风险。
- 反思**仅建议/人审**：最防污染但失去自动进化、小部署者不会真审。
- 反思**只读注入不落库**：零污染但教训不累积、门控永远静态（退回现状缺口）。
- **在线反思/显式 Plan-and-Execute/前台并行 fan-out**：破前台短循环与即时感（红线1、3）。

## 取代/填充

填充 旧 ADR-0007（意图多一类来源"自发"，出口仍单一，不违收敛）；反思闭环为新增，补研究判定的唯一真能力缺口。

## 更新（2026-07-04 A1 反坍缩 grill）：反思目标 + 反坍缩护栏

原"离线反思闭环"只说"有界步长 + 收敛护栏"，未定**目标函数**——隐含目标"最小化负反馈"有**沉默坍缩**退化解
（少说→负反馈少→反思确认"沉默=对"→哑巴）；有界步长/fail-closed 只限漂移*速度*与*单次坏写*，不覆盖**目标的
退化最优**与**单调方向**。反向亦有**噪声坍缩**（engagement-farming：狂发以 farm 回应）。**用户判：QQ 陪伴场景
噪声坍缩是主风险。** 补目标改写 + 三层护栏：

- **目标 = 主动尝试的逐次得体率（hit-rate）**，不是"最小化负反馈"，也**不是"最大化净参与"**（后者恰奖励刷量 →
  噪声坍缩）。hit-rate 按尝试归一，双向自纠：狂发→命中率跌→抬阈值；从不发→无改进信号但靠 floor 停在基线。
- **双向信号**：反思同时消费**正向弱反馈**（主动后有人接/话题延续/energy 升/affinity 升）与**负向弱反馈**
  （被无视/被"别烦"/冷场/被追问），逐次标注结局（landed / fell flat / annoyed）喂 hit-rate。
- **对称有界 [floor, ceiling] + 不对称步长**：proactivity offset 限在静态 config 的 `[floor, ceiling]` 内。**噪声坍缩
  是主风险 → ceiling 承重**；步长**不对称——抬静默阈值（变安静）快于降（变话痨）**（"易学会闭嘴、慢学会多话"）。
  floor 仍保留防哑巴（次要风险），无信号时 offset 衰减**朝安静方向**松弛。
- **衰减 offset 锚回基线**：反思写的是会衰减的 offset（像 tension 轴），无持续信号松弛回 persona/情感态给的基值。
  **顺带解 A2**（反思 vs 人设漂移守护）：offset 自衰减 ⇒ 反思无法**永久**漂移人设，漂移守护只需管**会话内瞬时
  越界**，不与反思对打。

阈值三层归属（承 ADR-0011）：`floor`/`ceiling`/步长上限 = **静态 config**；门控阈值**基值** = 情感态调制层；
反思只在 `[floor,ceiling]` 内 nudge 一个**衰减 offset**，fail-closed + 可回溯可撤销 + 灰度不变。

### 本次新拒绝

- **目标 = 最小化负反馈**（原隐含）：沉默坍缩退化解。
- **目标 = 最大化净参与**（我的初版推荐）：噪声坍缩退化解（刷量 farm 回应）——被"逐次 hit-rate"取代。
- **对称步长**：不编码"噪声比沉默糟"的取向；用户明确取不对称（抬快降慢）。

## 更新（2026-07-04 A2 grill）：反思 vs 人设漂移守护 — 权威链 + 自动回滚

A1 的衰减 offset 只锚住反思对**门控阈值**的写；反思另写 **per-chat 画像 + 技能**是**durable、不衰减**，仍可漂移
人设（如"这群吃暗黑幽默"→写 profile/skill→行为漂移），与 persona 漂移守护（离线 eval 核对是否偏离 persona
基线，core）**目标相反**。原设计未定谁权威、也未定守护检测到漂移后做什么。定：

- **权威链：persona（本仓，权威）> 漂移守护（core 监督）> 反思（下属，可撤销）。**
- **命名空间边界**：反思只写**操作性教训 namespace**（本群该/不该做什么，如"这群讨厌@全体"）；**persona namespace**
  （语气/价值观/`speech_patterns`）对反思**只读**，归 persona port。
- **漂移守护 = 反思写入的监督者**：离线 eval 检测行为越出 persona 基线容许带 → **自动回滚/隔离**最近致漂移的反思
  写入（profile/skill，本就"可撤销"）+ 记 **/why 决策快照**（接 ADR-0010）。**无人自愈**——与本 ADR"否人审反思"
  （小部署者不会真审）一致。
- **合 A1**：阈值走衰减 offset 锚基线、profile/skill 走守护回滚锚基线 ⇒ 反思**全部**写路径都锚回 persona。

拒绝：**仅告警 + 冻结待人审**——小部署者不会审，与本 ADR 否人审反思一致，故取自动回滚。

## 更新（2026-07-06，情感模型选型 grill 联动）：反思-offset 作用域钉死 + 与沉默预算/dominance 划清边界

情感模型选型 grill（见 [ADR-0005 本轮更新](0005-affective-state.md)）牵出本 ADR 两处原文没写清楚
的地方：

- **反思-offset（proactivity offset）作用域钉死为 per-chat**：原文只定了 offset 的有界/不对称/衰减
  契约，从未说清作用域是 per-chat 还是更全局。现钉死 **per-chat**，与 ADR-0005 快情感态同作用域。
  **钉死作用域 ≠ 批准把它泛化成向量**——offset 仍是单一标量，只调门控阈值，见下一条。
- **明确拒绝把 offset 泛化成宽作用域 mood 层**（同时调打字速度/自我披露/进取性等多参数）：对抗校验
  四视角全部确认拒绝，理由见 [ADR-0005 本轮更新的"拒绝了"](0005-affective-state.md)。offset 保持
  单一标量。
- **与沉默预算划清边界**：沉默预算（令牌桶，CONTEXT.md 既有术语）是**完全独立的硬资源闸门**，回答
  "能不能再说话"；本 ADR 的反思-offset 回答"想不想接话"（阈值 base+offset 的 offset 部分）。两者
  **不合并**——合并会丢失"很想接话但被限流"的表达能力（分析见 ADR-0005 本轮更新）。接话决策链上
  两者各自独立生效：级二主模型/兴趣门判定"想接" → 再查沉默预算令牌桶是否有额度 → 才真正接话。
- **hit-rate 分类器现为共享分类器**：驱动本 ADR hit-rate 的结局分类（`landed`/`fell-flat`/`annoyed`）
  现与 ADR-0005 新增的 dominance 快路**共享同一份分类**（不重复写分类逻辑），三路消费：dominance
  快路（同轮）、本 ADR hit-rate 慢路（沉淀 offset）、按发言人归属的 per-user 慢情感态.dominance
  （更慢路，见 ADR-0005）。三路各自靶子不同（dominance 状态量 / 门控阈值 offset / per-user 慢状态
  量），非双重计入。

## 更新（2026-07-06 时间感 grill，见 ADR-0018）

**Drive Tick 的 isolated/light context 新增"距上次交互 + 时段"两个字段**：这条路径原本就没有用户消息
可锚定"现在几点"，是唯一真缺时间锚点的地方（reactive 路径靠既有消息时间戳，不重复注入）。两者纯声明性
文本，不改变 Drive Tick 的触发/评估逻辑本身。详见 [ADR-0018](0018-temporal-awareness.md)。

## 更新（2026-07-06 成长感 grill，A-10 后半）：技能自改进复用 Knowledge 查重合并模式

research A-10"成长感"排查结论：**关系多轴/慢情感态本身就是长期演进状态**（已在冻结快照）、**"受 persona
基线约束、可控方向性变化非漂移"这条护栏已由本 ADR 的人设漂移守护完整提供**（自动回滚/隔离越基线的反思
写入，覆盖 profile/skill），均**无需新机制**。唯一真缺口：本 ADR 原文只说反思"写技能"，没写清楚是只能
新增一条、还是能改写已有技能——即"技能自改进"未定义。

- **反思对技能的写入复用 ADR-0015 Knowledge 的查重合并模式**：产出新技能候选时，先按**向量相似度**
  （区别于 Knowledge 的关键词匹配——技能本来就活在 Qdrant 里，见 CONTEXT.md"技能"定义）查是否与现有
  技能语义重叠；命中则**融入/精炼现有条目**（而非追加新行），不命中才新建。零新增机制，只是把已验证
  的查重合并形状套到另一个写入目标上。
- **仍归漂移守护监督**：技能改写属于 profile/skill 写入范畴，越基线仍被自动回滚/隔离，与本 ADR 既有
  权威链（persona 权威 > 漂移守护监督 > 反思下属）不变。
- **不新增"成长幅度"注入信号**：不存历史基准快照跟当前关系轴/慢情感态比对算 delta——现有冻结快照的
  当前值 + episodic memory 对早期对话的回忆，已足以让模型自然感知/表达"变熟了"，新开 delta 需要额外
  历史快照存储，与"复用已有数据、不新开存储"取向不符。

详见 [ADR-0015](0015-topic-memory-knowledge-and-persona-lore.md) 的查重合并原型。

## 更新（2026-07-06 agentic 方向 grill，见 ADR-0020）：后台真子智能体段落被取代

原"决策"节"后台受控深工具链 / 真子智能体"整段——**被 [ADR-0020](0020-deep-task-delegation.md) 取代**。
原文措辞（"深工具链只在后台离线任务/子智能体放开，受限工具集+独立上下文+独立预算+强蒸馏返回契约"）
是把 research B-6 建议原样抄入、从未真正 grill 过；本轮以具体场景（分析千级游戏成绩）重新验证并
设计出**异步、子智能体带工具、隔离任务上下文、复用 Callback 投递、独立 `delegate` 成本池**的具体形状，
详见 ADR-0020。旧实现的 `delegate_task`（前台同步、零工具）实现同时作废、不作复用候选。

## 更新（2026-07-06，人设漂移守护机制 grill，见 ADR-0021）：漂移守护具体机制被定义

原"更新（A2 grill）"一节"漂移守护 = 反思写入的监督者：离线 eval 检测行为越出 persona 基线容许带 →
自动回滚/隔离"这句话本身从未被真正 grill 过——多处引用、自己从未被拍板，同 ADR-0019/0020 发现前的
状态同构。[ADR-0021](0021-persona-drift-guard.md) 补齐具体形状：**写入前否决**（非事后回滚）、
**LLM-as-judge 独立调用**判断、**容许带钉死静态 config**（反思/情感态均不可调）、**管辖范围扩至
profile+skill+Knowledge**、**判断失败 fail-closed**。"自动回滚/隔离"措辞由此废退，统一叫"否决落库"。

## 更新（2026-07-09，见 ADR-0025）：Recall 新增短时程触发场景

**即刻追问**（`send_message` 标 `expects_reply=true` 的消息短窗口未获回应）复用 Recall 单一出口，仅
临时缩短本次冷场计时，不新增出口、不改 Recall 本身的门控/判断流程。详见 [ADR-0025](0025-immediate-follow-up.md)。

## 更新（2026-07-09，见 ADR-0027）：自发目标新增候选类型

**跨平台资料拉取**新增一类自发目标候选（"该去看看已同意用户的跨平台动态了"），复用本 ADR"本地启发式
产候选 → 主模型轮内决定"的既有形状，不新造候选生成机制。候选被采纳后的执行细节（隔离任务/工具/成本池/
同意机制）不属本 ADR，详见 [ADR-0027](0027-cross-platform-profile-pull.md)。

## 更新（2026-07-10 第三方项目对照 grill 第二轮）：Recall 冷却计时器两段式

延续第三方项目对照第二轮（见 `docs/research/2026-07-10-other-projects-survey-2.md`）。CONTEXT.md 此前
未写清楚 Recall 冷却计时器"发送本身算不算数"这个实现细节——本轮定型为**两段式**：己方主动发送触发
**部分缓解**（"确实努力了"），只有对方**真实回复**才触发**全量重置**（"连接达成"）。技术上复用既有
Sent Log（[ADR-0012](0012-self-message-control-and-tool-driven-output.md)/
[ADR-0013](0013-crash-recovery-and-side-effect-contract.md)）+ 回复归属检测（[ADR-0017](0017-reactive-timing-and-coverage.md)
选择性回应已有的追踪能力）判定"是否已被回复"，不需要新基建。来源：jiwen（README"开口不等于被回复"，
代码里 `applyDelta` 部分缓解 vs `resetConnection` 全量重置两段分开）。这个"发送/回复两段式"状态同时
被 [ADR-0005 本轮更新](0005-affective-state.md)"未获回应升级"信号复用，判定"是否已回应"不重复造轮子。

具体部分缓解的比例留实现期按 ADR-0011 阈值三层分类标定。

## 更新（2026-07-10 第三方项目对照 grill 第二轮）：Callback 放宽为多待定槽位

对旧实现仓库（`agent_impl_old`，非第三方，见 `docs/research/2026-07-10-other-projects-survey-2.md`
"缺口再审计"）做缺口再审计时发现：旧 `callbacks.py::CallbackManager.find_pending/create_pending` 在
数据层硬编码"每 chat 一个待定 Callback"的单槽位约束，而 [ADR-0020](0020-deep-task-delegation.md) 引入
"深挖任务委托完成"这第二个触发源时，从未重新审视这个约束是否还成立——两个互不相关的触发源（用户
`register_callback` 提醒 + 任务委托完成通知）会在共享的单槽位上打架（比如深挖任务跑着的同时，用户
顺手让模型注册一个不相关的提醒）。**Callback 现支持每 chat 多条待定（小集合而非单槽位）**：两个触发
源各自独立占用自己的槽位，互不覆盖。Callback 的其余语义（无门控直接送回、履约非能动性决策）不变。
详见 [ADR-0020 本轮更新](0020-deep-task-delegation.md)、CONTEXT.md"回调（Callback）"术语本轮更新。

## 更新（2026-07-10 idea grill，见 ADR-0029）：沉默预算改为覆盖全部触发源

原文"沉默预算只管主动开口"被 [ADR-0029](0029-unified-trigger-pipeline.md) 推翻——reactive 与主动
开口合一后，沉默预算覆盖所有触发源的开口/回应决策，被直接搭话的评估也计入同一个令牌桶。Drive Tick
的 isolated/light context 仍只用于**周期触发**；**事件触发**（被搭话/命中本人/tier-2 显著信号）改用
全量对话上下文，两者共用同一套两级门控判定代码。详见 ADR-0029。

## 更新（2026-08-14，issue #133）：反思闭环样本补全——周期触发级一打分 + 群聊追问结局接入

issue #133 补齐反思闭环反坍缩护栏（本 ADR 2026-07-04 A1 grill 定的 hit-rate + offset 机制）在
两处收不到该收的样本的落差：周期触发路径的 offset 一直被级一 `+inf` 直通旁路（护栏本身开路），
群聊追问结局从不进反思闭环（`_run_group_followup_check` 全程不调 `record_proactive_attempt`）。

**一、周期触发（drive-tick/私聊即刻追问）级一打分**：`_evaluate_drive_tick_chat` 此前调用
`_evaluate_unified_gate` 从不传 `level1_score`，恒吃 `gating.EVENT_TRIGGER_LEVEL1_SCORE`
（`+inf`）——offset 被反思推到 `ceiling` 也拦不住任何周期候选，是本 ADR hit-rate 反坍缩护栏在
这条路径上从未真正生效的具体表现。补 `proactive_reconnect.periodic_significance_score`：

```
score = base_weight + (timing_override_bonus_weight if trigger_path=="immediate_followup" else 0)
        + familiarity_weight * subject_familiarity
```

**不是字面仿 `environmental_awareness.tier2_significance_score` 的"二元代理 + 熟悉度"两项**：
tier2 的 `outcome` 二元分量是"这条环境信号是否非噪声"的粗筛代理，默认权重 0.6 已经让大多数候选
独立跨过默认阈值（`DXKUMA_GATE_THRESHOLD_BASE=0.5`）。周期候选没有这样一个天然二元信号——
drive_tick/immediate_followup 到达本函数之前都已经过各自的零 LLM 粗筛（冷场计时到期/时机覆盖
到期），这个粗筛结果对两条路径恒真，不能当区分量用。改为三项：`base_weight`（两条路径共享的
基线份量，默认 0.6，保证 `subject_familiarity=0` 的陌生人/新联系人默认仍能跨过默认阈值——不
让新分数默默让 drive-tick 变得默认永不生效，这条由 e2e 测试实测钉住：offset 默认 0.0 时候选
照常 `proceed`，推到 `DXKUMA_PROACTIVITY_OFFSET_CEILING` 后才变 `silent_level1`）+
`timing_override_bonus_weight`（只在短窗口即刻追问时额外加成，默认 0.1——`trigger_path==
"immediate_followup"` 不代表"模型的显式意图"，短窗口时机覆盖 `RecallTimingOverride` 到期
可能来自模型自己标的 `expects_reply=true`，也可能来自对方上线状态变化，两者共用同一接入点，
措辞不能过度归因）+ `familiarity_weight`（连续分量，默认 0.3）。三个权重是静态 config 字段
（不是像 tier2 那样的模块级硬编码常量），ADR-0011 阈值三层同一层级。

这次改动顺带暴露一处 ADR-0011/0014 论证的前提缺口——`progressive_unlock_scale`"门控阈值基值
不吃渐进解锁缩放"的理由原本枚举"消费者集合只有事件触发（天然免疫）与 tier-2（已有专职解锁门槛）
两类"，issue #133 后 drive-tick/私聊即刻追问也成了这个消费者集合的第三类成员，但没有类似 tier-2
的解锁门槛——这条枚举前提不再完整。**本票不解决**（AC 未要求，仓促补一道门槛或推翻缩放范围都
需要独立的 grill），只标注缺口，详见 [ADR-0011 本轮更新](0011-technology-selection.md)。

**二、群聊即刻追问结局接入反思闭环**：`_run_group_followup_check` 现在与私聊 Drive Tick
（`entry_drive_tick.py::_evaluate_drive_tick_chat`）共用 `record_proactive_attempt` 记账，
群聊追问的结局第一次真正计入 hit-rate。接入前必须先修两个隐藏坑：

- `reflection.py::_apply_outcome` 的 `chat_id.removesuffix(".p")` 对群聊 chat_id（`{room}.g`）
  是静默 no-op（不抛异常），会把整个群 id 原样当 `user_id` 写进 `("user", <群chat_id>)` 这个
  scope——一条假的 per-user 慢情感态记录。AC 把这里定成二选一："per-user 慢情感态那一路消费
  在群聊没有单一主体，须显式决定群聊 attempt 是否跑这一路，还是只跑 offset 那一路"——裁定
  **群聊分支完全跳过 per-user 慢层写**（不勉强凑一个发言人当归因对象）。快层锚点（`update_
  fast_state` 的 `slow=` 参数）仍然需要一份"同一 chat 当前的慢情感态"：私聊维持读
  `("user", user_id)`（本 ADR 与 ADR-0005"两者在私聊天然重合"）；群聊改读 `("group", chat_id)`
  ——只读不写，`affective_state.update_slow_group_state` 仍是这个 scope 唯一的写者，同
  `delta.py::_apply_interaction_polarity` 已经在用的先例逐字一致（`decay_target = await
  storage.get_slow_affective_state("group", chat_id)`），不是发明新读法。
- `run_reflection_cycle` 判"是否已回应"此前恒用 `storage.get_reconnect_cooldown(attempt.
  chat_id)`——这对私聊有效（`reconnect_cooldown_key` 私聊分支返回 `chat_id` 本身），但群聊的
  `ReconnectCooldownState` 实际按裸 `sender_id` 存（服务的是"距上次交互"文本这件完全不同的事），
  查询恒落空、结局恒判 `fell-flat`。新增 `chat_activity.py`（`ChatActivityStoragePort`，
  per-chat_id 一行，结构同 `TypingStatusState` 先例）——`_debounced_flush` 在去抖批次 flush
  之后（早于门控判定）双写一份，**不取代** `_last_group_chat_activity`（`runtime_state.py`
  进程内 dict）：那份继续服务两个高频/短窗口消费者（`_run_group_followup_check` 的追问结局
  判定窗口、`_human_is_active` 的秒级轮询），本身该保持零 IO；持久化的新信号只服务反思批处理
  这一个可能跨越任意长进程生存期的读者（内存 dict 重启即丢会把"已经有人回复"误判成"没有活动"）。
  私聊场景不写这个新 port——私聊已有更准确的持久化信号，反思批处理的私聊分支不读它。

`proactive_attempt.py` 模块文档的作用域声明（"只追踪 Drive Tick/Recall 主动重连发送"）已同步
更新为含群聊即刻追问；tier-2 环境信号触发的发言仍然没有"等回应"窗口概念，不纳入 hit-rate 统计
范围，这条边界没有变。

## 更新（2026-07-24，issue #41 实现期）：技能检索/注入侧未随写入侧一并交付

issue #41 落地反思闭环的"写技能"这半——写入前按向量相似度查是否与现有技能语义重叠（复用本 ADR
"技能自改进"一节定的 Knowledge 查重合并模式），命中则融入/精炼现有条目，不命中才新建，`SkillEntry`
持久化在 Qdrant（技能"本来就活在 Qdrant 里"，CONTEXT.md"技能"定义）。**但 CONTEXT.md"技能"一节
描述的检索/注入侧——`inject_skills` 工具 + 三级渐进披露（列表/全文/文件）——没有一并交付**，只建了
写入侧。原因：提前搭一套没有真实读取方的检索/注入机制不服务任何真实需求（YAGNI，同
`drive_tick.py` 对未决意图早期"现阶段恒空"处理的先例）——本仓目前没有任何生产代码会调用
`inject_skills`，写下的技能条目暂时只进不出。**留给未来真正需要消费技能的 ticket**：届时补
`inject_skills` 工具、接入 `assemble_context`/light context 的检索注入、以及三级渐进披露的具体
实现（何时给列表、何时展开全文、何时转成文件）。

## 更新（2026-08-17，issue #101 文档批）：两项留痕

- **自发目标并入单一出口**（决策节，本文件第 14-16 行）：落差事实不争——原文两段式（"本地
  启发式**触发候选**"→"主模型**轮内决定**是否成 pending_intent"）里，三类候选（熟人久未联系/
  话题新进展/冒出不懂的梗）目前只有一类真以 core 本地启发式落地（熟人重连提示，
  `familiar_reconnect_hint`），另两类由模型工具/主模型自主判断承担，不是本地启发式候选。
  留痕：该差异记为"产出方部分迁移，非缺失"，不撤这条决策——原文的两段式结构（触发候选→
  轮内决定）本身仍然成立，只是"触发候选"这半的产出方目前只覆盖了三类里的一类。
- **"决定沉默输出静默令牌"术语**（Drive Tick 条目，本文件第 12 行）：能力已由
  [ADR-0010](0010-operations.md) 的决策快照换名承接并落地（`GateVerdict` 的
  `silent_level1`/`silent_budget` + `proceed`&`sends=0` 两态，`explain.py` 翻成人话）——
  "静默令牌"是旧词，按词检索会扑空。CONTEXT.md「Drive Tick」条与 design.md 相应处沿用了
  同一个旧词，一并按本节订正为决策快照措辞（issue #101 文档批，CONTEXT.md/design.md 就地
  修订，`git log` 可追溯到本片；`gating.py:144` 附近另有一处代码文档不实，不属本票范围，
  留待触碰该文件的下一个 ticket 顺手修）。

> **2026-12-10 二轮复核**：文件现为 `gating/pipeline.py`，模块文档已重写，所指不实句消失。

## 更新（2026-08-18，issue #108 grill Q4）：撤销"技能检索侧延期"，YAGNI 前提不再适用

「更新（2026-07-24，issue #41 实现期）」节用 YAGNI 理由延期了检索/注入侧，前提是"没有真实读取方、
提前搭建不服务任何需求"。issue #108 查漏 grill 复核这条时发现该前提本身有问题：**"没有正式声明的
消费方"不等于"没有需求"**——`reflection.py` 的写入侧是**模型主动提议**技能候选（工具调用里
`skill_content` 是模型按需给出的可选字段，过人设漂移守护后才写），这个行为本身就是需求信号，只是
没有走"有人写 PRD"这条常规声明渠道。持续产出一批只写不读的数据，是需求存在但被延期满足，不是
需求不存在。

**决策：撤销延期，本轮一并补齐检索/注入侧。** `inject_skills` 工具 + 三级渐进披露（列表/全文/文件）
按 CONTEXT.md「技能（Skill）」条既有设计实现，不需要新设计——07-24 节推迟的只是"要不要做"，"怎么做"
从一开始就写在 CONTEXT.md 里，未曾模糊。

## 更新（2026-08-19，issue #154 实现期）：三级披露收窄为两级，文件级另开票

上一节"本轮一并补齐"的承诺是三级（列表/全文/文件）。issue #154 实现期 design-verify 核实：本仓库
目前没有任何部署发文件能力——`CapabilitySet` 无文件相关能力位，`EgressPort` 没有 `send_file` 或
等价方法，`ResourcePort.list_resources()` 的 `kind` 是不含 `file` 的封闭枚举。这不是实现期可以自行
降级处理的灰色地带，是 AC/本节承诺与现有基建之间的真实冲突。

**决策：文件级拆到独立的 issue #163（新增本仓发文件能力），issue #154 收窄到只交付列表+全文两级。**
全文级对超长内容的处理，在 #163 落地前退化为截断+提示（`truncated` 字段显式标记，不是转文件）。
CONTEXT.md「技能（Skill）」条、design.md 能动性层"技能"条已同步标注这一收窄。

## 更新（2026-08-20，issue #163 实现期）：文件级已落地，上一节"没有发文件能力"的断言不再成立

上一节记录的缺口已经补齐：新增能力位 `CapabilitySet.file` + 配对方法 `EgressPort.send_file`，
`inject_skills` 全文级超过阈值且 声明了这项能力时改经它发送，未声明时维持截断+提示（能力
位为假时的既有降级路径，不是过渡行为）。落点判据、签名、与 `MAX_SENDS_PER_TURN`/Sent Log 管线
的接线细节见 [ADR-0004 本轮更新](0004-capability-abstraction.md)/[ADR-0012 本轮更新]
(0012-self-message-control-and-tool-driven-output.md)。CONTEXT.md「技能（Skill）」条与
design.md 能动性层"技能"条已同步标注文件级已落地。

## 更新（2026-08-20，全 ADR 查漏第二轮）：技能自改进查重合并机制与 Knowledge 分道——补回链

本文件第 111 行"反思对技能的写入复用 ADR-0015 Knowledge 的查重合并模式"这句，2026-08-14
（issue #134）起需要读成"复用的是升级前的机械版本"：`skill.py::merge_skill` 显式不跟着
Knowledge 一侧升级为同轮 LLM 差异化融合，继续停留在"新内容不是已有内容子串就拼接保留"的
确定性拼接。决策记录在 [ADR-0015](0015-topic-memory-knowledge-and-persona-lore.md)
2026-08-14 更新节，本节只是补一条回链——本条不改变原决策本身。

## 更新（2026-12-09，本仓实现）：技能写入向量查重合并

补齐 12-08 更新节留下的"尚未实现 ADR 原文的 Qdrant 向量查重合并"：

- **写入即查重**：反思 skill 候选先以 `name\ncontent` embedding，在第三向量 collection
  （`DXKUMA_SKILL_COLLECTION`，默认 `skill`）取 top-1；cosine ≥
  `DXKUMA_SKILL_SIMILARITY_THRESHOLD`（默认 0.85，静态 config 层）即视为语义重叠，
  **机械融合**进原条目（沿用 08-20 节确认的升级前机械版本：新内容已是旧内容子串则不重复，
  否则换行追加，条目名保留旧名），不追加新行；未命中才新建。写后重建该条向量。
- **索引维护**：每次写入后 upsert 该技能向量；启动时 `SkillWriter.rebuild` 做一致性对齐
  （PG id 与向量 id 差集：删陈旧点、只补缺失项，不整表重嵌）。payload `skill_id`/`name`，
  point id 即 PG 行 id。PG `skill` 表仍是唯一真相源。
- **消费侧同步向量化**：`inject_skills` 的 query 先嵌入、同 collection 取 top-K 后按 id
  回表；embedder/向量库失败或空结果退回 `ILIKE` 字面并标注"离线字面匹配"。空 query
  仍列最近条目。
- **失败回退**：embedder 或向量库异常时退回原按名 upsert，反思不被阻断（查重是增强，
  不是写入前置条件）。
- 漂移守护判定对象不变（仍是候选 `value`），与 08-18 节收窄边界一致。

## 底物差异（本仓）

- drive tick 变调度作业：零 API 本地跳过 → 预算/门控 → light 回合；不再由 core 定时器驱动。
- 反思变批量离线 query（同类弱反馈 chat 聚合，单请求）；有界步长与权威链不变。
- 单一 recall 出口、可抢占、默认低优先、fail-closed、灰度开关全部保留；抢占点在调度器。
- 深挖委托形态见 0020（独立后台作业）。

## 更新（2026-12-08，本仓实现）：技能消费与 callback/intent 工具

补齐 ADR 的消费侧：

- `inject_skills`：无 `name` 时按 `query` 回有界候选列表，传 `name` 展开全文。全文超过
  `DXKUMA_SKILL_FULL_TEXT_MAX_CHARS` 且平台声明 `file` 能力时经 `send_file` 转文件（走发送预算与
  Sent Log），否则显式截断。技能表新增按名读取与名称/正文检索。
- `register_callback` / `cancel_callback`：向 `callback` 表登记限时再入，送达走既有 callback 扫描与
  重试；`note_pending_intent` 向 `intent` 表写未结事项。三者均计实质轮，写审计。
- intent 的 `context_mode` 终于有消费方：带 context 模式的到期意图让 Drive Tick 走全量上下文，
  否则维持 light context。
- **底物差异**：技能检索用 PG `ILIKE` 的确定性匹配，尚未实现 ADR 原文的 Qdrant 向量查重合并。

> **2026-12-10 复核**：已由紧邻的 2026-12-09 节落地（`reflection/skills.py`、`_skill_candidates`
> 向量检索与 ILIKE 回退），见 [gaps.md](../gaps.md)。

## 落点

- 模块：`agency/{drive_tick,reflection,goal,offset}.py`, `scheduler/jobs.py`
- 测试：`tests/agency/test_drive_tick.py`, `tests/agency/test_reflection.py`
- 迁移门：4/5
