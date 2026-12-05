# ADR-0001 独立化：core + host ports，人设经接口下放

> **移植自** arise `docs/adr/0001-standalone-core-and-ports.md`（2026-12-05）。
> **定性**：改形（语义按下方底物差异改写；代码全部重写）。
> **底物**：Claude Agent SDK 回合、nonebot＋alconna/uninfo/all4one、无 channel/CLI/常驻会话。


## 背景

arise 从 dxkuma-bot-ob11 内部模块分离为独立发布的 nonebot 插件。旧设计（dxkuma ADR-0003）假设它是
dxkuma 内部包、人设写死迪拉熊、直吃 dxkuma 共享 PG/Qdrant/util。独立发布要求 core 平台/人设无关。

## 决策

**core（平台无关、config 驱动的通用内核）+ 前后处理接口（ports）**；具体人设（迪拉熊）、平台适配、
资源、经济规则由宿主项目通过 port 实现。arise 仓**不打包任何 host preset**。`dxkuma-bot-ob11` 降为
arise 的一个 consumer。

七类 port：**前处理**（平台事件→规范化 `ConversationInput`）、**后处理**（core 抽象回复→平台动作）、
**persona**（结构化人设 + 标签/格式化器注册）、**资源**（贴纸/表情/反应图/TTS 目录）、**能力**
（probe + 原语执行，见 [0004](0004-capability-abstraction.md)）、**存储**（持久化 + 向量检索，见
[0009](0009-memory-engineering.md)）、**经济 hook**（可选，如扣星）。人设/记忆平台无关；感知/输出/主动
层深绑平台能力，故经 port 隔离。

## 拒绝了

- **真通用框架**（一切抽象到任意 persona/存储/适配器开箱即用）：拟人质量高度依赖 persona 调优，
  "任意 persona 开箱即好"不可兑现，工期最长。
- **定制优先**（核心为迪拉熊调优、只是物理拆出）：违背独立发布初衷。
- **core + 内置 dlx preset**（早先建议）：**被本决策取代**——用户要求 preset 不进 arise 仓，dlx 全部经接口在
  dxkuma-bot 侧实现，边界更干净。

## 取代

取代 dxkuma ADR-0003"收拢为内部包 arise/"（独立仓天然独立）；其"按职责分子包"分层思路保留为 core 内部结构参考。

## 更新（2026-07-06 agentic 方向 grill，见 ADR-0019）：七类 port 扩为八类

新增**工具 port（Tool Port）**——host 自定义工具/MCP 工具源的接入洞口，原七类里没有对应的口子
（能力 port 是固定原语 closed set，跟"任意 schema 工具"的 open set 形状不同）。详见
[ADR-0019](0019-tool-port.md)。

## 更新（2026-07-11 第三方项目对照 grill 第三轮）：persona port 形状改为按 chat_id 取值的回调

**采纳（最小化方案）**：原 persona port 是 host 一次性注册的静态结构化对象，本轮改为 host 实现
**`get_persona(chat_id) -> Persona`** 回调，仿工具 port（[ADR-0019](0019-tool-port.md)）
`get_tools(context)` 同一模式——core 不维护人设注册表、不认识"多人设"这个概念，只是每次都问 host
要"这个 chat_id 该用哪个人设"，host 自己的实现决定是每次都返回同一对象、还是按用户选择返回不同
人设。这是为了让"host 内多用户可切换人设、每人设独立 model/provider 路由"这类需求完全由 host
组合已有能力实现（`get_persona(chat_id)` + 既有 `/setmodel` 等已隐含 per-chat 可配置的模型选择），
core 侧**不新增注册表/CRUD 接口/Routing 层人设维度**。[ADR-0008](0008-relationship-network.md)
此前"作用域细化"节已经为未来多人设预留了 per-persona + per-user 的关系轴作用域占位，本次是第一次
真正把"host 内多人设如何接入 core"这件事拍板，与那处占位互相印证不冲突。来源：**BaiShou-Next**
（`assistant-manager.service.ts` 多 Assistant 独立系统提示词 + 独立模型路由）。

