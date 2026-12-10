# ADR-0011 选型决策：substrate=any-llm、后端=PG+Qdrant、embedding/TTS/阈值治理

> **移植自**旧规格 `docs/adr/0011-technology-selection.md`（2026-12-05）。
> **定性**：改形（语义按下方底物差异改写；代码全部重写）。
> **底物**：Claude Agent SDK 回合、nonebot＋alconna/uninfo/all4one、无通道/CLI/常驻会话。

## 背景

ADR-0002 立"自研 loop、不用框架"时刻意把"用哪个库/哪个后端"全部搁置到本轮**选型 grill**（0002/0009/0010
均留有 deferred 悬挂）。本轮以**代码现状**为地基推进——核对旧实现仓库正确分支
（`platform/onebot-v11`，HEAD = `refactor: Migrate from LiteLLM to any-llm`）：旧实现**已从 litellm 迁到 any-llm**——
`plugins/interaction/llm/utils.py` 用 `langchain_anyllm.ChatAnyLLM`（包 `any_llm.completion`），embedding 用
`AnyLLMEmbeddings`（包 `any_llm.embedding`/`aembedding`），二者仍跑在 langchain `create_agent` + langgraph
`AsyncPostgresSaver`/`Store` + `deepagents` + Phoenix 框架内；后端 Qdrant + Postgres；TTS 经 DashScope
`HttpSpeechSynthesizer` 壳打兼容端点 `gpt-4o-mini-tts`。design.md 里"官方 SDK"的工作假设由此更新为 any-llm。

**强佐证**：旧实现已在**生产**用 any-llm 跑通 completion **与 embedding**——any-llm 的可用性、多 provider、embedding
覆盖均被实证。本 ADR 选 any-llm 与旧实现轨迹一致，且**再进一步**：旧实现走**非 langchain**，直用 bare `any_llm`，
不经 `langchain-anyllm`/`create_agent`/`langgraph`/`deepagents` 任何框架封裹（贯彻 ADR-0002 自研 loop）。

开发实跑 Python **3.14**（旧实现要求 `>=3.13`、`.pyc` 为 cpython-314 且已在 3.14 上跑 any-llm，
故 **any-llm 的 3.11+/3.14 兼容性经旧实现实证**）；旧实现声明 `requires-python` 原为 `>=3.10`。

## 决策

### 1. 后端归属：默认打包 PG+Qdrant（与旧实现同栈），port 仍可换

旧实现**自带默认参考实现**采用 **Postgres（结构化）+ Qdrant（向量）**，与旧实现现役栈完全对齐，只维护一条代码路径；
storage port 保持可替换。放弃"SQLite 零配置单文件开箱"卖点——定位对齐旧实现而非追求零依赖开箱。
core 仅对**向量契约**（维度可配、cosine、支持 metadata filter）有硬要求，不对具体库有硬要求。

### 2. Provider substrate：any-llm，弃 litellm/langchain/langgraph

自研 loop 底下的 provider 调用（completion/流式/tool 协议/embedding）用 **`any-llm`(mozilla-ai)**：纯库非框架、
底层调各 provider **官方 SDK**（不重实现不漂移）、响应归一为 OpenAI `ChatCompletion` 形状、支持流式/tools。
它同时满足"要多 provider + 嫌 litellm + 优先现成库 + 最小化"四条约束。**彻底出 langchain/langgraph/deepagents**。

- `requires-python` 抬到 **`>=3.11`**（any-llm 底线；旧实现已在 3.14 实证）。
- **embedding 走 any-llm**（`any_llm.embedding`/`aembedding`）——旧实现的 `AnyLLMEmbeddings` 已证实覆盖，无需 openai SDK 逃生口。
- 实现期须验证（旧实现经 `langchain-anyllm` 封裹用，旧实现用 **bare** `any_llm`，故这些仍需自测）：`api_base` 覆盖
  （第三方兼容端点必需）、**bare** completion 的流式 delta + tool_calls 形状供 parser 消费。

### 3. 结构化持久化：PostgreSQL via nonebot-plugin-orm

storage port 默认适配用 **`nonebot-plugin-orm`（SQLAlchemy 2.0 async + Alembic 迁移）**——NoneBot 生态标准、
旧实现已在用。模型**注册进同一 registry、迁移链共用**，插件集成最干净。core 经 storage port
与具体 ORM 解耦，纯函数内核可测性不受影响。

