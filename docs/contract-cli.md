# 可执行契约（claude / reef）

> SDK 版本：`claude-agent-sdk` 0.2.x（Python）。v1 指向 `claude` 2.1.336；reef 必须实现同一契约，用 `DXKUMA_CC_BIN` 切换。契约变更必须先改本文件并补一致性测试。

## 1. 进程与参数

- 由 SDK 以子进程拉起，env 继承并附加 `CLAUDE_CODE_ENTRYPOINT=sdk-py`、`CLAUDE_AGENT_SDK_VERSION`；不得依赖 `CLAUDECODE`。
- 必收参数（顺序不保证）：`--output-format stream-json`、`--verbose`、`--input-format stream-json`。
- 可选参数（本仓实际会用）：`--system-prompt-file`、`--settings <json>`、`--setting-sources=`、`--session-id=<uuid>`、`--resume=<id>`、`--fork-session`、`--max-turns`、`--max-budget-usd`、`--task-budget`、`--model`、`--fallback-model`、`--permission-mode`、`--permission-prompts`、`--tools`、`--add-dir`、`--mcp-config`、`--strict-mcp-config`、`--include-partial-messages`、`--include-hook-events`、`--session-mirror`、`--plugin-dir`、`--json-schema`、`--thinking`、`--thinking-display`、`--max-thinking-tokens`、`--effort`、`--betas`。
- 未知参数按现有 CLI 语义处理；`--resume=`/`--session-id=` 用等号形式。
- stdin 为 NDJSON 流；stdout 为 NDJSON 流；stderr 原样供日志。
- 退出：每次回合以 `result` 消息收束；进程退出码 0 为正常；`max_turns` 等终止原因通过 `result`/`error` 表达。

## 2. 输入

- 用户消息：`{"type":"user","message":{"role":"user","content":...}}`。
- 控制响应：`{"type":"control_response",...}`。
- `--replay-user-messages` 时，收到的用户消息必须原样回显到 stdout。

## 3. 输出

- `system`（`subtype:"init"`）首包：`session_id`、`tools`、`mcp_servers`、`model`、`permissionMode`、`capabilities`、`output_style`、`agents`、`skills`、`plugins`、`slash_commands`、`sandbox_enabled`、`memory_paths`、`apiKeySource`、`claude_code_version`、`messaging_socket_path`。
- `assistant`/`user` 消息含 `parent_tool_use_id`、usage；`stream_event`（开启 partial 时）；`hook_event`（开启 hook 事件时）；`result` 含 `subtype`、`num_turns`、`total_cost_usd`、`usage`、`modelUsage`、`permission_denials`、`duration_ms`。
- 所有消息带 `session_id`、`uuid`、`timestamp`。

## 4. 控制协议

- 初始化：SDK 发送 `initialize` 控制请求，携带 hooks 配置、agents、sdk MCP servers、session store 配置等；可执行文件回 `control_response`。
- `interrupt`：SDK 可中断当前回合；随后必须收束并给出 result。
- 权限：触发时发 `can_use_tool` 控制请求，等待 allow/deny（含 modified input）；`--permission-prompts none` 时不得发，直接拒绝。
- Hook 回调：`PreToolUse`/`PostToolUse`/`UserPromptSubmit`/`Stop`/`PreCompact` 等以控制请求发回 SDK，等待响应；支持 async 与 `defer`。
- SDK MCP：服务器配置 `{"type":"sdk","name":...}` 由 CLI 侧发起 `mcp_message` 控制请求，SDK 在内存中处理并回包；必须支持 `tools/list`、`tools/call` 与工具变更通知。
- 会话镜像：`--session-mirror` 时按 SDK 协议发送转录片段；失败可重试。
- capabilities：init 中声明；SDK 据此决定是否启用 `mcp_call_check_permissions_v1`、`interrupt_*`、`msg_lifecycle_v1`、`sdk_mcp_tools_list_changed`、`lifecycle_idle_v1` 等。

## 5. 认证与模型

- `ANTHROPIC_API_KEY` 或 `--settings` 内 `apiKeyHelper`；`ANTHROPIC_BASE_URL` 允许第三方兼容端点。
- 模型由 `--model` 指定；未知模型窗口由 `CLAUDE_CODE_MAX_CONTEXT_TOKENS` 覆盖。
- Auto mode 分类器：`CLAUDE_CODE_AUTO_MODE_MODEL`、`CLAUDE_CODE_AUTO_MODE_SERVER=0`。

## 6. 沙盒

- 接受 `--settings` 内 `sandbox.{enabled,failIfUnavailable,autoAllowBashIfSandboxed,enableWeakerNestedSandbox,network.allowedDomains,strictAllowlist}`；不可用时按 `failIfUnavailable` 失败而非裸跑。

## 7. 一致性测试

`tests/contract/` 对 claude 与 reef 双跑：

1. 空回合（只 reply）：init 字段、result、退出码。
2. 工具回合：SDK MCP 工具注册、调用、失败结果。
3. 权限：`always_ask` 工具触发 can_use_tool；`none` 时拒绝。
4. 钩子：UserPromptSubmit 附加 context、PreToolUse 拒绝、Stop 阻塞。
5. 中断与墙钟。
6. 会话恢复：`--resume` 续上下文；`--fork-session`。
7. 会话镜像与 PreCompact。
8. 沙盒不可用时的 fail-closed。

任一项失败即 reef 不可用；claude 侧失败即升级阻断。
