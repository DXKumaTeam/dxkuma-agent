# ADR-0005 情感态：机械模型 + 有界群氛围传染 + 中央调节器

> **移植自**旧规格 `docs/adr/0005-affective-state.md`（2026-12-05）。
> **定性**：保留（语义按下方底物差异改写；代码全部重写）。
> **底物**：Claude Agent SDK 回合、nonebot＋alconna/uninfo/all4one、无通道/CLI/常驻会话。

## 背景

服务真人感与主动开口门控。旧 ADR-0006 定情感态为 per-chat valence/energy 标量、**纯机械更新**
（互动 nudge + 时间衰减 + 资源态推 energy），刻意拒绝 LLM 维护的自然语言心情（图便宜/可测/防漂移/
可做数值阈值回喂）。研究提出两项增强：情绪传染、把情感态升为所有拟人参数的中央调节器。

## 决策

- **保留标量 + 机械更新**（仍可单测），**新增一个有界的群氛围传染 nudge 项**：
  `energy += f(互动极性) + ε·group_mood_nudge − 时间衰减`，`group_mood` 来自 drive tick 级一廉价信号，
  小系数 ε + EMA 平滑 + fail-closed。这是对 旧 ADR-0006"纯机械"边界的**显式扩展**（非"升级"混过）。
- **情感态升为所有拟人参数的中央调节器**：调节打字速度、linger 概率、门控阈值、自我披露倾向、兴趣门阈值，
  并回喂门控。

## 拒绝了

- **纯机械（守旧 0006）**：最省最可测，但丢"群在吵架智能体也低落 / 群在玩梗智能体也高涨"的传染真人感。
- **LLM 维护自然语言心情**：最丰富，但漂移/贵/难测/不便数值阈值回喂——旧 ADR-0006 当初正拒绝此。

## 取代

扩展 旧 ADR-0006（新增有界传染 nudge + 中央调节器职责）。传染是新增的"从群消息推情感"语义通路，
须 fail-closed（红线2）；情感突变以 EMA 平滑。关系亲密度慢变量归关系多轴（见 [0008](0008-relationship-network.md)）。

## 更新（2026-07-06 情感模型选型 grill）：三轴 dominance + 双时间尺度 + 人设纯解读层

跑了一轮情感模型选型对抗校验 workflow（维度型/类别型/评价型/计算分层型四族对比），维度型（本 ADR 现有
路线）全票胜出，类别型/评价型判定"作为核心即拒绝"（前者无法喂数值阈值，后者需要语境评估等于把 LLM
塞进热路径，直接撞红线1）。随后用户在维度型基础上大幅重新架构，定案如下。

### 勘误（非本轮变更，只是订正此前误述）

grill 过程中一度误述"传染 nudge 挂在 valence 上，本轮改挂 energy"——**重读原文发现该误述有误**：
本 ADR 决策原文 `energy += f(互动极性) + ε·group_mood_nudge − 时间衰减` 从一开始就是挂在 **energy**
上，从未挂过 valence，与 [ADR-0014](0014-environmental-awareness.md) tier-1"仅速率无内容"的要求
（纯速率信号推不出效价，只能推唤醒）从一开始就是吻合的。无需任何改动，此处仅订正记录，以免以讹传讹。

### 维度：3 轴，新增 dominance

情感态从 (valence, energy) 扩为 **(valence, energy, dominance)**。dominance 职责严格限定为**房间级
进取性/主动性**（主动开口门槛基值、敢不敢带话题/追问、回复语气软硬），**明确不介入自我披露**——自我
披露深度仍完全由 valence(倾向) + trust(封顶，[ADR-0008](0008-relationship-network.md)) 决定，避免
三方抢同一旋钮。

dominance 由**共享结局分类器**推动：主动尝试的结局分类（`landed`/`fell-flat`/`annoyed`）——与
[ADR-0006](0006-agency-and-drive.md) 反思闭环 hit-rate 消费**同一份分类**，不重复写分类逻辑，三路
消费同一信号（各自靶子不同，非双重计入）：

- 快路：当轮即时 nudge dominance（本节）。
- 慢路：累积喂 ADR-0006 反思 hit-rate → 门控阈值 offset。
- 更慢路：按发言人归属，喂该用户的慢情感态.dominance（见下）。

群氛围传染（ADR-0014 tier-1，仅速率无内容）**不喂 dominance**——房间热闹程度不等于智能体自己的
自信/主动，刻意排除。

### 人设基线：纯 LLM 解读层，不进数值方程

**不**给人设设数值锚点（曾考虑 persona port 提供 `(valence0, energy0, dominance0, k)` 数值基线，
**否决**）。人设温度完全交给 system prompt 承载，只影响 LLM **如何解读/表达**这些数字（同样
valence=0.3，对活泼人设可能读作"还好"，对高冷人设可能已经算"开心"），**不进任何衰减方程**。省掉一
整套 persona-port 数值配置面，且双时间尺度本身（见下）已经足够承载"温度"的持续性，不需要额外的数值
锚点机制。

### 双时间尺度：快情感态 + 慢情感态

情感态现拆两层，都**不**衰减向固定人设数值（慢情感态自身例外，见下）：