### 4. 向量：Qdrant via qdrant-client 直连

**`qdrant-client`(async) 直连**，丢弃 `langchain_qdrant` 包裹（顺势彻底出 langchain）。选 Qdrant 而非 pgvector：
专用向量库的 filter/payload/HNSW 调优强于 co-located pgvector，且复用现有 `VectorMemory` 心智。

### 5. Embedding：默认 text-embedding-3-small(1536)，API 非本地，维度冻结

- **用 API embedding，不用本地模型**（本地 bge/sentence-transformers 拖 torch 重依赖、给运行环境加算力，违背可发布最小化）。
- 默认 **`text-embedding-3-small`(1536 维)**——与旧实现现役一致、便宜、多语种对中文 chat 记忆的模糊召回够用；
  具体默认值不敏感（config 可换）。中文召回敏感的部署可 swap **DashScope `text-embedding-v3/v4`**（dxkuma 有账号）。
- **域规则（硬）**：Qdrant collection 维度建库时固定，**embedding 模型+维度是每部署一次性冻结的决策；换模型 = 全量
  re-index 迁移**。模型与维度必须 config 绑定，collection 创建读同一份 config。OpenAI v3 系支持 Matryoshka 降维
  （1536→1024/512 省存储、召回微损）作调优旋钮，默认仍 1536。

### 6. TTS：可选能力，不打包引擎，引擎无关 port 契约

TTS 非 core 硬约束——是**可选能力**（能力 port `probe()` 报是否支持语音，core 无则优雅降级为文本）。旧实现
**不打包任何 TTS 引擎**。资源 port 的 TTS 契约保持**引擎无关**：`synthesize(text, voice_id) → (audio_ref, char_count?)`；
`char_count` 喂经济 hook（扣星）。**发音/口癖 override（`mai→mai1`、`滴蜡熊→迪拉熊`）全归人格素材**（persona 侧预处理
文本或用引擎特性），不进通用 port——不同引擎对 pronunciation dict 支持不一，纳入会损契约干净度。旧实现保留现役
`gpt-4o-mini-tts`（现经 DashScope `HttpSpeechSynthesizer` 壳打兼容端点），按需可换，纯运行配置，不进旧规格仓。

### 7. 阈值治理：三层分类 + 回放标定，数字推迟

具体数字无真实 QQ 数据无法确定，本轮**不拍任何具体数字**，只钉治理模型：

| 层                                      | 谁定                    | 例                                                                                            |
| --------------------------------------- | ----------------------- | --------------------------------------------------------------------------------------------- |
| **静态 config**（结构/安全）            | 运维设，不自动改        | run_limit、智能体死循环熔断计数、per-能力预算、三因子权重 w1w2w3 初值、Qdrant score_threshold |
| **情感态调制**（per-chat 动态）         | 机械方程，系数是 config | 兴趣门阈值、打字速度、linger 概率、**门控阈值(基值)**                                         |
| **反思自动调**（有界步长，fail-closed） | 反思闭环在界内 nudge    | **门控阈值偏移(offset)**、per-chat 画像派生阈值                                               |

（门控阈值不跨层：**基值**归情感态调制层由机械方程产出，反思层只在界内 nudge 一个**偏移量**叠加其上，二者非同一量。）

标定方法：保守默认起步（接冷启动渐启）→ 收真实 QQ **决策快照** → 离线**录制回放**按指标调（主动误触发率 /
召回 precision@k / 降级率）→ 指定子集在界内在线自调。产物：带保守默认的 `thresholds` 参考 config + 一页标定 playbook。
**Hermes/OpenClaw 研究里的具体数字明令禁用为来源**（有幻觉嫌疑）。

> **2026-12-10**：流程产物已写，见 [docs/calibration-playbook.md](../calibration-playbook.md)；导出
> `gating/export.py` + `scripts/export_calibration.py`、回放 `gating/replay.py` + `scripts/replay_calibration.py`
> 已建（合成 fixture 测试），proceed 门控快照在 round 创建后回填 `round_id` 供 outcome 对齐；
> silent 在 round 之前就返回、本无 round，按级一已过参与回放。真实数据仍缺，数字未产出前保持保守默认。

## 拒绝了