## 更新（2026-07-28，issue #80 实现期）：`get_persona(chat_id)` 落地，并补上 `set_model(chat_id, name)`

上面 2026-07-11 那条决策（persona port 改为按 chat_id 取值的回调）**此前一直没有落地**——
代码里 `ArisePorts.persona` 仍是 host 一次性注册的静态对象，直到 issue #80 需要 `/reloadprompt`
才真正实现。实现期补记三点：

- **静态对象无法"重新加载"**，这是这条决策此前被忽略的实际代价：core 侧压根没有 persona 的来源
  （一直是 host 构造并注入的），静态字段一旦注入就再没有"重新读"的余地。`get_persona(chat_id)`
  的契约因此额外钉死一句：**每次调用都重新确定当前应生效的 persona**。host 若自己缓存却不在这里
  失效，`/reloadprompt` 就成了一个假装重载成功的命令——那种情况下命令会如实报告"指纹没有变化"，
  把问题指回 host，而不是回一句"已生效"。
- **`/setmodel` 相应实现为 host 回调 `set_model(chat_id, name) -> bool`**，与上面那句"`get_persona(chat_id)`
  + 既有 `/setmodel` 等已隐含 per-chat 可配置的模型选择"对齐：只给模型名的话 host 压根没法实现
  "这个群用另一个模型"，而那正是这条决策要留出的空间。core 侧仍然**不新增模型注册表/Routing 层
  人设维度**（[ADR-0020](0020-deep-task-delegation.md) 已把 Routing 层整体搁置）——core 连"当前用
  的是哪个模型"都读不出来（`LLMClient` 协议只有 `complete()`），这正是它不该拥有这个概念的证据。
- **跨 chat 的批处理路径收回调、不收对象**：Delta 压缩与离线反思两个 cycle 内部本来就按 chat 循环，
  传一个 persona 对象进去等于拿某一个 chat 的人设去判所有 chat 的候选（人设漂移守护会按错的人设
  否决/放行）。这是"按 chat 取"这条决策在批处理路径上的直接推论。

## 更新（2026-08-03，issue #97 实现期）：host 入口的公开面 = 包根；平台无关有了机械守卫

### 一、`configure` / `get_ports` / `ArisePorts` 定为包根公开面

**这不是推翻既有决策，是填一个从没被决定过的空白。** 本 ADR 与 CONTEXT.md **从未提到过
`configure`**（已核实，两份文档零命中）——host 到底该 import 哪条路径，此前唯一"规定"它的
东西是 `ports.py` 里那条**写错了的**错误信息：它告诉 host 调
`nonebot_plugin_arise.configure(ArisePorts(...))`，而那个名字从来没被 re-export 到包根，
真实路径是 `nonebot_plugin_arise.ports.configure`。issue #93 修过这条消息的"字段列表"那半，
调用路径那半原样留着——而这是 host 第一次接入时看到的第一条错误信息。

现在三个名字都在包根，那条文案随之成立。零 host 已接入，现在定公开面免费。

**包根只 re-export 这三个公开名，不 re-export 任何私有名。** 私有名 re-export 会制造一类
特别难查的假绿测试：`entry_admin._last_persona_fingerprint` 是个会被 `global` 重绑的标量，
测试若 monkeypatch 包根那个绑定，被测代码读的仍是子模块里的，那条 fixture 会**静默失效**。
让遗漏以 `ImportError` 的形式立刻失败，比这好查得多。

### 二、「core 平台无关」现在有机械守卫，但不是原计划那个形状

本 ADR「决策」节的「平台适配……由宿主项目通过 port 实现」此前只靠人守。issue #97 给它加了
机械守卫，实现期发现原计划（import-linter forbidden 契约禁 `nonebot.adapters`）**不可行**：