- **快情感态**：per-chat，分钟级，3 轴各自独立输入源：
  - `valence   += f(互动极性)                                              − k_fast·(valence − slow_valence)`
  - `energy    += f(互动极性) + 资源态推送 + ε·群传染速率                    − k_fast·(energy − slow_energy)`
  - `dominance += g(共享结局分类器)                                         − k_fast·(dominance − slow_dominance)`

  三轴衰减项**不退向固定数值**，而是退向**同一 chat 当前的慢情感态值**（群聊退 per-group 慢情感态，
  私聊退 per-user 慢情感态——两者在私聊天然重合）。

- **慢情感态**（新增层）：天级，连续衰减、**无硬重置边界**（"天级"只是时间常数量级，不是每日归零
  重来），**per-user + per-group 对称 3 轴**，两个作用域各自独立维护一份：
  - **per-group**：低通滤波该 chat 的快情感态（`slow += k_slow·(fast − slow)`），零新输入源。
  - **per-user**：复用快层同一套互动极性表/结局分类器，但**按发言人个人归属**独立累积
    （`slow += f_user(该用户个人发言事件) − k_slow·slow`）——不能简单去追房间级快情感态，因为群聊里
    快情感态是房间共享值，追它会分不清是谁的贡献。per-user 慢情感态**持续更新**（不管群聊私聊），
    但**群聊场景下快情感态只读 per-group 慢情感态，从不读任何个人的 per-user 慢情感态**（无需设计
    混合权重）。
  - 慢情感态自身衰减向**中性零点**（没有更上层的锚点可退）。

资源态推 energy 这一既有项**保留不变**（曾在本轮草稿中被无意漏抄，已订正补回）。

三轴、双层，全部是 clamp 过的纯函数（时钟/随机可注入）；单次更新包单一 DB 事务，失败即整体不提交
（承 [ADR-0013](0013-crash-recovery-and-side-effect-contract.md)）。

### 拒绝了（本轮追加）

- **persona port 数值基线** `(valence0, energy0, dominance0, k)`：完整机制，但用户判定"人设不需要
  进数值方程"，改用纯 LLM 解读层——省一整套 persona-port 配置面，双时间尺度本身已提供温度的持续载体。
- **dominance 参与自我披露合成**（三轴合成 `f(valence, trust, dominance)`）：会与 valence(倾向)+
  trust(封顶) 的既有两层分工打架，需另写死合成公式/权重；改为 dominance **专管进取性、完全不碰自我
  披露**。
- **反思-offset 与沉默预算合并成单一"interest"标量**：两者形状根本不同——沉默预算是**令牌桶**（硬
  资源约束，答"能不能"），反思-offset 是**阈值 base+offset**（软倾向，答"想不想"），合并会丢失"很想
  接话但被限流"这种状态的表达能力。**沉默预算保持独立子系统，不进情感表**（详见 ADR-0006 本轮更新）。
- **反思-offset 泛化成宽作用域 mood 层**（同时调打字速度/自我披露/进取性）：对抗校验四视角全部
  CONFIRMED 拒绝——[ADR-0011](0011-technology-selection.md) 阈值不跨层契约只批准了门控阈值一处用
  base+offset；泛化会让共享结局分类器在同一靶子（dominance）上重复计入，且会重新打开刚刚才围死的
  自我披露三方合成问题。**反思-offset 保持单一标量，只调门控阈值，作用域钉死 per-chat**（见
  ADR-0006 本轮更新）。
- **per-user 慢情感态低通滤波房间级快情感态**：快情感态在群聊里是房间共享值，追它会分不清个人贡献，
  改为 per-user 慢情感态自己另开一套按发言人归属的输入源。
- **per-group 慢情感态另开独立聚合输入**（不追快层）：与 per-group 快情感态本就同为房间级、无归属
  冲突，没必要重复写一套聚合逻辑，直接低通滤波快层即可。
- **慢情感态每日硬重置**：会让它没法当排序/持续性来源用；改为连续衰减无重置边界，"天级"只描述时间
  常数量级。
- **慢情感态按 per-user/per-group 做不对称维度**（如 per-user 降 2 维，因疑似与 trust 重叠）：用户
  明确取"哪怕有潜在冗余，数据没证实前不先合并"，两个作用域对称保留 3 维（详见 ADR-0008 本轮更新）。

### 取代/关系（本轮追加）

层叠于本 ADR 既有决策之上（标量+机械更新+中央调节器不变，仅扩维度+双时间尺度+人设归位）。牵动
[ADR-0006](0006-agency-and-drive.md)（反思-offset 作用域钉死 + 与沉默预算/dominance 快路的关系）、
[ADR-0008](0008-relationship-network.md)（关系轴与慢情感态的重叠已排查，见其本轮更新）、
[ADR-0011](0011-technology-selection.md)（阈值不跨层契约，本轮验证未违反）、
[ADR-0014](0014-environmental-awareness.md)（tier-1 传染仅喂 energy，本轮订正确认非变更）。

## 更新（2026-07-06 已读延迟窗，见 ADR-0017）

快情感态 energy 方程新增一项**昼夜节律 nudge**：`energy += f(互动极性) + 资源态推送 + ε·群传染速率 +
昼夜节律nudge(time) − k_fast·(energy − slow_energy)`。深夜时段给该项一个额外向下的值。这是为已读延迟窗
（判断反应延迟时长）接入"深夜"因子而开的入口——**新 gate 本身不单独读墙钟**，只读 energy，保持本 ADR
"情感态是所有拟人参数唯一中央调节器"的边界不被绕过。昼夜节律 nudge 的具体幅度/时段窗口留实现期按
ADR-0011 阈值三层分类标定。

