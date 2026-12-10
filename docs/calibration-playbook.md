# 阈值与系数标定 playbook（ADR-0011 §7 产物）

> 状态：流程文档与回放骨架已就绪，**真实数据未就绪**（零部署）。在此之前所有参数保持保守默认，
> 禁止凭直觉改数。研究材料（Hermes/OpenClaw）里的具体数字只作方向参照，不作来源。

## 1. 目的

把 ADR-0011 §7 的治理模型落成可执行流程：保守默认 → 真实 QQ 决策快照 → 离线录制回放 →
指定子集在界内在线自调。范围只动**数字**，不动门控/情感方程语义。

交付两件：本文档 + 从回放产出的 `thresholds.<env>.json` 参考 config（形状见 §8）。数字未产出前，
参考 config 就是不生成的占位。

## 2. 分层归属

| 层 | 谁改 | 本文档里的具体对象 |
| --- | --- | --- |
| 静态 config（运维，不自动改） | 本 playbook 的候选 | `DXKUMA_RECALL_WEIGHT_*`、`DXKUMA_SILENCE_BUDGET_*`、`DXKUMA_READ_DELAY_*`、`DXKUMA_LINGER_*`、`DXKUMA_RESOURCE_ENERGY_*`、`DXKUMA_PROACTIVITY_OFFSET_FLOOR/CEILING`、`DXKUMA_SKILL_SIMILARITY_THRESHOLD` |
| 情感态调制（机械方程，系数是 config） | 同上，但需回放验证轨迹 | `DXKUMA_AFFECT_LOCK_*`、`DXKUMA_AFFECT_RATES`、`DXKUMA_AFFECT_SLOW_RATE`、`DXKUMA_AFFECT_OUTCOME_DELTA`、`DXKUMA_AFFECT_COMPRESSION_FLOOR`、`DXKUMA_TENSION_HALF_LIFE_SECONDS`、`DXKUMA_FAMILIARITY_HALF_LIFE_DAYS` |
| 反思自动调（有界 nudge） | 反思闭环，只有步长/边界归静态层 | offset `UP/DOWN_STEP`、`DECAY_PER_HOUR`、[floor, ceiling] |

门控阈值不跨层：基值由情感方程产出，反思只叠加界内 offset。

## 3. 现成数据面

- 决策快照表 `decision`：`kind`（`silent`/`proceed`/`outcome`/`drift_veto`/`edit`/`self_recall` 等）、
  `trigger_path`、`payload`、`created_at`；per-chat 保留条数由
  `DXKUMA_DECISION_SNAPSHOT_RETAIN_PER_CHAT` 控制（标定期间调大）。
- `proceed`/`silent` 载荷：`trigger_kind/path`、`familiarity`、`unlock_level`、`reflection_offset`、
  affect 三轴、`score`、`threshold`、`verdict`、`budget_remaining`。
- `outcome` 载荷：`addressed`/`skipped`、`sends`、注入条目、召回/归档 id、`budget_remaining`。
- 审计表（30 天）里有 `send_failed`、`cost_rejected`、`tts_sent` 等降级/成本事件；成本七池分表。
- 确定性检索评测集：`tests/eval/retrieval_cases.json` + `memory/eval.py`（排序/可见性，不含语义质量）。

## 4. 采集

1. 选窗口：至少 14 个自然日、覆盖工作日/周末；按 chat 抽样，私聊与群聊分层，最少各 20 个活跃 chat。
2. 导出：`uv run python scripts/export_calibration.py out/ --days 14 [--chat <id>]`，从决策快照表
   生成 `decisions.jsonl`/`outcomes.jsonl`（只带 id/数值/时间，不带原文）；`decision` 与
   `outcome` 以 `round_id` 对齐，缺失 outcome 的 proceed 记"无后续"。未过门控的 proceed 自动
   跳过。导出脚本退出 1 表示窗口内没有可回放样本。
3. 同步导出当次日志的 `send_failed`/`cost_rejected` 计数与成本池用量，作为降级率/成本基线。
4. 隐私：导出文件不过夜留在开发机之外；敏感 chat 可只保留数值列。

## 5. 回放

回放工具已建：`src/dxkuma_agent/gating/export.py` 从库导出，`gating/replay.py` 与
`scripts/replay_calibration.py` 离线重算。回放输入导出的 JSONL，输出指标表与逐条差异：

```bash
uv run python scripts/replay_calibration.py decisions.jsonl \
  --outcomes outcomes.jsonl --overrides '{"familiarity_weight": 0.4}'
```

实现边界：只回放级一门（分数/阈值），沉默预算依赖当时 presence 状态，不重算；录制为
`silent_budget` 的样本按级一已过参与对比。覆盖字段限 `level1_base`、`followup_bonus`、
`familiarity_weight`、`threshold_base`。步骤：

1. 用快照里的触发、familiarity、unlock、offset、affect 重建 `GateInput`。
2. 以候选参数重算 `level1_score`/`threshold`/`verdict`，与录制 verdict 对比得混淆矩阵。
3. 对 `proceed` 样本按 outcome 判"主动是否白说"：`sends == 0` 或无任何 addressed 记误触发。
4. 召回类样本用同一 query 重跑 `recall.score`/`visible`，按录制排序算 precision@k / MRR（工具未
   覆盖，需单独脚本）。
5. 降级率 = `send_failed + cost_rejected` / 尝试数；情感轨迹按相邻快照差分重建，验证锁定/衰减
   方向不反（均属人工核对）。

指标三个：**主动误触发率**（主）、**召回 precision@k**、**降级率**（护栏，不显著变差才算过）。

## 6. 候选生成

- 一次只动一层；先静态层、再情感系数、最后 offset 步长/边界。
- 每个候选先写"预期方向 + 可接受区间"，回放后再看数，不做事后解释。
- 网格要有界：权重/系数按当前值的 ±25% 取 3 档；阈值的 baseline 类只动 baseline/scale 两旋钮。
- 情感系数改动必须同时过 §5 的轨迹方向检查，否则回退。

## 7. 护栏

- 只在 canary 子集（≤10% chat、≥3 天）上线候选，指标不劣于基线才扩。
- 反思自动调永远夹在 `[floor, ceiling]`，单步不超现有 `UP/DOWN_STEP`；异常按 fail-closed 回默认。
- 每次上线保留上一份 `thresholds.<env>.json`，回滚只需换文件重启。
- 指标窗口固定 7 天；任何指标劣化超 20% 即回滚，不解释。
- 零部署期不生成参考 config；部署后再按本文档走。

## 8. 产物形状

`thresholds.<env>.json` 只是 env 键值映射，由部署方转成环境变量；不引入第二套配置系统：

```json
{
  "DXKUMA_RECALL_WEIGHT_RECENCY": 0.3,
  "DXKUMA_SILENCE_BUDGET_CAPACITY": 3.0,
  "DXKUMA_AFFECT_LOCK_FACTOR": 0.5,
  "DXKUMA_PROACTIVITY_OFFSET_UP_STEP": 0.02
}
```

签核记录（放同一目录 `calibration-log.md`）：日期、窗口、候选文件、指标对比、结论（采用/回退）、执行人。

## 9. 禁用来源

Hermes/OpenClaw 等研究里的具体数字不直接抄；只能用来决定"往哪个方向试"。真实数据缺失时，
宁可保持保守默认，也不拍脑袋给数。
