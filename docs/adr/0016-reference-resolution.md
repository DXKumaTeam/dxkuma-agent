# ADR-0016 回指消解：写入侧二元 fail-closed 门控

> **移植自**旧规格 `docs/adr/0016-reference-resolution.md`（2026-12-05）。
> **定性**：保留（语义按下方底物差异改写；代码全部重写）。
> **底物**：Claude Agent SDK 回合、nonebot＋alconna/uninfo/all4one、无通道/CLI/常驻会话。

## 背景

research §A-8「话题记忆与回指」后半——"回指要置信度门槛防张冠李戴"（话题记忆前半见 ADR-0015）。既有
事件记忆（`events` + `event_participants` 多对多）、画像（per_user/per_chat）、Knowledge（ADR-0015）
写入都可能涉及"这句话说的是谁/哪件事"。Delta 压缩管线用 LLM 抽取时，若把"他/她/那个/这件事"这类代词/
模糊指代错认成另一个人或另一件事，就是研究里说的"张冠李戴"——写脏数据且难以事后发现（读的时候不会
报错，只是安在了错误的人身上，污染画像/事件记忆的可信度）。

## 决策

- **范围钉死写入侧**：只管 Delta 压缩抽取 profile/事件/Knowledge 时的代词/模糊指代解析，**不管读取/召回
  时的指代理解**——模型拿到正确记忆后自己能顺着当前上下文理解代词；"用户说'那个我们聊过的'，该召回哪条"
  是三因子召回本身的调参问题，不为此新造读时机制。
- **复用同一次 LLM 调用，零新增调用**：与 sensitivity 打标（fail-closed）、`importance` 打分、Knowledge
  候选判断（ADR-0015）**同一次 Delta 压缩 LLM 调用**顺带产出 `resolved_subject`（具体 user_id/event_id
  或 `null`）。
- **二元判断，不设数值置信度/阈值**：这是"要不要写"的闸门，不是需要参与排序运算的量（不像 `importance`
  要在三因子召回里参与打分）。`null` 本身就是 fail-closed 的触发信号（红线2），与 sensitivity 的类目硬
  覆盖同为分类式而非数值式判断，**不进阈值三层分类表**（ADR-0011）。
- **按写入目标区别处理失败（`null`）情形**（同一 fail-closed 原则，应用粒度不同，非两套规则）：
  - **事件记忆**：`event_participants` 可**部分填**——解析成功的参与者正常链接，模糊的那个直接略过，
    事件本身照常写入（本就是多对多，天然支持部分参与者已知）。
  - **画像更新**：天然指向单一具体主体，主体解析失败则**整条候选丢弃**——没有"部分画像更新"这种东西。
  - **Knowledge**：措辞本身多是群共享概念（黑话/规则），较少涉及具体人，回指模糊对它影响面小。
- **与别名（Name Alias）边界互补不重叠**：别名解决"提到了具体名字，反查是哪个 user_id"（已有确定指称，
  只是查表）；回指消解解决"根本没提名字、只有代词"这种更模糊的情形。两者输入天然分流（有名字走别名查表，
  无名字走本 ADR 的 fail-closed 推断），**不需要一个仲裁"先查别名再查回指"的调度层**。

## 拒绝了

- **也管读取/召回时的指代理解**（专门解析"那个我们聊过的"所指、据此调整召回查询）：读时代词理解交给模型
  自身语言理解能力 + 三因子召回质量，不新造"回指-召回桥接"机制，避免和三因子召回既有调参逻辑打架、多一套
  裁决。
- **数值置信度（1-10）+ 静态阈值**：更细粒度，但需要新进阈值三层分类表，且该数值的"标注一致性"比二元
  判断更难评估，在当前证据下收益不明显。
- **解析失败统一整条候选丢弃**（不分写入目标）：规则最简单，但会损失"事件确实发生了、只是有个参与者
  没认出来"这类部分有效信息，浪费事件记忆 `event_participants` 本就支持的多对多部分填能力。