## 更新（2026-07-08 第三方项目对照 grill）：容量压制 + 非对称锁定区

对照第三方项目 ackem（AGPL-3.0+CLA，仅借鉴动力学思路非代码）的情绪数值动力学设计，为三轴机械更新
补一条抗溢出/抗撕裂约束：**每轴按当前值动态压缩新增量**（越接近上下界，同一原始增量产生的实际
变化越小，如 `Δ_applied = Δ_raw · (1 − |value|/cap)`）；**高位区间抑制负向冲击、低位区间抑制正向
冲击**（非对称锁定区，如 valence 已很高时一次小挫折不该让它断崖式下跌，已很低时一次小确认也不该
让它瞬间回暖）。这是对既有 clamp 过的纯函数更新方程的动力学细化，**不改变三轴/双时间尺度的既有
结构**，具体压缩系数/锁定区间留实现期按 ADR-0011 阈值三层分类标定。

## 更新（2026-07-10 第三方项目对照 grill 第二轮）：抗刷 + 负性偏差 + 未获回应输入源

延续 2026-07-08 第三方项目对照 grill（见 `docs/research/2026-07-08-other-projects-survey.md`），本轮
对照新收集的第二批项目（见 `docs/research/2026-07-10-other-projects-survey-2.md`），为三轴机械更新
方程再补三条细化，均**不改变三轴/双时间尺度/中央调节器的既有结构**：

- **重复同向刺激时间窗衰减**：短时间窗内收到同一分类标签（共享结局分类器）的重复刺激，后续 delta
  按衰减系数打折——防止"我爱你我爱你我爱你"这类刷屏把情感态数值反复推高。这是**同一调节器内部的
  幅度 refinement**，不是新轴、不是新的并行调节器。来源：Drivesoid（15分钟窗口内同标签衰减×0.7）与
  jiwen（`valenceDiminishWindow/Factor`）**两个互不相关项目各自独立实现了同一机制**，收敛证据较强。
  窗口时长/衰减系数留实现期按 ADR-0011 阈值三层分类标定，本轮不写死数字。
- **valence 轴负性偏差衰减**：valence 为负时向慢情感态回摆的速度比为正时更慢（负性偏差，心理学有
  实证支撑）。**明确只作用于 valence 轴**，不套用到 energy/dominance——这两轴没有对应的心理学依据，
  硬套只是无理由的复杂化。与 2026-07-08 已采纳的"非对称锁定区"（管推力大小随数值所处位置变化）是
  不同维度的不对称，两者共存不冲突。来源：Drivesoid（16 维度模型里焦虑/沮丧/恐惧类 tau 显著长于
  积极维度，本轮做了维度映射——旧规格没有对应的具名情绪轴，落到 valence 自身的恢复速度上）。
- **新增输入源：未获回应升级**：己方主动发出的、有分量的消息迟迟未获对方回应，按重要性门槛 + 阶梯式
  时长门槛触发后，可影响 fast layer 的 valence/energy delta。这是**新增一个 delta 输入源，不是新增
  轴**。与 [ADR-0018](0018-temporal-awareness.md)"距上次交互"（泛化沉默感知，声明性文本、不进方程）
  是两件不同的事——本信号窄口径、具体到"发出去的消息没被回应"，边界见 ADR-0018 本轮更新。判定"是否
  已回应"复用 [ADR-0006 本轮更新](0006-agency-and-drive.md) 的 Recall 冷却计时器两段式状态，不新开
  追踪。门槛数字/分级同样留实现期标定。来源：Drivesoid（`checkUnansweredMilestones`，30分钟/1小时/
  2小时阶梯）。

### 拒绝了（本轮追加）

- **睡眠/觉醒离散状态**（Drivesoid `sleep.status∈{awake,asleep,interrupted}`）：旧实现目前没有真实
  的睡眠/觉醒信号输入（不同于 Drivesoid 配对硬件/自报的场景），QQ 场景下只能靠墙钟猜；做成离散状态机
  会同时撞两条已关闭的红线——情感态单一调节器（这会是 energy 之外/之上的第二层状态）与机械连续更新
  无离散跳变（先例：重逢冲击模型已被 2026-07-08 那轮拒绝）。Drivesoid 想捕捉的"夜间恢复更快"这个
  洞察，留给已有的昼夜节律 nudge（见上"更新（2026-07-06 已读延迟窗）"节）曲线形状去表达即可——具体
  曲线形状本就留待实现期按真实数据标定，这里只是多一条实现期参考，不算决策变更。
- **自主非联系类主动行为 `find_activity`/`immersion`**（jiwen）：YAGNI——沉默就是沉默，LLM 想解释
  "这段时间在忙什么"，人设层现有的叙事自由已经能达到同样的观感效果，不需要 core 追踪一个不影响任何
  真实决策的新状态。呼应 [[feedback_no-fake-mistakes-for-humanizing]] 同类精神：不为"显得有自己
  生活"这个观感目标去构造一个本不存在的可查询状态。
- **傲娇/嘴硬轴对另一轴的硬否决分支**（jiwen `pride`）：这个"轴否决轴"的离散分支结构与已经两次拒绝
  过的"情感态之外开第二调节器"（offset 泛化成宽 mood 层、自我披露三方合成）精神同构。功能需求已被
  dominance（房间级进取性）+ 人设解读层完整覆盖——"嘴硬"人设完全可以体现为持续偏低的 dominance
  （推高主动开口触发阈值），嘴硬感本身是人设解读层怎么演绎这个低 dominance 状态的问题。
