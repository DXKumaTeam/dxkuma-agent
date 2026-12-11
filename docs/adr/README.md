# ADR 索引

> 本目录移植自旧规格 `docs/adr/`（2026-12-05）。**每条开头的定性、底物差异与落点是本仓权威**；原文中的 core/host、any-llm、流式等描述只作决策背景。

> 定性：保留＝语义与测试照搬、实现重写；改形＝语义保留、实现替换；重写＝语义变更；作废＝被取代。
>
> 唯一保留旧项目字样的位置是 issue/PR 链接的 URL；配置键已统一改 `DXKUMA_*`，旧包名在正文中叙述化。

| ADR                                                         | 标题                                                                                               | 定性 |
| ----------------------------------------------------------- | -------------------------------------------------------------------------------------------------- | ---- |
| [0001](0001-standalone-core-and-ports.md)                   | 独立项目：平台无关 core，端口降为内部测试缝                                                        | 改形 |
| [0002](0002-runtime-substrate.md)                           | 运行时基座：CC 回合取代自研 loop（作废）                                                           | 作废 |
| [0003](0003-reply-protocol-ownership.md)                    | 回复协议与渲染归属：core 拥机制，注册风味                                                          | 改形 |
| [0004](0004-capability-abstraction.md)                      | 平台能力抽象：能力 port + core 拥降级策略                                                          | 改形 |
| [0005](0005-affective-state.md)                             | 情感态：机械模型 + 有界群氛围传染 + 中央调节器                                                     | 保留 |
| [0006](0006-agency-and-drive.md)                            | 能动性：drive tick + 自发目标并入单一出口 + 离线反思闭环                                           | 改形 |
| [0007](0007-cold-start.md)                                  | 冷启动与渐进解锁                                                                                   | 保留 |
| [0008](0008-relationship-network.md)                        | 关系网：保留两层网 + 采纳关系多轴                                                                  | 保留 |
| [0009](0009-memory-engineering.md)                          | 记忆工程：向量必备 + 三因子召回 + 两层注入 + 归档拆分 + delta 真增量                               | 改形 |
| [0010](0010-operations.md)                                  | 独立插件运营：忘记我/隐私、成本治理、可解释性、可测性                                              | 改形 |
| [0011](0011-technology-selection.md)                        | 选型决策：substrate=any-llm、后端=PG+Qdrant、embedding/TTS/阈值治理                                | 改形 |
| [0012](0012-self-message-control-and-tool-driven-output.md) | 自发消息控制与输出工具化：send/recall/edit 工具 + core 句柄 + send-state 路由                      | 改形 |
| [0013](0013-crash-recovery-and-side-effect-contract.md)     | 崩溃恢复与副作用契约：丢弃在途请求 + 请求事务 + at-most-once（层叠于 ADR-0012 句柄/Sent Log 之上） | 重写 |
| [0014](0014-environmental-awareness.md)                     | 环境感知 / 跨插件事件流：EnvironmentSignal（前处理并列类型）+ 分层消费 + 易逝                      | 保留 |
| [0015](0015-topic-memory-knowledge-and-persona-lore.md)     | 话题记忆：Knowledge（学习型）+ Persona Lore（声明型）共用触发注入引擎                              | 保留 |
| [0016](0016-reference-resolution.md)                        | 回指消解：写入侧二元 fail-closed 门控                                                              | 保留 |
| [0017](0017-reactive-timing-and-coverage.md)                | 反应式时序与覆盖：已读延迟窗 + 选择性回应                                                          | 保留 |
| [0018](0018-temporal-awareness.md)                          | 时间感：距上次交互 + 时段感知                                                                      | 保留 |
| [0019](0019-tool-port.md)                                   | 工具项：自定义工具/MCP 接入的第八类 port                                                           | 改形 |
| [0020](0020-deep-task-delegation.md)                        | 深挖任务委托：异步、带工具、隔离任务上下文的子任务机制                                             | 改形 |
| [0021](0021-persona-drift-guard.md)                         | 人设漂移守护：反思写入的语义否决闸                                                                 | 保留 |
| [0022](0022-security-baseline.md)                           | 安全基线：core 正交的防注入/角色连续性防线                                                         | 改形 |
| [0023](0023-directed-interaction-primitives.md)             | 定向交互原语（作废，并入 0030）                                                                    | 作废 |
| [0024](0024-learned-stickers.md)                            | 习得贴纸：被动多模态识别 + Knowledge 治理形状 + 检索工具消费                                       | 保留 |
| [0025](0025-immediate-follow-up.md)                         | 即刻追问：`expects_reply` 显式标记 + 复用 Recall/drive-tick 短时程触发                             | 保留 |
| [0026](0026-realtime-presence-status.md)                    | 实时状态感知：在线状态触发 Recall 时机 + 输入状态纯参考（私聊专属）                                | 保留 |
| [0027](0027-cross-platform-profile-pull.md)                 | 跨平台资料拉取：自发目标触发 + 深挖任务委托执行形状 + per-user 显式同意                            | 保留 |
| [0028](0028-native-multimodal-routing.md)                   | 原生多模态路由                                                                                     | 改形 |
| [0029](0029-unified-trigger-pipeline.md)                    | 统一触发路径：reactive 与主动开口合一                                                              | 保留 |
| [0030](0030-open-interaction-registry.md)                   | 交互原语开放化：ingress registry 取代 core 固定 kind                                               | 改形 |
| [0031](0031-on-demand-memory-search.md)                     | 记忆深度搜索：习得贴纸形状的按需 search_memory 工具                                                | 保留 |
| [0032](0032-group-slow-interrupt-opt-in.md)                 | 群内慢中断：能量窗口式插句嘴，opt-in 分层隐私                                                      | 保留 |
| [0033](0033-non-prod-sqlite-backends.md)                    | 非生产环境默认 SQLite + sqlite-vec                                                                 | 新增 |
| [0034](0034-trial-session-gate.md)                          | 测试期会话闸门：默认丢弃，仅管理员私聊与白名单放行                                                 | 新增 |
| [0035](0035-session-workspace-isolation.md)                 | 会话级工作目录隔离：每 chat 一个 cwd，沙盒写入边界跟随                                            | 新增 |
| [0036](0036-archive-hold-retention.md)                      | 迁入历史按会话版本钉住回收：活跃即解锁                                                            | 新增 |