- **litellm**（回退/作 transport）：**旧实现自己刚从 litellm 迁走到 any-llm**（commit `Migrate from LiteLLM to any-llm`），
  回头选它逆势——① 2026-03 供应链投毒（PyPI 1.82.7/1.82.8 凭据窃取）；② 重实现 provider 接口而非调官方 SDK、随上游漂移；
  ③ 胖依赖 + 版本 churn 施加给所有安装者；④ 旧实现 DX 差是本仓迁移的实测动因。
- **PydanticAI**：provider 覆盖最广、类型安全好，但**是智能体框架**（自带 run loop），只能拆用 model 层，逆着框架用，
  违 ADR-0002"不要框架"。
- **aisuite（Andrew Ng）**：轻，但历史上**流式支持弱**、活跃度存疑。
- **Bifrost**：Go 网关性能强，但**是独立服务不是库**，加外部服务、违最小化与可发布。
- **官方 openai SDK 单打 + 手写 native adapter**：依赖最稳最老，但多 provider 靠自研 adapter，违用户"能用现成库就用"的取向。
- **SQLite + sqlite-vec 零配置默认**（早先推荐）：单文件开箱好，但用户否；且 3.14/Windows wheel 可用性存疑、
  向量能力弱于专用库。
- **pgvector**（co-located 向量）：省一套服务，但 filter/HNSW 弱于 Qdrant，用户明确取 Qdrant。
- **裸 asyncpg + 手写 SQL/迁移**：最薄最快，但 8+ 张表 SQL 与迁移全手写、与旧实现的 nonebot-plugin-orm 两套迁移并存，
  代码面积大、违"别重造"。
- **本地 bge-m3 / bge-zh embedding**：中文控制力最强、无每调用成本，但拖 torch 重依赖、给运行环境加算力，不作默认。
- **旧实现打包默认 TTS 引擎（如 edge-tts）**：给零配置开箱，但与"对齐旧实现、非零依赖"取向不符，且硬塞引擎依赖给每个安装者。
- **现在就拍一套具体阈值起始数字**：无真实数据支撑，与 design.md"自行标定、禁用候选数字"相悖，实为拍脑袋。
- **全静态 config + 反思仅提案不自写**：更保守，但推翻已定 ADR-0006"有界步长自主写"——未重议该 ADR，故不采。

## 取代

关闭 ADR-0002 / 0009 / 0010 与 design.md 的 deferred 选型悬挂。substrate 由"官方 SDK 工作假设"→ any-llm（更新 0002）；
向量后端由"待选"→ Qdrant、embedding 落 text-embedding-3-small + 冻结规则（更新 0009）；阈值治理模型落三层分类 +
回放标定（扩展 0010 的成本/可测/决策快照）。

## 备注（实现期跟进，不属本 ADR 决策）

- `pyproject.toml`：`requires-python` → `>=3.11`；新增依赖 `any-llm`（bare，非 `langchain-anyllm`）、`qdrant-client`、
  `nonebot-plugin-orm`。本 grill 不改 pyproject，留实现期。
- 实现期验证清单（已被旧实现实证的划掉）：~~embedding 覆盖~~✓（旧实现 `AnyLLMEmbeddings`）、~~3.14 兼容~~✓（旧实现在跑）；
  **仍需自测**：bare `any_llm` 的 `api_base` 覆盖 + 流式 delta + tool_calls 形状（旧实现经 langchain 封裹用，未直证 bare 路径）；
  **单轮多步工具循环内 reasoning/thinking 内容块的往返处理**（2026-07-10 第三方项目对照 grill 第二轮，
  对旧实现 `agent_impl_old` 缺口再审计发现——不同 provider 对"是否要求原样回传 reasoning 块"
  要求不同，这是协议正确性问题、应由 any-llm 归一化，不是旧实现 core 该发明策略的地方；跨轮场景因
  旧实现的 `assemble_context()` 从压缩记忆重组而非回放原始消息，结构性不存在此问题，不需处理）；
  **provider completion 调用的瞬时失败重试/退避行为**（同一轮审计发现——大概率已随"裸 any_llm 走
  官方 SDK"选型免费继承官方 SDK 的默认重试，需确认是否够用/要不要暴露可调参数，不新造重试机制）。

## 更新（2026-07-08 第三方项目对照 grill）：同维度换模型的增量重嵌入