- **黑名单→强制求和的无门控绕过**（Bome）：与"所有主动触发一律走门控，无绕过"的既定设计 + 红线③
  （衰减+可抢占，非目标必达）冲突。就算把"拉黑"抽象成"关系严重恶化"，[ADR-0008](0008-relationship-network.md)
  的 `tension` 轴已经在连续建模这件事，不需要一个特殊触发器绕开两级门控/沉默预算去追求"求和必须成功"。

## 更新（2026-07-11 第三方项目对照 grill 第三轮）：快情感态被 mood_congruence 只读复用

已采纳——快情感态的 `(valence, energy)` 现被三因子召回复用为 **mood_congruence 输入源**（情感一致性
召回，详见 [ADR-0009](0009-memory-engineering.md) 本轮更新）：记忆召回排序会按"当前情感态"与"记忆
写入时情感标签"两者的相似度做偏置，并配一道非对称护栏——valence 为负时该项打折/失效，防止负面情绪把
召回结果也拖向同一方向、形成自我强化的情绪螺旋。**本 ADR 不重复该机制的打分细节**（记在 ADR-0009），
只记录情感态被下游复用这一事实及其边界：mood_congruence 是**纯只读消费方**，只读取本 ADR 三轴机械
方程算出的数值，不反向写回、不新增任何影响情感态自身衰减/nudge 的输入项，不违反"情感态数值方程只由
本 ADR 定义的机械公式驱动"这条贯穿本 ADR 历次更新的既有原则。来源：**Ombre-Brain**（`bucket_scoring.py`
情感坐标欧氏距离打分，仅借鉴设计理念非代码）。

## 更新（2026-07-30，issue #94 实现期）：`f(互动极性)` 终于有了产出方

本 ADR 的核心方程 `valence += f(互动极性) − k_fast·(valence − slow_valence)` 里的
`f(互动极性)` **此前从来没有产出方**：`valence_raw_delta` 这个参数名在整个 `src/` 里只
出现在 `affective_state.py` 自己的签名与函数体内，两个 `update_fast_state` 调用点
（环境信号 tier-1、反思闭环）一个都不传。于是 valence 快层 / 慢层 per-user / 慢层
per-group **三层全部恒为 0**，下游三处全是死码：`recall` 的 mood_congruence 负性护栏
（issue #67 称"唯一不可省略的行为约束"）、`reflection` 的 `annoyed` 判定（三态结局分类器
实际只跑两态）、自我披露的 valence 倾向半边。更值得警惕的是精化层反而全建好了——
`k_valence_negative` 的构造校验、`last_stimulus_label` 抗刷槽位都在，整个子系统只缺
最底下那块砖。

- **产出方 = Delta 压缩那次 LLM 调用的第四个搭便车字段**（零额外聊天补全调用，同
  `importance` 打标先例；不碰前台回复路径，不撞"红线1"）。抽取 schema 新增
  `interaction_polarity`（整批，喂快层）与 `speaker_polarity`（逐发言人，喂慢层
  per-user——本 ADR 的 per-user 层就是为了区分个人，群里一个人友善一个人敌意不该拿到
  同一个增量）。缺失/类型非法/非有限值一律 fail-closed 到中性 0，越界钳制。
- **否决了本地廉价启发式**：「互动极性」是语义判断，中文聊天的关键词情感启发式很弱，
  而 valence 是三处机制的输入源，判错会扩散。
- **否决了复用 `Outcome` 分类器当产出方**：`reflection.classify_replied_outcome` 是拿
  valence 变化判 `annoyed` 的，valence 依赖它就成环。正确链条是
  **产出方 → valence → outcome → dominance**，此前断在最根上。
- **写在 cycle 内，不是"接线那两个现存调用点"**（对 issue #94 AC 措辞的有意偏离，已征询
  用户）：那两个调用点分别在环境信号 tier-1 分支与反思闭环里，**都跑不到普通对话上**
  ——纯聊天部署永远等不到它们触发，按字面接等于产出方对最常见的场景不生效。
- **快层只写 valence 轴，energy/dominance 原样保留。** `update_fast_state` 让三轴各自
  向慢层衰减一步，而这一步是**调用驱动**的（不看经过时间）；新增一个调用源若顺带推动
  另外两轴，等于给它们加一个"每个压缩周期多衰减一次"的驱动源。同理**没有极性信号的
  那一轮一次都不读不写**，也**不给模型没提到的发言人补中性 0**（补 0 不等于不动，那会
  让他白挨一次慢层衰减）。
- **慢层 per-group 在同一处跟一次**：它没有自己的输入源（定义就是低通滤波快层），而
  `update_slow_group_state` 全仓唯一的调用点在 tier-1 分支里，纯聊天部署走不到——不跟
  这一次，第三层在那类部署下仍然恒为 0。
