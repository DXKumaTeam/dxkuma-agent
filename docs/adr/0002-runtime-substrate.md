# ADR-0002 运行时基座：CC 回合取代自研 loop（作废）

> **移植自** arise `docs/adr/0002-runtime-substrate.md`（2026-12-05）。
> **定性**：作废（决策被底物替换，阶段顺序下沉到 runner）。
> **底物**：Claude Agent SDK 回合；每回合新会话；无 CLI/channel。

## 原决策

自研极简状态机：组装上下文 → 流式 LLM → 增量解析 → Outbox → 工具循环 + `run_limit` 硬刹；substrate 定 any-llm。

## 作废原因

CC 已拥有 loop、prompt、工具循环、compaction、权限与用量。再自研一层等于双循环，且 prompt 顺序也拿不回来。

## 接替决策

- 回合 runner 固定阶段：`assemble → sdk → tools → sends → commit → embed → archive`。
- `run_limit` 变实质轮刹车：6 轮尾注提醒、10 轮只许 reply/commit；`max_turns=50` 仅安全网；墙钟 120 秒。
- 流式解析与 any-llm 见 ADR-0003、ADR-0011。

## 落点

- 模块：`src/dxkuma_agent/runner/pipeline.py`
- 测试：`tests/test_round_pipeline.py`
- 门：0