参考第三方项目 kimi-core（AGPL-3.0-or-later，仅借鉴方案非代码）的 `embedding-sweep`：本 ADR"换模型=
全量 re-index 迁移"这条硬规则，补一个**子场景**——**同维度换模型**（如同厂商发布新版 embedding 模型
但维度不变）不必触发全量迁移。做法：每条记录旁存一个 `embed_model` 字段，`WHERE embed_model != 当前
config模型` 筛出过期记录，按表设定每次运行的处理上限（避免一次性 re-embed 冲垮 embedding 调用预算）
持续滚动重嵌入，服务不停机。**仅适用于同维度场景**——换维度（如从 1536 维换到不同维度的模型）
collection 结构本身要变，仍必须走全量 re-index 迁移，这条不受本次更新影响。

## 更新（2026-07-29，issue #88）：新增第 8 项选型——命令解析层

本 ADR 此前覆盖 substrate / 结构化存储 / 向量 / embedding / TTS / 阈值治理六项，**独缺命令解析层**
——而这正是 `nonebot-plugin-alconna` 反复冒头的根因：它在 `pyproject.toml` 里躺了整个 Phase 1-6，
没有任何一份产物说过"用它还是不用它"。

### 决策：NoneBot 内建 `on_command` + `CommandArg()` DI + `force_whitespace=True`

- **命令匹配与前缀切分全部交给 NoneBot**，core 侧不做任何"命令名到哪儿结束"的判断；参数经
  `CommandArg()` 依赖注入拿到（`_argument_of` 的函数体只有一行 `extract_plain_text().strip()`）。
- **`force_whitespace=True` 是这项决策里唯一需要显式写的关键字**。`on_command` 的前缀树是纯最长
  前缀匹配（`nonebot/rule.py` 的 `longest_prefix`），命令头后**不要求任何词边界**——`/costume 3`
  会命中 `/cost`、`/whyfoo` 命中 `/why`、`/settoolXYZ` 命中 `/settool`（issue #88 在 main 上实测）。
  它不该在 9 处逐字重复，落在一个 `_command_matcher(name)` 里（`__init__.py`）。
- **参数的语义校验留在 core 的纯函数里**（`admin.parse_tool_toggle`、`explain.parse_why_query`）。
- 已知代价：中文紧贴命令名的写法（`/why_query看海`）被**静默**拒绝。9 条命令里只有 `/why_query`
  真吃自由中文，靠它的用法说明消化。

### 拒绝了：`nonebot-plugin-alconna` / `on_alconna`

三条理由，均在 issue #88 的评估里跑真实代码验证过：

- **它会新开一条成因与 issue #80 那个 bug 相同的路径**：`alconna_use_command_start` 默认 `False`
  （实测裸 `Alconna` 对 `/diagnose` 判 `matched=False`），而旧实现 `.env.test` 的 `COMMAND_START` 是
  `["", "/"]`（含空串）——同一条命令在测试环境命中、在生产严格前缀下不命中。这正是 #80 的公式：
  **测试环境宽松 + 生产严格 + 差异只在前缀层**。
- **`auto_send_output` 默认 True，且发送发生在 Rule 里、任何 handler 之前**，`_admin_gate` 来不及跑。
  后果是非管理员能拿到一次未经 `is_admin` 的回复，内容还是命令的参数文法——撞
  [ADR-0010](0010-operations.md)「拒绝语只有一份常量、不按原因分叉」，且完全绕开旧实现的 `EgressPort`。
- **它表达不了既有的拒绝断言（≥6 条）**：`settool weather ON`（大小写不敏感是 `parse_tool_toggle`
  docstring 明写的刻意取舍，Alconna `Literal` 大小写敏感）、`why_query 看海 valence=0.5`
  （Alconna MultiVar 贪婪吞掉尾部坐标判 `matched=True`，而 `parse_why_query` 明确拒绝）、
  `valence=99` / `nan` / `inf`（Alconna 的 float pattern 全收，`_parse_axis` 用 `math.isfinite`
  加域校验挡掉）。要保住这些就得在 Alconna 之后再跑一遍后置校验——**原有解析大半原样留下，
  再多一层解析**，净收益为负。

外加一条可测性损失：`use_cmd_start=True` 会**就地改写模块级 Alconna 对象的 `prefixes`**（实测被
原地 mutate），纯函数性从"结构保证"降级为"依赖导入顺序的全局可变状态"。