- **抗刷折扣暂不做，这里有一层归属反转要记住**：本 ADR 2026-07-10 更新把
  `last_stimulus_label`/`last_stimulus_time` 定义为**互动极性刺激分类**的槽位（举例
  "我爱你我爱你"式刷屏），也就是说这对槽位的指定主人正是本次这个产出方；但**实际占着
  它的是 tier-1 环境信号 energy 轴的抗刷判定**（`ambient_energy_raw_delta` 在写它）。
  issue #94 不去收回这个槽位（那要改 tier-1 的抗刷行为，是独立决定），因此也不做极性侧
  抗刷，改为依赖调度频率兜住（Delta 压缩间隔默认 300 秒 = 每个 chat 每 5 分钟最多推一次
  valence），并原样保留那对字段不覆盖 tier-1 的状态。**要做极性抗刷的那一天，先决定
  槽位归谁**。
- **事件 mood 标签仍取"本轮 cycle 开始时"那个值**（issue #67 的既有定义），所以推动极性
  的那一批自己的事件标签仍是 0，下一批才带上。改用更新后的值有它的道理（那条事件本来
  就出自这批对话），但属于另一个决定。这个顺序现在有测试钉住
  （同一批既有极性又有事件候选，是两种顺序唯一会给出不同答案的形状）。
- 系数 `DXKUMA_VALENCE_POLARITY_SCALE` 默认 0.3，**刻意大于** `annoyed` 判定阈值 0.15
  ——单次强负面互动就足以让 `annoyed` 成立，否则三态分类器实际仍只跑两态。有守卫钉住
  这条不变量。均为保守默认，待真实数据标定（ADR-0011 阈值三层：这是"系数"不是"阈值"，
  不参与情感态调制、也不被反思 nudge）。

## 更新（2026-08-13，issue #124）：昼夜节律 nudge 落地——读时施加，`energy` 语义改变

2026-07-06 更新节把昼夜节律 nudge 写进了 energy 方程本体，但截至本次之前只有两处
"这不是我"的空 docstring——issue #123 曾经在 `read_delay.py` 里放过一个字面不违反
"新 gate 不单独读墙钟"、但实质上就是本 ADR"拒绝了"节点名否决的"新 gate 与 energy
并列各自读时钟"那个形状：它确实读了 `datetime.now()`，算出的调整量却只喂给已读延迟
窗自己的 delay 计算，门控/打字节奏/mood_congruence 三处既有消费方完全看不到——技术
上绕开字面否决，实质上没有兑现"深夜只能经 energy 本身接入"这句话。issue #124 撤掉
了那个局部版本，正式落地：

- **落点 = 读时施加，不是写驱动**（AC 给的二选一之一，另一个是仿 `_apply_interaction_
  polarity` 的"周期写驱动 + 只取 energy 轴"手法，issue #124 评估侧裁决选读时）：新增
  `affective_state.circadian_energy_nudge(now, *, start_hour, end_hour, amount)`
  纯函数（`[start_hour, end_hour)` 区间取 `amount`，判定逻辑与 issue #123 的占位版本
  逐字一致，只是搬了家）+ `get_effective_fast_state(storage, chat_id, *, now=None,
  circadian_start_hour, circadian_end_hour, circadian_amount)`——快情感态的唯一
  "生效读口"，`now` 缺省时读真实墙钟，是**全仓唯一**允许为 energy 相关计算读墙钟的
  地方。
- **语义变化**：`AffectiveState.energy`（经这个读口读出的那份）从"纯存储值"变成
  "存储值 + 读时修正"——`get_fast_affective_state` 返回的存储值本身不变（这条 nudge
  不落库），但下游任何要用"当前 energy 做行为判断"的地方，都该改走
  `get_effective_fast_state`，不能再直接读存储值当作"当前 energy"。
- **不新增 `update_fast_state` 写入驱动源**：那个函数的三轴衰减是调用驱动的（不看
  经过时间，见 2026-07-30 更新节"每个压缩周期多衰减一次"那条教训）——选读时施加
  正是为了不重犯 issue #94 刚防住的错。`replace(state, energy=nudged_energy)` 只碰
  energy 轴，valence/dominance 原样保留，与 `_apply_interaction_polarity`"快层只写
  一个轴"是同一条先例，只是从写时挪到读时。
- **四个消费方全部改走这个读口**：门控（`gate_pipeline._evaluate_unified_gate`，
  `affective_state` 参数缺省时的内部读取分支——Drive Tick/即刻追问两条不传覆盖参数
  的调用方因此也受益）、打字节奏与 mood_congruence 召回打分（`RuntimeLoop` 两处，
  经 `RuntimeLoop._effective_fast_state` 私有封装）、已读延迟窗（`entry_reactive.
  _debounced_flush`）。决策快照（`/why`）因此记的也是修正后的值——`_GateOutcome.
  affective_state` 的既有语义（"门控当时看的那一份"，issue #79）不变，只是它现在看的
  就是生效值。
- **归属边界不能只靠代码审查**：补了 AST 扫描守卫，钉住 `read_delay.py` 模块本身既不
  `import datetime`、也不出现任何 `X.now()`/`X.utcnow()`/`X.today()` 形态的调用——
  issue #123 那次违反正是靠人工审查漏掉的，这条守卫以后能在 CI 里挡住同类回归。
- 幅度/时段窗口沿用 issue #123 落地的保守占位值（`DXKUMA_CIRCADIAN_ENERGY_NUDGE_{start_hour,end_hour,amount}`），待真实数据标定，config 字段本身不用改。

## 更新（2026-08-13，issue #125）：per-user 慢层私聊作用域修正 + 反应式路径补自我披露

情感态收尾两处收口，均因 issue #94 已落地 valence 产出方而改动面变小。

