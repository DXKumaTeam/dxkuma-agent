"""回放决策快照 JSONL，按候选参数重算级一并出指标（ADR-0011）。"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from dxkuma_agent.gating.replay import load_jsonl, parse_outcome, render, replay


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("decisions", type=Path)
    ap.add_argument("--outcomes", type=Path)
    ap.add_argument("--overrides", default="{}", help="GateInput 数值字段的 JSON 覆盖")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    rows, bad = load_jsonl(args.decisions)
    outcomes = {}
    if args.outcomes:
        outcome_rows, outcome_bad = load_jsonl(args.outcomes)
        bad += outcome_bad
        for row in outcome_rows:
            parsed = parse_outcome(row)
            if parsed is not None:
                outcomes[parsed[0]] = parsed[1]
    overrides = {str(k): float(v) for k, v in json.loads(args.overrides).items()}
    report = replay(rows, outcomes=outcomes, overrides=overrides, bad_lines=bad)
    print(
        json.dumps(report.as_dict(), ensure_ascii=False)
        if args.json
        else render(report)
    )
    return 0 if report.replayed else 1


if __name__ == "__main__":
    raise SystemExit(main())
