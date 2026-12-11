# ADR-0019 工具项：自定义工具/MCP 接入的第八类 port

> **移植自**旧规格 `docs/adr/0019-tool-port.md`（2026-12-05）。
> **定性**：改形（语义按下方底物差异改写；代码全部重写）。
> **底物**：Claude Agent SDK 回合、nonebot＋alconna/uninfo/all4one、无通道/CLI/常驻会话。

## 背景

`docs/design.md` 的 Runtime Loop 伪代码里有一行"其它工具走 适配器/core 注册"——这是全部设计文档里唯一
提到"自定义工具"的地方，**零 ADR、零 port 定义、零讨论**。而 旧实现现役代码
（旧实现仓库的 `plugins/interaction/llm/utils.py:124-125,304-305`）实际在跑：core 记忆工具
（`memory_tools`）+ 自定义业务工具（`tools.py`，游戏相关查询等）+ `MultiServerMCPClient` 汇总的
**MCP 工具**，三者合并成一个列表喂给智能体。

但 ADR-0001 定的七类 port（前处理/后处理/persona/资源/能力/存储/经济hook）里，"能力 port"是**固定原语集**
（typing/poke/recall/self_recall/edit/at_all/sticker/voice，core 深度理解语义、拥降级策略），没有一个洞口
能让 注入**任意 schema、core 不理解语义**的自定义工具或 MCP 工具源。若不补这个缺口，迁到本仓时会静默丢失现在全部的业务工具与 MCP 能力——这是发布前置门槛，不是加分项。

## 决策

新增**第八类 port：工具 port（Tool Port）**。

- **契约**：工具注册以统一 tool-calling schema（`{name, description, parameters(JSON schema), handler}`）
  注册任意数量的自定义工具。**旧实现 core 全程当黑盒透传**——不理解任意工具的语义，只负责把它们接进
  tool_loop、调用时转发给注册的 handler 执行、把结果塞回上下文。
- **MCP 归零旧实现侧依赖**：**契约不认识"MCP"这个词**。本仓自己负责把 MCP server（以及任何其它工具
  来源）解析成统一格式再喂给工具项；旧实现 core **不直接依赖任何 MCP 客户端库**。
- **计入 `run_limit`**：外部工具是推理中间步骤（查完信息还要再想一轮怎么组织回复），跟 core 自己的
  `update_profile`/`register_callback` 等工具同一性质，复用现有 `run_limit` 语义（ADR-0002/0012），
  不新开计数逻辑。**`send_message`/`self_recall`/`edit` 仍按 ADR-0012 排除，其余不变。**
- **按运行时路径的可见性由本仓决定**：工具项的注册回调带上下文——`get_tools(context:
  reactive|drive_tick|background) -> list[Tool]`，本仓自己决定每条路径暴露哪些工具子集。
  **旧实现 core 不维护任何 scope 枚举或声明字段**。
- **成本不新开池**：调用产生的 token 消耗记进"调用它的那条路径"已有的能力池（reply/proactive/
  reflection，ADR-0010），不为工具项新开预算类目。
- **不参与记忆管线**：工具调用协议本身（`function_call`/`function_response`）**不进 Delta Buffer**，
  只有模型基于工具结果生成、经 `send_message` 发出的**最终自然语言回复**参与常规记忆压缩
  （ADR-0009）。工具调用是当轮临时 working memory，用完即弃。
- **失败即普通 tool_response，core 不做自动重试**：工具执行失败（异常/超时）时，把错误描述作为一次
  正常的 tool_response 塞回模型上下文，交给模型自己决定怎么应对。重试语义（是否重试、重试几次）完全
  是 工具 handler 自己的责任——core 不了解任意工具的幂等性，盲目重试对带副作用的工具（如"给用户加
  道具"）有重复生效风险。

## 拒绝了

- **并入能力 port**：能力项是 _closed set_（数量有限、core 深度理解语义、需要"降级策略"，如无 `edit`
  退化 `recall+resend`）；自定义工具是 _open set_、任意 schema、**core 不需要理解语义**——没有
  这个工具，模型就是看不到它，不存在"降级"这个概念，跟能力项的核心形状矛盾。