**一、`delta.py::_apply_interaction_polarity` 私聊场景读写错作用域**（本 ADR"双时间
尺度"节"私聊退 per-user 慢情感态——两者在私聊天然重合"这条判在这里之前一直没有代码
落实）：

- 修正前对私聊 chat_id（`{room_id}.p`）也无条件 `get_slow_affective_state("group",
  chat_id)`，快层衰减目标查的是一份没有任何读者能对得上号的"group"记录。改为按
  `is_private_chat_id(chat_id)` 分流：私聊读 `("user", chat_id.removesuffix(".p"))`，
  群聊分支代码路径零改动。
- **对方 id 用 `chat_id.removesuffix(".p")` 机械换算，不采用 issue #125 AC 字面建议
  的"从 speaker_polarity/delta entries 取对方 id"**（对 AC 措辞的有意偏离，同 issue
  #94 2026-07-30 更新节"写在 cycle 内，不是接线那两个现存调用点"那次先例，已在两轴
  对抗校验中核实并采纳）：`speaker_polarity` 完全依赖 LLM 抽取回填，`delta.py` 对它
  没有任何"是不是对得上 chat_id"的校验；机械换算复用 `reflection.py::_apply_outcome`/
  `runtime_loop.py` 已有的同一手法，不依赖模型输出准确性。