- **`forbidden_modules` 一旦指向外部包的非顶层子模块就被显式拒绝**。
  `forbidden_modules = ["nonebot.adapters"]` 会报 `Invalid forbidden module
  nonebot.adapters: subpackages of external packages are not valid.`（配置期
  `ValueError`，退出码 1，CI 会红）——不是"契约建好了但看不见违规、悄悄放行"。
  背景事实是 grimp 对外部包只建到顶层图（没有 `nonebot.adapters` 节点），但那只是
  import-linter 拒绝这条配置的背景，不是它报错的直接原因；**实现期最初把这两件事
  混成了一句"静默通过"，是错的，已在 2026-08-10 两轴 review 后订正**。
  另有一处真违规当时确实存在（一个共享模块正拿着 `from nonebot.adapters import
  Bot`），但那与这条配置错误无关，是拆分过程中自己引入、后由 AST 守卫抓到的。
- 退而禁整个 `nonebot` 则要养一张十几条、还会随「又一个 core 模块想打日志」不断变长的例外表
  ——issue #88 刚以同样理由否掉过一个 CI 依赖审计脚本。而且 `nonebot.log`/`nonebot.matcher`
  是**框架**面不是**平台**面，禁它们与本 ADR 这句话无关（`pyproject.toml` 的依赖注释也明写
  core 直接用 nonebot2 做「配置、matcher、日志」）。

**最终形状是两件工具各守一半**：

- **平台面**（本 ADR 这条）→ `tests/test_import_contract.py` 用 AST 精确守「非 `entry_*` 模块
  不得 import `nonebot.adapters`」。例外是**一个 glob 而不是一张表**：新增入口不需要登记。
- **结构面**（issue #97 拆分新引入的风险）→ import-linter 两条契约：共享层不得依赖入口层、
  入口之间互不依赖。这是它真能表达的，也正是 `runtime_state.py` 存在的理由。

## 更新（2026-08-18，issue #108 grill Q2）：资源 port 从抽象决策落成具体契约

本 ADR 决策节七类 port 枚举里"资源 port：贴纸/表情/反应图/TTS 目录，目录化无硬编码"这一项，此前
只停在这句话——`ArisePorts` 没有对应字段，`tools.py` 里 `content_type=sticker/voice` 只告诉模型
"填一个引用标识"，模型拿不到任何目录，等价于这两个 `content_type` 在实践中不可用。issue #108
查漏 grill 时核实：这不是"没人需要"，是"需要方式没定"——`search_stickers` 只覆盖运行时**习得**
的贴纸，host 自己策划的贴纸包（dxkuma 的迪拉熊表情正是这种）从无渠道暴露；ADR-0024 07-09 更新节
写过"与资源port的静态贴纸目录并存不合并"，说明作者当时就没打算放弃这个 port。

**决策：新增 `ResourcePort`，`ArisePorts.resource: ResourcePort | None = None`。**

```python
class ResourcePort(Protocol):
    """host 声明的静态资源目录 + TTS 合成契约（本节 + ADR-0011 §6）。"""

    async def list_resources(
        self, kind: Literal["sticker", "emote", "reaction", "voice"]
    ) -> dict[str, str]:
        """resource_id → 含义（人类可读，供模型检索/选择）。目录化无硬编码——
        host 在加载时声明，core 不内置任何具体资源。"""
        ...

    async def synthesize(self, text: str, voice_id: str) -> tuple[str, int | None]:
        """契约见 ADR-0011 §6，voice_id 从 list_resources("voice") 目录里选。"""
        ...
```

