from pathlib import Path

from dxkuma_agent.memory.eval import load_cases, rank, recall_at, reciprocal_rank
from dxkuma_agent.memory.recall import RecallWeights

CASES = Path(__file__).parent / "eval" / "retrieval_cases.json"
WEIGHTS = RecallWeights(mood=0.6)


def test_cases_exact_rank() -> None:
    cases = load_cases(CASES)
    assert len(cases) >= 8
    for case in cases:
        got = rank(case, WEIGHTS)
        assert got[: len(case.expected)] == list(case.expected), case.name


def test_aggregate_metrics() -> None:
    cases = load_cases(CASES)
    recalls = [recall_at(rank(c, WEIGHTS), c.expected, c.top_k) for c in cases]
    mrrs = [reciprocal_rank(rank(c, WEIGHTS), c.expected) for c in cases]
    assert sum(recalls) / len(recalls) >= 1.0
    assert sum(mrrs) / len(mrrs) >= 0.99


def test_recall_and_rr_helpers() -> None:
    expected = ("a", "b")
    assert recall_at(["a", "x", "b"], expected, 3) == 1.0
    assert recall_at(["a", "x", "y"], expected, 3) == 0.5
    assert recall_at([], expected, 3) == 0.0
    assert reciprocal_rank(["x", "a", "b"], expected) == 0.5
    assert reciprocal_rank(["x"], expected) == 0.0
