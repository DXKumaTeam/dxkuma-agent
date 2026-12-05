# ADR-0023 定向交互原语（作废，并入 0030）

> **移植自** arise `docs/adr/0023-directed-interaction-primitives.md`（2026-12-05）。
> **定性**：作废（已被 ADR-0029/0030 取代）。
> **底物**：nonebot 适配器事件＋MCP 工具。

## 原决策

`ConversationInput.interaction` 事件、固定 kind、能力港 send/receive 拆分。

## 作废原因

固定 kind 与能力位已被 ADR-0030 的开放登记取代；触发统一并入 ADR-0029。本仓不单独继承。

## 接替

见 ADR-0030（交互登记）与 ADR-0029（统一触发）。

## 落点

无独立模块；由 ADR-0030 的落点承接。