- **可选，靠"port 存在与否"当完整信号，不新开 `CapabilitySet` 布尔位**——沿用本仓已有先例
  （`tag_renderers`/`interaction_renderers` 同一模式，`capabilities.py` 模块文档原话："两类东西
  刻意不在这里，都靠'注册表里有没有'当完整信号，避免布尔位与注册表状态不同步"）。`capabilities.
  sticker`/`voice` 管的是平台**能不能发**这类消息（既有语义不变），`resource` port 管的是**有没有
  策划目录可查**——两者正交：一个 host 完全可能能发贴纸但没有策划目录（纯靠习得库），或者反过来。
- **与习得贴纸库并存不合并**（ADR-0024 既有边界不变）：`list_resources("sticker")` 是 host 声明的
  authoritative 静态目录，`search_stickers` 是运行时学习的补充目录，模型该用哪个看场景，不需要
  仲裁层。
- 新增模型工具 `list_resources(kind)`，透传到 `ports.resource.list_resources(kind)`；`resource`
  为 `None` 时该工具不注册进可见工具集（同 `delegate` 池熔断时深挖工具消失的既有先例）。
- `content_type=sticker/voice` 的字段描述随之更新：引导模型先查 `list_resources` 再引用查到的
  `resource_id`，没有资源 port 的 host 上这两个 `content_type` 退回现状（裸引用/不可用）。

**TTS `synthesize` 的具体契约见 ADR-0011 §6（原文未变，本节新增的是它的挂载点与目录发现机制）；
`char_count` 喂经济 hook 的接线见 ADR-0013/ADR-0011 issue #108 Q7 更新节。**

## 更新（2026-08-21，全ADR设计合理性对抗审查）：per-chat 模型路由的"预留空间"协议层不存在，如实记录

2026-07-11/2026-07-28 更新节多次声称"host内多用户可切换人设、每人设独立model/provider路由"
这类需求"完全由host组合已有能力实现……已隐含per-chat可配置的模型选择"，"这正是这条决策要
留出的空间"。经独立agent对抗式反驳后确认这个"空间"在协议层面根本不存在：`LLMClient.complete
(messages, tools)`（`llm.py`）不带 `chat_id` 参数；`ArisePorts.llm_client` 是进程级单一字段，
不是像 `make_egress: Callable[[Any], EgressPort]` 那样按次构造的工厂；`loop_factory.py` 里
所有chat共用同一个 `ports.llm_client` 实例。`admin.py` `SetModel` 文档字符串自己承认"core没有
任何合法途径知道当前用的是什么、更没法换"——但host的`complete()`实现同样不知道这次调用是
哪个chat发起的，唯一能做的"重建client"效果是全局换模型，不是per-chat。[ADR-0020](0020-deep-task-delegation.md)
"拒绝了"节明确把"按任务难度自动路由模型（Routing层）"列为"本ADR不覆盖，搁置留待未来专门开
一轮grill"——项目自己也承认这个Routing层从未设计过，与本节"已隐含/已留出"的确定语气不符。

**处置：评估但不排期实现（项目零host接入，无真实多用户多人设部署需求信号），追踪于
[issue #185](https://code.srcz.one/ProjectKuma/arise/issues/185)。**

## 更新（2026-08-21，issue #184 grill）：同一根因波及范围更广——`get_persona(chat_id)` 承诺的状态隔离，整个 `ArisePorts` 都没有

grill [ADR-0027](0027-cross-platform-profile-pull.md) 的 persona_id 评估票（issue #184）时
核实：`get_persona(chat_id) -> Persona`（本节）明确允许"host自己的实现决定是每次都返回同一
对象、还是按用户选择返回不同人设"，且每次触发都重新查询、无缓存（`ports.py:203-206`）——这不
是理论上的灵活性，是写进契约的行为。但 `ArisePorts` 整体是进程级单例（`configure()` 把传入
实例赋给模块级全局 `_ports`，一次注入、全程共享），其下辖端口里已知至少两处没有对应的persona
分区机制：上面这节记录的 `llm_client`，以及 storage/PullConsent（画像/同意状态只按
`user_id`/`(scope, scope_id)` 归属，无persona维度，详见 ADR-0027 对应更新节）。也就是说，
"同进程按chat切换人设"这个协议明确允许的host自由度，只有文本层面（`persona.render()` 输出）
真的能按chat变化，状态层（模型选择、记忆、关系、同意）全程共享，不随人设切换而隔离。

**天然不受影响的部署模式**：host若选择"一人设一进程"（多进程部署，各自独立 `ArisePorts`
实例），本节与 ADR-0027 对应节担心的场景都不存在。issue #184 已关闭并入
[issue #185](https://code.srcz.one/ProjectKuma/arise/issues/185)，两个port的同类缺口
放在一张票里统一评估。

## 更新（2026-08-21，issue #185 grill）：定案——砍掉多人格，`get_persona` 移除 `chat_id` 参数

grill issue #185 时进一步核实：`ArisePorts` 里除了 `llm_client`/`storage` 外，`embedding_client`/
`resource`/`get_tools`/六池成本账本几乎全部是全chat共用的进程级单例，只有 `get_persona` 一个
孤例承诺"按chat区分身份"——而且项目文档从未写过任何"多人设该怎么部署"的指导，`get_persona`
从落地至今也从未被任何host真正用来返回不同persona（无一处测试验证过这个分支）。**YAGNI：
这是从一开始就没人用过的预留灵活性，直接砍掉，不再留着评估。**

**决策：`GetPersona` 类型从 `Callable[[str], Persona]` 收窄为 `Callable[[], Persona]`——
只删 `chat_id` 参数，不动 callable 形态本身。**

关键澄清（核实调用点时发现，纠正了 grill 过程中一度设想的"完全变成静态字段"方案）：
`get_persona` 是 callable 这件事，历史上（issue #80）同时服务两个独立目的——① 支持
"host内多用户可切换人设"（本次要砍掉的对象）；② 支持 `/reloadprompt` 热重载（host 改了
persona 来源后，管理员执行命令让 bot 立刻应用新版本，不用重启进程）。docstring 原文："取代
原先的静态 `persona` 字段（issue #80）：静态对象一旦注入就再没有'重新读'的余地，而
`/reloadprompt` 的全部作用就是让 host 重新读一次自己的来源。"——②与"多人格"完全正交，
`test_persona_is_re_read_for_every_turn_not_captured_once` 等测试守护的正是这条热重载
契约，不受本次改动影响。**只删参数，保留"每次调用都重新确定当前persona"的契约。**

6个调用点里4处（`entry_drive_tick.py:167/485`、`entry_reactive.py:557`、`delta.py:1287`、
`reflection.py:451`）的 `chat_id` 变量在同一语句/函数内还被其它独立参数使用（拉取来源标签、
真人活跃度判断、贴纸归属、漂移否决留痕、反思留痕等），只是不再传给 `get_persona` 这一次调用，
不能连带删除。

**处置：现在实现，追踪于 [issue #185](https://code.srcz.one/ProjectKuma/arise/issues/185)
（已从评估票转为实现票）。落地后本节与 ADR-0027 对应节记录的 llm_client/storage 状态隔离
问题一并消失——"同进程多人格"这个前提被移除，两个port不再需要按persona分区。**

## 底物差异（本仓）
- 宿主固定为 nonebot；适配器不固定，经 `nonebot-plugin-alconna`（`UniMessage`/`Target`/`SupportScope`）、`nonebot-plugin-uninfo`、`plugin-all4one` 隔离，OneBot 11 首个接入。
- 取消 core/host 两方与 `configure`/`get_ports` 公共插件身份；harness 内部只留 storage/embedding/scheduler 三个测试缝 Protocol。
- `get_persona` 不再需要：单人设，人格是全局文本素材。
- 出口原语走 `UniMessage`；工具港由进程内 MCP 承载（0019）。
- import-contract：`dxkuma_agent` 核心模块禁 import 适配器/nonebot。

## 落点

- 模块：`src/dxkuma_agent/{adapters,ports,affect,memory,presence,agency,gating,storage,scheduler,runner}/`
- 测试：`tests/test_import_contract.py`
- 迁移门：0