- **新起独立 LLM 调用专做回指解析**：多一次前台/后台 LLM 调用，挤成本池；且与 Delta 压缩本就要读同一段
  原文，拆开调用只是重复付费、重复铺一遍上下文。
- **与别名表合并成一套统一实体解析器**：别名是确定性反查（名字→id，不会失败）；回指消解是概率性推断
  （代词→id，可能失败）。合并会让确定性查表也沾上"可能 fail-closed"的不确定性语义，污染别名表本来干净
  的"单向重建"定义。

## 取代 / 关系

- **填补** research §A-8 回指消解半（话题记忆半见 [ADR-0015](0015-topic-memory-knowledge-and-persona-lore.md)）；
  旧 ADR 零覆盖，全新增。
- **扩** ADR-0009 Delta 压缩管线（同一次 LLM 调用新增 `resolved_subject` 产出，零新增调用）。
- **复用不扩**：红线2 fail-closed（既有原则的新应用场景，非新机制）、ADR-0009 事件记忆 `event_participants`
  多对多结构（承载部分填）、别名表（职责边界互补，互不改动对方契约）。

## 备注（实现期跟进，不属本决策）

- Delta 压缩 prompt 里如何指导 LLM 判断"`resolved_subject` 该给具体 id 还是 `null`"的具体措辞/few-shot
  示例，属实现细节。
- 决策快照/`/why`（ADR-0010）是否需要记录"本轮因回指模糊丢弃了几条候选"供 admin 观测数据质量，留实现期
  按需加，复用既有决策快照基建。

## 更新（2026-08-17，issue #137 实现期）：`resolved_subject` 落地——仅 user_id 半，event_id 半明确留后续

`resolved_subject` 落地：`_EXTRACT_MEMORIES_TOOL` 的 `facts`/`events` 两类候选各自新增一个独立字段
`resolved_subject`（`string | null`，与 `scope_id`/`participants` 并列，不嵌套进 `participants` 数组
元素里），模型在同一次 `extract_memories` 调用里顺带产出——与决策节"零新增调用"承诺一致。`knowledge`/
`relations` 不加，理由见下。

**facts：`scope_id` 缺失时的 fallback，不覆盖已有值**。`scope_id` 类型放宽为 `string | null`（对齐
`participants` 已有先例，之前是纯 `string` 却又不在 `required` 里，prose 说"必填"但 schema 不强制，
自相矛盾），description 同步补上"仅结构化已知才填，仅凭代词推断的改填 `resolved_subject`"。解析层
（`_parse_candidate`）：`scope_id` 合法时不读 `resolved_subject`（置信度层级：结构化直接确定 > 代词
推断，不覆盖已经给出的判断，天然不需要仲裁两者冲突时听谁的）；`scope_id` 缺失/非法时retry读
`resolved_subject`，仍然给不出则维持原有的整条候选丢弃（ADR 决策节"画像更新失败即整条丢弃"不变）。