- **旧实现内置 MCP 客户端依赖**：ADR-0002/0011 花了很大力气把旧实现从 langchain/框架生态里摘出来
  （`any-llm` bare、`qdrant-client` 直连）。工具项若反过来内置 MCP 协议依赖，等于开新口子让某个协议库
  的依赖/版本 churn 又长回旧实现核心，与"轻依赖发布"取向背道而驰。MCP 只是本仓众多工具来源之一，
  本仓才是"知道自己有哪些工具来源"的一方。
- **工具项内新造 scope 声明 taxonomy**：没必要为刚新增的第八项再造一层声明式分类系统，等真的有场景
  逼出更细粒度需求再加（YAGNI）；`get_tools(context)` 回调形状已经把决定权放在离知识最近的一方（本仓）。
- **core 侧自动重试**：不了解任意工具的幂等性，无法安全判断重试是否会重复生效副作用。

## 取代

补齐 `docs/design.md` Runtime Loop 伪代码里"其它工具走 适配器/core 注册"这句从未定义过的悬空描述；
ADR-0001 的"七类 port"更新为八类（见该 ADR 本轮更新）。

## 更新（2026-08-21，全ADR设计合理性对抗审查）：两处问题

经独立agent对抗式反驳后确认两处：

**① 工具调用无超时上界**：决策节没有给外部工具调用设定任何超时/时间上界。`run_limit` 只
约束工具调用的"轮次"而不约束单次调用的耗时——一个卡住或缓慢的外部工具/MCP 工具可以让前台
reactive轮次无限期挂起。这与[ADR-0020](0020-deep-task-delegation.md)自己援引的"红线1：
前台短循环至高优先级"直接冲突——ADR-0020恰恰是靠这条红线把深挖任务委托到子智能体异步
执行，但工具port本身缺失超时上界，意味着红线1在源头就没有被真正保障。**处置：开修复票，
追踪于 [issue #183](https://code.srcz.one/ProjectKuma/arise/issues/183)。**

**② 有副作用的工具调用可能被task.cancel()中断到一半**：与[ADR-0020](0020-deep-task-delegation.md)
"取消是真中断"这条决策共同涉及，详见该ADR对应更新节，追踪于
[issue #189](https://code.srcz.one/ProjectKuma/arise/issues/189)。

> **2026-12-11 落地**：`executor_sdk.shielded` 对 `SIDE_EFFECT_TOOLS`（reply/commit/技能全文/
> 撤回/编辑/戳/反应/赞/贴纸/语音）生效——cancel 到达后先等副作用跑完再上抛；失败仅记日志。
> 测试：`tests/test_side_effect_shield.py`。

## 底物差异（本仓）

- 外部工具变进程内 MCP；按回合上下文决定可见工具集，实质轮计入刹车（reply/send/commit 豁免）。
- 失败即普通 tool result、不自动重试、成本记调用方池。

## 更新（2026-12-08，本仓实现）：动态注册、外部 MCP 与超时

- 新增 `ToolRegistry.register(name, description, parameters, handler, contexts)`：任意 JSON schema，
  按 `reactive|drive_tick|background` 声明可见路径；`DXKUMA_TOOL_MODULES` 的模块在启动时经
  `register(registry)` 装载。`DXKUMA_MCP_SERVERS` 直接并入 SDK `mcp_servers`，其工具以
  `mcp__<server>__*` 放行。
- 外部工具统一包一层单次超时（`DXKUMA_TOOL_TIMEOUT_SECONDS`，默认 30s），超时/异常均转普通
  error tool result，不自动重试；计入刹车实质轮，第二层只剩回复类工具时一并收掉。
- 与内置工具重名时跳过并告警。
- **底物差异**：注册工具并入进程内 MCP server（`mcp__agent__<name>`），不引入外部 handler 进程；
  MCP server 仍是 SDK 配置的独立连接。

## 落点

- 模块：`tools/registry.py`
- 测试：`tests/tools/test_visibility.py`
- 迁移门：1
