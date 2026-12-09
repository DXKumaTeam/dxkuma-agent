"""跑检索回归样例并输出 recall@k / MRR；低于门槛退出 1。"""

from __future__ import annotations

import argparse
from pathlib import Path

from dxkuma_agent.memory.eval import load_cases, rank, recall_at, reciprocal_rank
from dxkuma_agent.memory.recall import RecallWeights

DEFAULT = Path("tests/eval/retrieval_cases.json")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default=str(DEFAULT))
    ap.add_argument("--min-recall", type=float, default=0.99)
    ap.add_argument("--min-mrr", type=float, default=0.99)
    args = ap.parse_args()
    cases = load_cases(args.cases)
    weights = RecallWeights(mood=0.6)
    recalls, mrrs = [], []
    for case in cases:
        got = rank(case, weights)
        recalls.append(recall_at(got, case.expected, case.top_k))
        mrrs.append(reciprocal_rank(got, case.expected))
        flag = "ok" if got[: len(case.expected)] == list(case.expected) else "MISS"
        print(f"[{flag}] {case.name}: {got}")
    recall = sum(recalls) / len(recalls)
    mrr = sum(mrrs) / len(mrrs)
    print(f"cases={len(cases)} recall@{cases[0].top_k}={recall:.3f} mrr={mrr:.3f}")
    return 0 if recall >= args.min_recall and mrr >= args.min_mrr else 1


if __name__ == "__main__":
    raise SystemExit(main())