**events：并入 `participant_ids`，与 `participants` 合并而非替换**。ADR 原文"event_participants 可
部分填"把"解析成功的参与者"与"模糊的那个"描述为同一批参与者解析的两种结局（链接 vs 略过）——`resolved_
subject` 语义上是这批解析里"通过代词/模糊指代上下文推断出的那一个"，不是与 `participants` 无关的另一批
人。解析层（`_parse_event`）：`participants` 里 `null` 的过滤逻辑完全不变（不重写），额外读
`resolved_subject`，合法非空则去重后并入最终 `participant_ids`。

**已知局限（不在本片修复范围）**：`resolved_subject` 是标量，一次只能承载一个消解命中。同一事件候选里
如果有两个及以上不同的模糊指代，且都能分别消解到不同的具体人，只有一个会被 `resolved_subject` 捕获，
其余仍随 `null` 一起被略过——漏报不误报，fail-closed，符合决策节精神，但目前 schema 形状（标量而非
列表）结构性做不到"多个模糊指代各自消解"。多值消解需要把 `resolved_subject` 改成列表，或把
`participants` 改造成 `list[object]`，两者都是比本片更大的 schema 改动，留待真实数据显示这是高频
场景再考虑。

> **2026-12-11 落地**：事件主体改 `resolved_subjects` 列表，按出现顺序逐个并入
> participants；commit schema/解析/写入/回指审计同步，旧标量字段仍兼容读入。

**`events.py::EventRecord` docstring 不需要改写**：这句话原本描述了一个不存在的机制（"回指消解成功、
或结构化已知的参与者"），本片落地后它变成了准确描述——`participant_ids` 现在确实是"`participants` 里
结构化已知的条目 ∪ `resolved_subject` 回指消解命中"这个并集，与原句"回指消解成功、**或**结构化已知"这个
析取式字面对应，字面无需订正，只是背后的机制从不存在变成真实存在。

**`relations` 排除，本片显式声明为一处范围裁定**：`relations.user_a_id`/`user_b_id` 结构上与
`facts.scope_id`/`events.participants` 同属 sender_id 型主体判定，理论上有同样的代词消解需求，但
（a）本 ADR 决策节"按写入目标区别处理失败情形"从背景到决策通篇没有一次提到 `relations`——核实过
`RelationshipEdgeCandidate` 早于本 ADR 存在（issue #36，ADR-0008），本 ADR 枚举既有写入目标时漏掉了
这个更早的写入目标，不是权衡后的有意排除；（b）`relations` 有两个主体位（`user_a_id`/`user_b_id`），
直接照搬 facts 单字段 fallback 模式不成立，需要独立设计（`resolved_subject_a`/`_b`？还是一个字段+
额外标记该消解到哪个位置？）。本片不处理，留待后续单独评估是否需要新开 ADR 补丁。

**event_id 半明确留后续，留两条面包屑供未来实现者起步**（不只是"延后"两个字）：

1. `_build_prompt` 目前只喂"已知画像"（`current_profile`）/"已知话题记忆"（`current_knowledge`）两类
   上下文，**没有"已知事件"这一类**。event_id 半要做，第一步是给 LLM 一份"最近有哪些事件、id 是什么"
   的上下文（类比 `current_profile`/`current_knowledge` 新增一个 `current_events`-style 参数），否则
   模型连"这件事之前提过的那次"具体指哪个 `event_id` 都无从判断。
2. `EventCandidate`/`EventRecord` 目前没有任何"关联/合并到既有事件"的字段或语义（不像 Knowledge 有
   issue #134 的 `target_id` 机制）。event_id 消解出来之后应该写成新事件旁挂一个引用，还是触发某种
   合并，本 ADR 完全没有交代，是一个独立于本片的设计问题。

> **2026-12-10 二轮复核**：两条面包屑仍成立；2026-12-11 已按此落地，见下节。

## 更新（2026-12-11，落地）：event_id 半消解

- 快照的"近期事件"与"想起的相关事情"行加 `（id=…）`，模型据此可回填 event_id。
- `commit_memory` 事件 schema、`EventEntry`、`event` 表（迁移 0024）新增 `event_id`；
  落库为旁挂引用，不做合并——合并语义仍待独立设计。
- 仍不做：event_id 有效性校验（填了不存在也只是悬空引用）。

## 更新（2026-08-17，issue #144 评估拍板 + issue #146 实现期）：`relations` 补齐第四个写入目标，回指消解四类写入目标全部落地

上一节（issue #137）把 `relations` 排除列为一处待评估的范围裁定——本节记录评估侧拍板与实现期落地，
`relations` 现在是 `resolved_subject` 覆盖的第四个、也是最后一个写入目标（facts/events/knowledge/
relations 里 knowledge 本就按"措辞多是群共享概念、回指模糊影响面小"明确不加，其余三个写入目标全覆盖）。

**两个独立 `resolved_subject`，不是一个（issue #144 拍板）**：`relations` 有 `user_a_id`/`user_b_id`
两个主体位，不能照搬 facts/events 单一 `resolved_subject` 字段的形状——各配一个：`user_a_id` 结构化
已知（消息里明确点名）时直接填，只能靠代词/模糊指代推断时该位置留 `null`、改填 `resolved_subject_a`；
`user_b_id`/`resolved_subject_b` 同理，两侧独立判断、互不影响。这个形状本身已经覆盖"一方明确、另一方
需消解"的情形，不需要为这种子情况单独设计。

**任一位置最终未解析，整条候选丢弃**——比照**画像更新**的失败处理，不比照事件记忆的部分填：关系边结构
上需要两个具体端点才构成一条可查询的边，不存在"半条关系边"这种东西，与画像更新"主体解析失败则整条候选
丢弃"是同一种"天然指向具体单一目标、没有部分有效状态"的结构，不是事件记忆"多对多、天然支持部分参与者
已知"那种结构。

**落地（issue #146）**：`user_a_id`/`user_b_id` 类型放宽为 `string | null`（同 facts 的 `scope_id`
先例），新增 `resolved_subject_a`/`resolved_subject_b`，`required` 去掉这两个结构化字段、只留
`label`/`sensitive`。`_resolve_subject` 泛化成接受字段名参数（`field` 参数，缺省值不变），facts/
events/relations 三处共用同一条类型/非空校验。解析层（`_parse_relation`）：两个主体位各自独立走
"结构化值合法就不读 fallback、缺失才试 `resolved_subject_a`/`_b`"的 fallback-only 逻辑（同 facts
`scope_id` 精神）；`user_a_id == user_b_id` 的防御性丢弃检查放在**合并后的最终 id** 上，不是原始
结构化字段上——覆盖"A 结构化点名张三、B 靠代词也消解到张三"这种只有合并后才会暴露的重复。顺手补齐
`_build_prompt` instruction 里此前完全缺失的 `relations=` 抽取指导文本（相邻缺口，同一处顺手改，
不是本更新节的决策内容）。

## 更新（2026-08-21，全ADR设计合理性对抗审查）：fail-closed自我置信度无独立校验，如实记录

经独立agent对抗式反驳后确认：本ADR的fail-closed机制完全依赖同一次LLM调用对自己"该不该
给出resolved_subject"的自我置信度判断，没有任何独立校验或语料标定。对events/relations
这两类写入目标（与profile不同，它们没有[ADR-0009](0009-memory-engineering.md)
"tentative→confirmed"这类事后纠错缓冲），一旦这次自我置信度判断本身错了，没有二次挽回
机会。项目从未真正部署过，无真实数据支撑校验准确率评估，本条评估但不排期，追踪于
[issue #187](https://code.srcz.one/ProjectKuma/arise/issues/187)。

## 更新（2026-08-21，issue #187 grill）：两个候选方向都不现成，本条被issue #175事实阻塞

grill时核实上一节提到的两个可能方向，均不是"现成可选"：

- **置信度阈值方案**：全仓无任何"LLM结构化输出数值置信度+阈值"的先例——现有 confidence/
  score 字段（`gating.py` 的 `level1_score`、向量相似度阈值、`tier2_significance_score`
  等）全部是本地计算或向量库返回值，不是模型自报的。新增这类阈值还要过
  [ADR-0011](0011-technology-selection.md) 的治理方法论（标定方法：收真实QQ决策快照→
  离线回放调），项目从未部署，标定环节结构性走不通——与 [ADR-0005](0005-affective-state.md)
  grill时发现的"标定承诺无兑现路径"是同一个问题。
- **tentative/confirmed缓冲方案**：引用的参照系统（[ADR-0009](0009-memory-engineering.md)
  profile的tentative→confirmed自动晋升通道，issue #175 grill定案）本身还没有落地——全仓
  代码零命中，实现票 [issue #175](https://code.srcz.one/ProjectKuma/arise/issues/175)
  目前仍是"状态：智能体就绪"、未被实现。events/relations当前也确认没有任何中间态字段
  （`EventRecord`/`RelationshipEdge` 均无status/tentative字段），若要套用不是复用现成
  机制，是要连存储结构一起新建。

**处置：issue #187 维持"待评估"，不开实现票也不关闭——本票事实上被 issue #175 阻塞，
#175落地前"给events/relations引入类似机制"这个方向连参照实现都不存在，无法有意义地
评估细节，留待 #175 完成后再回头看。**

## 更新（2026-12-10）：阻塞前提解除——#175 晋升通道已在重建版落地

上一节把 issue #187 挂在 #175 上。#175 定案的 profile tentative→confirmed 原地晋升已在
重建版落地（`memory/write.py`，独立日期计数、N=2、`source=auto_promoted`），events/relations
若要套用，参照实现与存储字段形状现在都有了；#187 本身仍是待评估，不随本注自动开票。

## 更新（2026-12-10，issue #187 评估）：先补可观测，tentative 缓冲继续押后

#175 已落地（profile 原地转正 + 独立日期计数），阻塞解除后按上一节留的方向评估 events/
relations 套用 tentative→confirmed——结论是**只加状态标记不足以成立，暂不引入缓冲**：

- **events 没有天然的再确认来源**：事件是一次性描述，靠"同一事件再次被描述"匹配需要新的
  语义比对（甚至新 LLM 调用），且同样出自同一个模型，属于同源自我确认。
- **relations 有键可计数但确认不独立**：`(a,b,label)` 复发基本是模型再次解析到同一对，错了
  （张冠李戴对象固定）仍会稳定复发，计数通过不代表正确。
- **状态标记若没有晋升语义，行为完全不变**：读取侧本来就照常可见，只是多一列。

**本次落地第一小步——可观测**：commit 时把靠代词推断落库的主体记一条 `anaphora_inferred`
审计（round/chat、条数、最多 5 个样本，形如 `fact:<id>`），供 `/audit` 观测；结构化已知
主体不记。不写 decisions，避免每次 commit 顶掉 `/why` 的最近决策。

**重新评估的触发条件**（任一满足再回头看缓冲）：真实部署的 `/audit` 里出现可复核的错误
归属案例；或出现独立于同次推断的再观察信号（如双方再次被结构化点名）。届时需先回答两个
设计问题：events 用什么键匹配"同一事件"，以及 tentative 是否对读取侧隐藏。

## 更新（2026-12-11，#187 第二小步）：自评置信度 + 结构性浅校验（仍只观测）

在上一节可观测的基础上补两样东西，**仍不拦写入、不设阈值**：

- **模型自评置信度**：facts 的 `resolved_subject_confidence`、events `resolved_subjects`
  逐项 `{user_id, confidence}`、relations 两侧各自 `_confidence`、整批兜底
  `resolved_subject_confidence`；解析侧 clamp 到 0-1，缺省 null。`anaphora_inferred`
  审计随之带 `confidences`（与 samples 对齐）与 `min_confidence`。
- **结构性独立校验**：解析出的 id 必须在"本批发送人/mention id"或"近 1 天可见事件参与者"
  里出现过，否则计入 `unverified`。校验独立于模型自报，但只证明"对象在可见上下文里"，
  不证明"在可见对象里选对了"——这是它的天花板，如实记在审计字段名上。

不采用阈值/缓冲的理由仍是上一节三条：同源自我确认、没有独立再观察信号、状态标记不改变
行为。这批字段是给将来标定阈值攒材料；重新评估触发条件不变。

## 底物差异（本仓）

- 回指解析并入 commit 负载；`resolved_subject` 二元、`null` fail-closed；按目标区别处理照旧。

## 落点

- 模块：`memory/anaphora.py`
- 测试：`tests/memory/test_anaphora.py`
- 迁移门：2