- **私聊场景下 per-group"跟随更新"（856-862 行那次低通滤波写入）整段跳过，不写
  `"group"` 也不改道写 `"user"`**：曾评估过"改道写 user 作用域，顺手给 per-user 的
  energy/dominance 一个产出方"的方案，两轴对抗校验确认这条路会复活本 ADR"拒绝了"节
  明文否决过的方案本身——"per-user 慢情感态低通滤波房间级快情感态……改为 per-user
  慢情感态自己另开一套按发言人归属独立累积"这条决策不区分群聊私聊，`reflection.py::
  _apply_outcome`（全仓唯一纯私聊路径）面对完全相同的处境时，选的正是 per-user 自己
  的累积函数（`outcome=`），不是复用 per-group 的追逐函数。该方案已否决，不落地。
- **per-user 慢层 energy 轴本票维持零产出方**（issue #125 AC 给出的第二个选项："显式
  记为维持只写 valence"）：#94 给出的"不做理由"（衰减调用驱动，多喂一轴等于多一次
  衰减驱动）仍然有效，本票没有新的、经过校验的 per-speaker energy 信号来源可喂——
  上一条"跟随更新改道"是唯一考虑过的候选方案，已经因为撞 ADR 被否决。产出方留给
  未来票。

> **2026-12-10 二轮复核**：per-user 慢层 energy 已有产出方——`update_slow_user` 接
> `energy_delta`（`storage/affect.py:199,212`），本节"零产出方"已过时。

**二、反应式路径补自我披露渲染**（本 ADR"决策"节"情感态升为所有拟人参数的中央调节
器……自我披露倾向"——此前只有 Drive Tick 的 `assemble_light_context` 落了地，`run()`/
`run_callback()`/`run_environment_signal()`/`run_immediate_followup()` 四条反应式
入口被搭话时模型只看得到关系四轴，看不到自己的情感态三轴）：

- 两条共用组装管线（`_full_frozen_snapshot`、`_run_event_driven_turn`）各补一次
  `render_affective_state_fact(effective_state)`——直接复用 Drive Tick 已用的同一
  份渲染函数，不另写，避免两条路径渲染格式分叉。四个公开入口共用这两条管线，改一处
  自动覆盖全部。
- **只读一次，往下传给 `_recall_events`/`_scored_events` 复用**（`affective_state`
  覆盖参数，同 `entry_reactive.py::_debounced_flush` 把已读快情感态传给
  `_evaluate_unified_gate` 的既有"读过就复用"先例）：mood_congruence 权重命中时不再
  为它单独多打一次存储读，权重关闭时也不因为新增自我披露而多打第二次——`get_fast_
  affective_state` 每轮调用次数固定为 1（此前是 0 或 1，取决于 mood_congruence 是否
  命中）。

## 更新（2026-08-17，issue #136 实现期）："未获回应升级"落地，群聊作用域裁定 + AC 字面偏离留痕

"未获回应升级"（2026-07-10 本轮更新新增的输入源）落地——新增 `unanswered_escalation.py`
模块：己方发出一条 `expects_reply=true`（issue #42 既有自报字段）的消息迟迟未获对方回应，
按阶梯式时长门槛施加逐档加重的快层 valence/energy 负向 delta；一旦真的等到回应，清掉待
升级记录，不再继续施加。只驱动 fast layer 的 valence/energy，不接 dominance（`update_fast_
state` 无条件对三轴各跑一次 `decay_toward`，dominance 落库时用 `replace()` 只截取
valence/energy 两轴，仿 issue #94 `_apply_interaction_polarity` 先例，避免它无端多挨一次
衰减），也不接慢层（这个信号是"投递未获确认"的代理信号，不是对方真实情感倾向的证据，写进
天级慢层基线会引入一个没有对称正向修正的单向噪声源）。

**群聊作用域，与本节原文预期不同——本片显式裁定并留痕**：原文写"复用 Recall 冷却计时器
两段式状态"时，群聊确实还没有对应的"是否已回应"信号（issue #133 补群聊追问、issue #133
的 `chat_activity.py` 双覆盖分流都是本节之后的事）。对抗式设计校验核实：这个"仅私聊"限定
是历史遗留，不是架构限制——现在 `reflection.py::run_reflection_cycle` 早就把"是否已回应"
判定做成了 chat 类型无关的双锚点分流（私聊读 `ReconnectCooldownState`，群聊读
`ChatActivityState`）。本片直接复用这份分流（抽成共享函数 `proactive_reconnect.
resolve_last_interaction_at`，`reflection.py` 原有的内联重复分流一并收敛掉），**私聊/群聊
都支持**，不再限定私聊。

**继承的已知精度局限，不在本片修复范围**：`ReconnectCooldownState.last_interaction_at`
是被多个写者共享的状态——门控拦下的真实回复不会推进它（假阴性）；Drive Tick 自己的主动
发送会用 `apply_partial_relief` 部分前移它（假阳性）。这两条精度缺口是
`reflection.py::attempt_status`（issue #41/#133）早已继承并接受的既有状态，本片只是这份
状态的第三个只读消费方，不引入新问题，也不在本片范围内修补。

**AC 字面偏离，已核实并留痕**：issue #136 AC 同时写了"结合 `expects_reply` 标记"与"config
新增重要性门槛"两条——本片选 `expects_reply` 直接作为"有分量"的判定标准，**没有另外新增
一个独立的连续"重要性"数值字段**，"重要性门槛"这条 AC 条目因此没有对应的独立 config 项。
理由：仓库没有更好的现成连续信号（`delta.py` 那个 1-10 的 `importance` 量表语义是"这条待
存记忆值不值得记"，服务异步 Delta 压缩批处理，时效对不上本节阶梯式的小时级检查）；本地
文本长度/疑问句启发式已被 [ADR-0025](0025-immediate-follow-up.md) 明确否决。`expects_reply`
本身也不是"有分量"的精确语义等价——它是为"该不该在几分钟内检查一次要不要追问"这个窄场景
校准的自报字段，不是"这句话被无视会不会有情绪重量"，两个消费方现在共用同一个 bit、模型
标记时并未被告知第二层后果，是一处已知局限，接受它、保守起步，留待真实数据观察是否需要
更精细的信号。同 issue #94/#125 先例：技术判断优先于机械满足 AC 字面文本，但必须显式留痕。

**阶梯式升级的一处修正**：设计初稿曾设想"一次扫描只推进一档"，对抗式验证指出这会在扫描
间隔粗于档间隔/调度延迟/记录创建时已积压等场景下静默丢掉中间档位的惩罚量——改为累加全部
新跨过档位的 delta（`_crossed_tier_deltas`），不静默丢档。

调度落点：新增独立的 `DXKUMA_UNANSWERED_ESCALATION` 定时作业（`entry_offline_jobs.py`），
扫描间隔单独配置（`DXKUMA_UNANSWERED_ESCALATION_INTERVAL_SECONDS`，不与
`DXKUMA_REFLECTION_INTERVAL_SECONDS` 共用——后者同时管着有 LLM 成本的反思延迟）。本 cycle
零 LLM/embedding 调用，不需要 `_pool_is_broken` 熔断闸。

**两轴 review 补一处未留痕的范围收窄**：初稿只在 `entry_reactive.py`（回复用户消息）接了写入点，
`entry_drive_tick.py`（Drive Tick 主动重连发送）完全没有接——而本节"己方主动发出的、有分量的
消息"这个措辞、以及 `proactive_reconnect.apply_partial_relief` 的唯一调用点，指的正是 Drive Tick
这条主动出口，不是反应式回复。已补上：`entry_drive_tick.py` 里 `apply_partial_relief`/
`record_proactive_attempt` 紧邻处同样接了 `record_unanswered_escalation`（`expects_reply=true`
时触发，与反应式那条判定逻辑完全一致）。

## 更新（2026-08-17，issue #101 文档批）：资源态推 energy——留痕

"双时间尺度"节 energy 方程（本文件第 71 行）与其后 2026-07-06 更新节（第 125-126 行）
里的**资源态推 energy** 这一项是已拍板的既有项，数据源是 **运行侧资源状态**（其载体
port 的去留见 #103 待拍板清单）；该 port 未建期间，该项恒为零输入。"core 里不存在资源
态"正是设计要求的状态（[ADR-0010](0010-operations.md)"core 无经济概念"、
[ADR-0001](0001-standalone-core-and-ports.md)"资源、经济规则由本仓通过 port 实现"），
不是设计缺口。另留一处真实文档缺口：旧规格文档集从未定义过"资源态"具体是什么量（来源
在旧规格仓的旧 ADR-0006），实现期需要一句口径。

> **2026-12-10 复核**：口径与采集已按下文节落地，见 [gaps.md](../gaps.md)。

## 更新（2026-12-10）：资源态口径与 energy 下推落地

- **口径**：资源态 = 宿主运行压力 `pressure = 0.6×CPU 利用率 + 0.4×内存占用`（各 0..1，
  夹紧），即"机器有多忙"，不是经济预算。
- **采集**：`presence/resource.py::HostResourceProbe`（psutil），在入站 ambient beat 采样；
  30 秒缓存，失败也缓存空值避免连打并跳过本次。`DXKUMA_RESOURCE_PROBE=0` 关闭。
- **方程**：只向下推，`delta = -max(0, pressure - baseline) × scale`（baseline 默认 0.5、
  scale 默认 0.2），贴基线不奖励；走既有 `apply_ambient` 的 energy 通道，不新增写入路径。
- 采样失败/无采集不影响回合；参数同属静态 config，待真实数据标定。

## 更新（2026-08-20，全 ADR 查漏第二轮）：`get_effective_fast_state` 消费方订正为五个

上面 2026-08-13（issue #124）更新节"四个消费方全部改走这个读口"这句枚举漏了一个：
`entry_admin.py::_run_why_query`（`/why_query` 命令）在同一张 issue #124 票内、该节文本
落笔之后的两轴 review 里被追加接线（"issue #124 两轴 review 5 项发现……`/why_query` 是
`get_effective_fast_state` 的第 5 个未接线消费点"），此后从未回填进这条枚举。

**订正：消费方共五个**——门控、打字节奏+mood_congruence 召回打分、已读延迟窗、决策快照
（`/why`，读的是快照里存的值，不直接调用这个读口）之外，`/why_query`（`entry_admin.py`
第 731 行）也直接调用 `get_effective_fast_state` 取当下生效值供假设性查询用。原节"四个"
改读"四个既有消费方 + `/why_query`"不改变本节其余决策，只订正这一处计数。

## 更新（2026-08-21，全ADR设计合理性对抗审查）：两处论证缺口，如实记录

经独立agent对抗式反驳后确认两处（均不改变既有决策，只补充记录）：

**① 两项机制的复合效应未评估**：2026-07-08引入的"非对称锁定区"与2026-07-10引入的"valence
负性偏差衰减"，在valence轴低谷区间的效果方向完全一致（都让情感态从低谷恢复变慢），本文件
仅以"两者作用于公式里不同的项"证明二者不冲突，但从未评估这两个方向相同的机制叠加后，情感态
是否会在低谷过度"粘滞"。[ADR-0011](0011-technology-selection.md)阈值治理政策要求具体系数
留实现期按真实数据标定，能解释"为什么不写死复合后的具体数字"，但不能解释"为什么没做一次
形式层面的健全性检验"（不依赖真实数据，只需检查公式渐进行为）——ADR-0008 有结构相同的
先例（"复合截断bug"，靠端到端测试才抓到，本项目方法论本就认可这类验证）。

**② 借鉴证据的"趋同"论证被过度概括，标定承诺无兑现路径**：2026-07-08至07-10短期内连续
采纳四项从第三方项目借鉴的机制，"多个互不相关项目独立实现同一机制，收敛证据较强"这个举证
方式实际只出现过一次（"重复同向刺激时间窗衰减"），其余三项各自单一来源，不构成"反复"。
更根本的是：每条更新节结尾都写"留实现期按真实数据标定"，但项目从未真正部署过，无真实用户
数据来源——issue #94/#124/#136 三次真正进入实现期时都原样写"待真实数据标定"，跨六周三轮
实现，标定从未真正发生。这类"留待真实数据标定"的后置校验条件目前没有兑现路径，风险比单条
机制的问题更根本（是全项目性的），留待后续如有必要再评估复核触发条件。

> **2026-12-10 二轮复核**：兑现路径已建（[标定 playbook](../calibration-playbook.md)、
> 决策导出与回放）；真实数据仍缺，见 [gaps.md](../gaps.md) 第 1 项。

## 更新（2026-12-10，重建版落地）：非对称锁定区补实现 + 复合渐进行为检验

核实发现 2026-07-08 拍板的"非对称锁定区"在重建版一直没实现（只有对称的 `1-|x|` 压缩 +
负性偏差），2026-08-21 ① 说的"两项机制复合"实际只剩一项。本次补齐并做不依赖真实数据的
形式检验：

- **实现**：`apply_bounded_delta` 在 `|value| ≥ 0.7` 时，对反向冲击的压缩再乘 `0.5`；
  同向冲击不受影响。0.7/0.5 是保守默认值，标定仍待真实数据。
- **检验中发现的真问题——边界吸收态**：压缩项贴边趋零，若快慢层同处 -1，正向输入
  产生的位移与衰减都趋零，`-1/+1` 会变成出不去也进不来的状态。修法是压缩留 `0.02`
  底线（贴边仍有位移）；这同时让 `0.99 + 0.5` 能到 1.0，属预期。
- **补的定性测试**：高位连挨三次反向冲击仍留在 >0.6；谷底持续正向输入单调回升不振荡；
  快慢同处 -1 时仍能爬出；同向冲击不被锁定误伤。复合方向确认为"低谷更粘、但不粘死"。
- 未做：复合后的具体系数标定。系数（0.7/0.5/0.02、快慢速率、结局增量）已按 ADR-0011
  落到 `DXKUMA_AFFECT_*` 静态 config，默认保守；标定收真实 QQ 数据后覆盖。

## 底物差异（本仓）

- 方程、衰减、传染、昼夜 nudge、未获回应升级、mood_congruent 打分全部无语义变化；实现搬入 harness，测试照搬。
- 注入改为每回合快照中的一段声明性事实；模态仍不写回情感态。
- 消费方（门控、linger、已读延迟、打字节奏、自我披露、召回偏置）逐一接线。

## 落点

- 模块：`affect/{state,decay,contagion,nudge,render}.py`
- 测试：`tests/affect/*`（自 `tests/test_affective_state*.py`）
- 迁移门：3