**必须如实记下的反向证据**：命令头边界这一维上 alconna **确有一项真实收益**——`/costume 3` /
`/whyfoo` / `/settoolXYZ` 这批输入喂给 `Alconna(["/"], "cost")` 全部 `head_matched=False`。本条
不是"alconna 一无是处"，而是"这一项收益已被 `force_whitespace=True` 以低得多的代价拿到"。
省略这条反证，下一个重开这个问题的人会先撞上 `/costume`。

### 为什么这次手写校验不算"重造"

上面"拒绝了"节曾用"代码面积大、违『别重造』"否掉过**裸 asyncpg + 手写 SQL/迁移**。不回应这个
取向的话，本条会读起来像一个无理由的例外。两个区分点：

- **面积差两个数量级**：手写面合计不到 50 个代码行（`parse_tool_toggle` 11、`parse_why_query` 27、
  取值辅助 `_parse_axis` 8），对比的是 8 张表的全套 SQL 与迁移。
- **方向相反**：asyncpg 那条被否，是因为"现成库能做到而我们要自己写"；这条恰恰是"现成库表达不了，
  用了也得原样留后置校验"（见上面第三条）。

另外，**命令的匹配与切分本来就没有手写**——那部分从头就交给 NoneBot 内建了。issue #88 原正文
"issue #80 在 `on_command` 之上手写了一层命令解析"这个立论前提在评估中被证伪：#80 那条 bug 在它
自己的第二个 commit 里就已用 `CommandArg()` DI 修掉。

### 重评触发条件（两条触发 + 一条明确非触发）

- **触发①：出现需要子命令或多选项文法的新管理命令**（文法层级变了，如 `/settool list|add|rm <name>`）。
  "参数变多"**不算**——两个位置参数现有手写解析吃得下。
- **触发②：第三个手写解析器出现**（现有两个）。
- **非触发：又出了一条命令解析 bug。** issue #80（整串当参数）与 issue #88（`/costume` 命中 `/cost`）
  的根因**都是测试网没覆盖**，不是框架不够强——#80 的 29 条单测全部直调 `_run_*`、不带前缀、
  完全不碰前缀层就全绿了。把"出 bug"写成重评触发条件，会诱导下一个人把原因错误归到框架上，而
  真正该补的是测试网（姊妹动作见 CONTEXT.md 可测性条的 issue #88 更新）。

### 顺带定下的新依赖口径

**不为"部署可能用得上"声明依赖，尤其不声明会拖平台适配器的依赖。**

`nonebot-plugin-uninfo` 硬依赖 `nonebot-adapter-qq`，留着它等于**让每一个部署强装一个平台适配器**，
CONTEXT.md「core……平台无关」在打包层直接不成立。本项目已拍过三次同形的板：CONTEXT.md「MCP 的
归一化是适配器的责任，旧实现 core 不直接依赖任何 MCP 客户端库」；本 ADR 拒绝「打包默认 TTS 引擎」
（"硬塞引擎依赖给每个安装者"）与「本地 bge embedding」（"拖 torch 重依赖……违背可发布最小化"）。
issue #88 据此把 `nonebot-plugin-alconna` 与 `nonebot-plugin-uninfo` 一并移出 core 的 `dependencies`
（两个部署都已自己声明并加载，今天零影响；真要加回来的成本是一行 pyproject + `uv lock`）。
**已知耦合**：`nonebot_plugin_uninfo` 的 `to_target()` 在运行时 `from nonebot_plugin_alconna import
Target`，失败则 `RuntimeError`；两条一起移出不产生这个降级，但将来若只加回其一，需记得这条。

**这条口径刻意不写成"只放 core 自己 import 或 `require()` 的东西"**：`httpx`（← any-llm-sdk /
qdrant-client）与 `nonebot-plugin-localstore`（← nonebot-plugin-orm，ADR-0010 已明文豁免）同样全仓
零引用却必须保留。那样写会与 ADR-0010 的既有裁定当场矛盾，并制造一条"规则本身被它治理的仓库
违反"的落差。替代做法是零维护的：`pyproject.toml` 里每条依赖的行末注释说清它**被谁用**
（core 直接用 / 传递依赖 / 留给部署），写之前逐条 `git grep` 核实真实引用点。**不新建 CI 依赖
审计脚本**——按今天 9 条依赖实算，只管 `nonebot-plugin-*` 的话 4 条里触发 2 条，其中 localstore 是
已豁免项必须进白名单，一上线就需要长期维护的例外表才能产出零信号。

