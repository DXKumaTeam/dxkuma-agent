# 门 6 验收（进行中）：运营加固

日期：2026-12-08。已交付切片与未完成项记录。

## 范围

六池成本记账与查询：`/cost` 私聊只读汇总、`delegate` 池超限拒绝、`reflection`/`reply`/`proactive`
计数、30 天与 `/forget` 清理。计数按次（接入真实 usage 前的代理指标）。`/why_query` 假设性
检索：给定 query 与可选模拟情感坐标，召回候选并展示 recency/importance/relevance/mood 分维度
得分（不产生回合）。沙盒配置 fail-closed：启动前校验，`enabled+failIfUnavailable` 下缺网络
白名单/未开 strict 直接拒绝启动，非致命问题按列表返回。reef 契约入口：套件本身已按
`DXKUMA_CC_BIN` 可切换，新增 `scripts/contract_both.py` 双跑与 CI 条件 reef job（二进制缺失
如实跳过）。`/audit` 私聊只读最近审计摘要（默认 50，夹 1–200），支持 `chat=`/`kind=`
过滤与 `export` 导出 JSONL 文件（`DXKUMA_AUDIT_EXPORT_DIR`，默认 `data/audit`），不进上下文。

## 证据

| 项 | 命令 | 结果 |
|---|---|---|
| 单测 | `uv run pytest -m "not contract and not integration"` | 198 passed |
| 集成（真 PG 19／Qdrant） | `uv run pytest -m integration` | 7 passed |
| 契约（真 claude） | `uv run pytest -m contract` | 13 passed |
| 静态 | `uv run ruff check .` | 通过 |

## 已定行为

- 六池常量 reply/proactive/reflection/multimodal/embedding/delegate；上限走静态 config，0 为无限。
- `/cost` 只私聊、只读、不回显历史明细；每池带“上限/无上限”。
- 委托与跨平台拉取在 `delegate` 池到上限时拒绝起任务；委托工具返回明确文案。
- 成本行带 `chat_id`，进 30 天清理与 `/forget` 短表。
- 默认沙盒声明 `network.allow=[api.anthropic.com]` + `strictAllowlist=true`；校验是纯函数，
  平台是否真的提供沙盒仍由 SDK 在回合内报错（Windows 即如此）。
- `/audit` 只私聊、只读、按时间倒序；payload 截 120 字；可按 `chat=`/`kind=` 过滤，
  `export` 把同样过滤结果写成 JSONL 到本地目录；审计仍 30 天清理、绝不进模型上下文。
- `/why_query` 只私聊；query 截 200 字；`@valence,energy` 可显式给坐标，缺省取当前有效情感态；
  可见性过滤与正式召回同源；只读 top 10，不改任何状态。

## 未完成


- 无监护人名单，私聊即视为监护人；`/audit export` 只落本地文件，未走平台上传。
- reef 本地环境无二进制，双跑脚本本次实际只跑了 claude；CI reef job 依赖 `vars.REEF_CC_BIN`。
- 沙盒只在配置层 fail-closed，未在 Linux 目标机实测；Windows 无能力位，已知会在回合内报错。
- reef 未实测：缺二进制；CI job 只在 workflow_dispatch 且找不到二进制时静默跳过。
- 成本只有次数没有 token 用量；reply/proactive 计数在预算拒绝后的事故路径未单独标记。
- `/why_query` 无 embedding 时不可用，未给离线回退；不展示候选 id。
