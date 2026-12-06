# ADR-0001 独立项目：平台无关 core，端口降为内部测试缝

> **移植自**旧规格 `docs/adr/0001-standalone-core-and-ports.md`（2026-12-05）。
> **定性**：改形（语义按下方底物差异重述；代码全部重写）。
> **底物**：Claude Agent SDK 回合、nonebot＋alconna/uninfo/all4one、无通道/CLI/常驻会话。

## 背景

旧实现最初只是某个 bot 的内部模块，后被拆成独立发布的 nonebot 插件。插件形态为它设计了两方：
平台无关的 core 与负责注入的“宿主”，中间隔着八类 port，并暴露 `configure`／`get_ports`／`Ports`
作为安装面。资源、经济规则、人设全部由外部程序提供，仓内不打包 preset。

本仓比“可被嵌入的插件”再进一步：它本身就是完整项目，nonebot 进程就是产品，没有外部嵌入方。
因此“宿主”失去指代对象，旧 port 清单和公共安装面需要重述。

## 决策

**单一独立项目；core 保持平台无关；旧 port 只保留三个内部测试缝。**

1. **没有 core／宿主两方。** 包内直接组装，不提供 `configure()`／`get_ports()` 公共安装面，也不存在
   “调用方需要实现哪些接口”的契约。`Ports` 降为内部组装 dataclass，启动时构造一次、不从包根导出。
2. **core 平台无关保留为机械约束。** 核心模块不得 import 适配器或 `nonebot.adapters`；平台差异只出现在
   适配器层，经 `nonebot-plugin-alconna`／`nonebot-plugin-uninfo`／`plugin-all4one` 隔离。
3. **只留三个 Protocol 测试缝：storage、embedding、scheduler；其余旧 port 就地解散。**
   - **persona**：单人设，人格是全局文本素材，直接进系统提示；无 `get_persona`／`set_model` 回调。
   - **能力**：能力集由适配器静态声明，来源是 alconna 支持表与平台差异；无 `probe()` port。
   - **前/后处理**：入站经适配器归一化为 `InboundEvent`，出站走 `UniMessage`。
   - **资源**：贴纸/语音目录并入记忆与 skill 素材，不再有旁路 `ResourcePort`。
   - **工具**：进程内 MCP 承载，按回合上下文决定可见集；无工具 port。
   - **经济**：成本账本与预算内置，保留可选 hook 形状但不出现在公共安装面。
4. **人设、记忆、触发策略等平台无关内容全部在本仓。** 独立项目应开箱即用，不要求部署方先写一份
   preset；平台差异收敛在适配器。

## 拒绝了

- **保留公共插件安装面**：没有外部调用方，`configure`／`get_ports` 只增加维护面与文档成本。
- **人设/资源由部署方注入**：每次部署重复搭建，违背独立项目定位。
- **真通用框架**（任意 persona、任意存储开箱即好）：拟人质量高度依赖调优，“任意”不可兑现。
- **继续使用“宿主”一词**：它能指外部程序、进程环境、`~/.claude` 三种东西，独立项目里歧义大于信息。

## 沿革（旧实现期，只留影响形状的三条）

- `get_persona` 曾是 callable，用来同时支持热重载与多人设；后来多人设被砍，只保留“每次重新取”
  的热重载语义（[issue #80](https://code.srcz.one/ProjectKuma/arise/issues/80)、
  [issue #185](https://code.srcz.one/ProjectKuma/arise/issues/185)）。本仓单人设，连 callable 也不再需要。
- 包根曾被定为公开面，只 re-export 三个名字，并加 import 契约守卫平台无关
  （[issue #97](https://code.srcz.one/ProjectKuma/arise/issues/97)）。本仓不发布为可嵌入插件，公开面消失，
  但“core 禁 import 适配器”的机械守卫保留。
- 工具曾作为第八类 port 接入外部工具源；本仓由 SDK 进程内 MCP 直接承载，port 形状消失
  （[ADR-0019](0019-tool-port.md)）。

## 底物差异（本仓）

- 运行于 nonebot；适配器不固定，OneBot 11 首个接入，未覆盖的适配器才写原生分支。
- 无 core/宿主两方、无公共 `configure`/`get_ports`；`Ports` 仅内部组装，内部只留 storage/embedding/scheduler 三个测试缝。
- 单人设，人格是全局文本素材；无 `get_persona`。
- 出口原语走 `UniMessage`；工具由进程内 MCP 承载。
- import-contract：`dxkuma_agent` 核心模块禁 import 适配器/nonebot。

## 落点

- 模块：`src/dxkuma_agent/{adapters,ports,affect,memory,presence,agency,gating,storage,scheduler,runner}/`
- 测试：`tests/test_import_contract.py`
- 迁移门：0