**落点是本 ADR 而不是 [ADR-0001](0001-standalone-core-and-ports.md)**，这是对 issue #88 原 AC 第 1 条
点名落点的一次**有意偏离**：ADR-0001 通篇讲接口与回调边界、一字不涉打包（其中唯一的"打包"是
"不打包任何 内置 preset"，讲的是内容不是依赖声明），而本 ADR 已有 bge / TTS / litellm 三条同形先例。
ADR-0001 不动。

## 更新（issue #112）：渐进解锁连续缩放不叠加进"阈值治理"三层表

[issue #112](https://code.srcz.one/ProjectKuma/arise/issues/112) 的 AC 要求给
`gating.evaluate_gate` 新增 `unlock_level` 输入，让沉默预算 `capacity`/`refill_rate`/
**`gate_threshold_base`** 都随渐进解锁档位做连续缩放——后者直接撞上本节表格已经写下的归属：
"门控阈值不跨层：**基值**归情感态调制层由机械方程产出，反思层只在界内 nudge 一个**偏移量**叠加
其上"。裁定：**不给 `gate_threshold_base` 叠加这第三个输入源**，只让沉默预算 `capacity`/
`refill_rate`（本表"静态 config"层"per-能力预算"一类，不是"情感态调制"层的东西）随档位缩放。

理由不是"跨层麻烦"，是**这个消费者集合实际为空**：`level1_threshold` 只有两类真实用法——
① 事件触发的 `EVENT_TRIGGER_LEVEL1_SCORE`（恒为正无穷），无论阈值缩放到多大它都恒过，缩放对这条
路径零效果；② tier-2 环境信号显式传入的有限打分，而 tier-2 本身已经有
[ADR-0014](0014-environmental-awareness.md)"晚解锁"专职把关的准入门槛（`is_relationship_network_
unlocked`，档位 0.4）。再叠一层缩放会在 tier-2 准入之后、于同一个"够不够熟"问题上二次收紧——实测
在档位刚过 0.4（tier-2 刚获准入）时，缩放系数只有约 0.58，足以让 tier-2 唯一的显著性满分场景（无
熟悉度加成，0.6 分）打不过阈值；要缩放系数宽松到能让它过，需要档位逼近 0.75 以上，比 tier-2 自己的
准入门槛高出近一倍——这正是 ADR-0014"拒绝了"节回绝过的"与既有门控双重裁决打架"，不是新问题，是
旧拒绝理由在新提案里复现。`gate_threshold_base` 的归属维持原状，AC 这一项按 YAGNI 未落地，理由与
落地内容见 [ADR-0007](0007-cold-start.md) 更新节。

## 更新（2026-08-14，issue #133）：渐进解锁缩放"消费者集合为空"论证的前提缺口

issue #112 更新节枚举的 `level1_threshold` 消费者集合——"①事件触发（恒 `+inf`，天然免疫缩放）
②tier-2 环境信号显式打分（已有 ADR-0014"晚解锁"专职把关）"——写下时是**完整**的，因为当时周期
触发（drive-tick/私聊即刻追问）从不给 `level1_score` 传实际值，不构成第三类消费者。

[issue #133](https://code.srcz.one/ProjectKuma/arise/issues/133) 让 drive-tick/私聊即刻追问也
开始显式传入 `proactive_reconnect.periodic_significance_score` 算出的有限分数（详见
[ADR-0006 本轮更新](0006-agency-and-drive.md)）——这两条路径现在是 `level1_threshold` 的第三类
真实消费者，但**没有**类似 tier-2 `is_relationship_network_unlocked` 的独立解锁门槛。issue #112
"消费者集合为空"这句枚举从今往后不再完整成立。

**本票不解决，只标注缺口**：不代表渐进解锁缩放现在就该延伸到 `gate_threshold_base`（依然会撞
ADR-0014"拒绝了"节的"双重裁决"顾虑，issue #133 AC 也没有要求这么做）——`gate_threshold_base`
不吃这层缩放的既有行为原样维持。是否需要给 drive-tick/私聊即刻追问也补一道类似 tier-2 的独立
解锁门槛（还是干脆重新评估这层缩放该不该覆盖门控阈值），留给后续 ticket 单独 grill，不在本票
仓促补一个未经验证的门槛。

## 更新（2026-08-12，issue #117）：智能体死循环熔断计数落地

本节"阈值治理"表在最初拟定时就把"智能体死循环熔断计数"列进了静态 config 层，但截至本次之前
这条分类只是纸面归属——`config.py` 全部 `DXKUMA_*` 字段里没有一个与死循环熔断相关，机制本身
零实现（design.md 曾把它列入"低争议、直接采纳"清单，实际从未真正落地）。issue #117 补上：
新增 `dxkuma_agent_loop_breaker_threshold`（默认 5，同 `DXKUMA_MAX_SENDS_PER_TURN` 量级，保守
默认待真实数据标定），运维设、不自动改、不进情感态调制、不进反思自动调——严格落在本表原来
就给它划定的那一层，分类本身不用改。详见 [design.md"真人感层"](../design.md) 与
[ADR-0014](0014-environmental-awareness.md) 更新节。

## 更新（2026-08-13，issue #123）：已读延迟窗相关阈值落地，补进静态 config 层例子

ADR-0017"备注"节此前只泛泛地说"`f(energy)` 曲线形状、`scope_ceiling` 三档数值、昼夜节律 nudge
幅度/时段均按本 ADR 阈值三层分类推迟标定"，没有点名具体落在哪一层、叫什么名字——issue #123 落地
后确认三者都是**静态 config**（运维设、不自动改、不进情感态调制、不进反思自动调）：
`DXKUMA_READ_DELAY_BASE_SECONDS`、`DXKUMA_READ_DELAY_SCOPE_CEILING_{private,group,cold_start}_seconds`、
`DXKUMA_CIRCADIAN_ENERGY_NUDGE_{start_hour,end_hour,amount}`，均为保守占位默认值。本表"静态 config"
行的例子列表未做穷尽式维护（新增字段不逐一补列），这里单独记一笔是因为 ADR-0017 明确点名"按本表
分类"却没写清楚落哪层——补上这条对应关系，不是给表本身增删例子。详见
[ADR-0017](0017-reactive-timing-and-coverage.md) 更新节。

## 更新（2026-08-17，issue #101 文档批）：同维度换模型的增量重嵌入——留痕

上面 2026-07-08 更新节引入的"同维度换模型不必触发全量迁移"子场景（`embed_model` 字段 +
按上限滚动重嵌入）截至本次核实（2026-08-17）**尚未实现**：零部署、机制未建，同维度换
模型这件事从未发生过。且这个子场景从未传播出本 ADR——`CONTEXT.md`/`docs/design.md`/
[ADR-0009](0009-memory-engineering.md) 至今都只写不带子场景的硬规则（换模型=全量
re-index 迁移）。YAGNI 的事实底座站得住，留痕而非实现或作废：若未来真的出现同厂商
换模型场景，`embed_model` 字段需要**从第一天就存**（否则将来无法筛出过期记录，只能
被迫全量迁移）；这条子场景是否正式退场，需要连带 [ADR-0010](0010-operations.md)
embedding 池熔断语义一起交给人类拍板。

> **2026-12-10 复核**：已由 2026-12-09 节落地（`embed_model`、迁移 0022、滚动补扫），见
> [gaps.md](../gaps.md)。

## 更新（2026-08-18，issue #108 grill Q2）：§6 TTS 契约确认落地，接目录发现机制

§6"TTS：可选能力，不打包引擎，引擎无关 port 契约"的 `synthesize(text, voice_id) → (audio_ref,
char_count?)` 原文签名不变，issue #108 查漏 grill 核实后确认要实现（此前长期零实现，`content_type=
"voice"` 在实践中因为模型拿不到任何 `voice_id` 目录而不可用）。

`voice_id` 的目录发现机制不在本节重复定义，见 [ADR-0001](0001-standalone-core-and-ports.md) 「更新
（2026-08-18，issue #108 grill Q2）」——`ResourcePort.list_resources("voice")` 与 sticker/emote/
reaction 共用同一套目录发现契约，`synthesize` 只管合成本身，不管发现。

`char_count` 喂经济 hook 的具体接线（含与"扣星是命令前置钩子"这条既有机制的触发时机关系）见
[ADR-0013](0013-crash-recovery-and-side-effect-contract.md)「更新（2026-08-18，issue #108 grill
Q7）」，本节不重复。

## 更新（2026-12-09，本仓实现）：TTS §6 落地

§6 的引擎无关契约在本仓实现（本仓无公共 port，`TtsEngine` 为内部协议）：

- `TtsEngine.synthesize(text, voice_id) -> (audio, char_count)`；默认实现 `AnyLlmTts` 经
  any-llm `aspeech` 打兼容端点，模型/音色/格式/长度全走 `DXKUMA_TTS_*` 静态配置，未设
  `DXKUMA_TTS_MODEL` 即完全不启用（可选能力，不打包引擎）。
- 默认 `silk` 输出：向 provider 要 `pcm`，再经 `pilk` 在 24kHz/tencent 兼容模式下转 silk
  （QQ 语音必需）；`mp3`/`wav`/`opus` 可 passthrough。编码放线程池，不堵事件循环。
  `pilk` 只是格式编码依赖，不算打包 TTS 引擎。
- `voice_id` 目录由 `DXKUMA_TTS_VOICES`（`[{id,label}]`）给出，工具描述动态列出；未知名回默认。
- 出口为 `send_voice` 工具（仅 TTS 与 sender 能力同时具备时注册），OneBot 11 发 `record`
  段、`voice` 能力位转真。`char_count` 计 `tts` 成本池，合成即计、送达失败不回滚
  （ADR-0013）；成功写 `tts_sent` 审计，池上限命中写 `cost_rejected`。
- 发音/口癖 override 仍归 persona 素材，不进协议（维持 §6 原裁决）。

## 更新（2026-12-08）：any-llm 以“无上下文旁路”身份重新引入

主回合仍是 Claude Agent SDK（工具/钩子/沙盒依赖它），但**无上下文、无记忆的一次性调用**回到
ADR 原决策的 any-llm：embedding、媒体描述、贴纸识别、反思/漂移判断。边界口径：只有既不带
对话上下文也不碰记忆的调用才算旁路；委托/拉取这类带任务上下文与工具循环的仍走 SDK。

- 依赖 `any-llm-sdk`（bare，经 `any_llm.acompletion`/`aembedding`），provider 由
  `DXKUMA_SIDE_*`/`DXKUMA_EMBEDDING_*` 配置；未配置 side 时回退既有 SdkReflector。
- 旁路调用仍按池计次/计 token，并受对应成本上限约束。

## 更新（2026-12-08）：非生产后端默认改为 SQLite + sqlite-vec

本 ADR 的 PG+Qdrant 选型保留为**生产默认**（`DXKUMA_ENV=prod` 强制校验）；非生产（默认 `dev`）
改走本地 SQLite 与 sqlite-vec，省掉开箱前的服务编排。边界与拒绝项见
[ADR-0033](0033-non-prod-sqlite-backends.md)。

## 更新（2026-12-09，重建版落地）：`embed_model` 字段与滚动重嵌入

补上 2026-08-17 节留痕的同维度换模型子场景：

- `event`/`archive` 新增 `embed_model`（迁移 0022），随每次 embedding 写入当前
  `DXKUMA_EMBEDDING_MODEL`；迁移前旧行留空串。
- 补扫按"未嵌入或模型不符"取有界批（`DXKUMA_EMBEDDING_BATCH_LIMIT`）重嵌并改写 `embed_model`；
  轮内 embedding 与 archive 写入也带同一模型。同一行反复失败只会下一轮重试，不回退已写标记。
- 维度仍按原硬规则冻结：`embed_model` 只解决**同维度**换模型；维度不同要先重建 collection，
  重嵌会在 upsert 因维度不符持续失败。
- 健康探针新增 `embedding_model_stale`（阈值 `embedding_model_stale_threshold`，默认 100），
  让滚动进度与积压可见；技能索引每次启动 `rebuild`，天然随模型刷新，不吃滚动批。
- 范围仍是"字段从第一天就存"的留痕精神：不自动检测模型变更，只按 config 与行标记的差异滚动。

## 底物差异（本仓）

- 保留 Postgres/Qdrant/embedding 维度冻结/TTS 可选/三层阈值治理。
- any-llm 与 `on_command` 作废：模型由 SDK 选项指定，命令由 alconna 解析。
- 新依赖钉版本；embedding 默认 API、批量调用。

## 落点

- 模块：`config.py`, `storage/`, `memory/embedding.py`
- 测试：`tests/test_config.py`
- 迁移门：0
