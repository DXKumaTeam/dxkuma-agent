import json
from pathlib import Path

import pytest

from dxkuma_agent.gating.replay import (
    Confusion,
    Outcome,
    ReplayError,
    load_jsonl,
    parse_gate,
    parse_outcome,
    render,
    replay,
)
from scripts.replay_calibration import main


def gate(
    kind: str = "proceed",
    *,
    round_id: str = "r1",
    familiarity: float = 0.5,
    trigger_kind: str = "periodic",
) -> dict:
    return {
        "round_id": round_id,
        "kind": kind,
        "payload": {
            "trigger_kind": trigger_kind,
            "trigger_path": "drive_tick",
            "familiarity": familiarity,
            "unlock_level": 1.0,
            "affect": {"valence": 0.0, "energy": 0.0, "dominance": 0.0},
        },
    }


def test_parse_and_outcome() -> None:
    record = parse_gate(gate())
    assert record is not None and record.recorded_pass
    assert parse_gate({"kind": "outcome"}) is None
    budget = parse_gate({"kind": "silent", "payload": {"verdict": "silent_budget"}})
    assert budget is not None and budget.recorded_pass
    level1 = parse_gate({"kind": "silent", "payload": {"verdict": "silent_level1"}})
    assert level1 is not None and not level1.recorded_pass
    parsed = parse_outcome({"round_id": "r1", "payload": {"sends": 0}})
    assert parsed is not None and parsed[1].false_trigger
    assert Outcome(sends=1, addressed=0).false_trigger
    assert not Outcome(sends=1, addressed=1).false_trigger
    assert parse_outcome({"payload": {"sends": 1}}) is None


def test_replay_counts_change_and_false_trigger() -> None:
    rows = [
        gate(round_id="r1"),
        gate("silent", round_id="r2"),
        gate("proceed", round_id="r3", trigger_kind="event"),
        {"kind": "edit"},
        gate(round_id="r4"),
    ]
    outcomes = {"r1": Outcome(sends=1), "r2": Outcome(sends=0, addressed=0)}
    report = replay(rows, outcomes=outcomes)
    assert report.total == 5 and report.replayed == 4 and report.skipped == 1
    assert report.recorded_pass == 3 and report.candidate_pass == 4
    assert report.changed == 1
    assert report.with_outcome == 2 and report.false_triggers == 2
    assert report.false_trigger_rate == 1.0
    assert report.no_followup == 2
    assert report.confusion == Confusion(both_pass=3, extra_pass=1)


def test_override_can_flip_verdict() -> None:
    report = replay([gate()], overrides={"threshold_base": 0.9})
    assert report.changed == 1 and report.candidate_pass == 0
    assert report.confusion == Confusion(lost_pass=1)
    diff = report.diffs[0]
    assert diff.round_id == "r1" and diff.recorded and not diff.candidate
    assert "逐条差异" in render(report) and "放行→沉默" in render(report)
    with pytest.raises(ReplayError, match="不可覆盖"):
        replay([gate()], overrides={"mood_weight": 1.0})


def test_bad_lines_counted(tmp_path: Path) -> None:
    path = tmp_path / "d.jsonl"
    path.write_text('{"kind":"proceed","payload":{}}\n{oops\n[1]\n', encoding="utf-8")
    rows, bad = load_jsonl(path)
    assert len(rows) == 1 and bad == 2


def test_cli_json_output(tmp_path: Path, capsys) -> None:
    decisions = tmp_path / "d.jsonl"
    decisions.write_text(json.dumps(gate()) + "\n", encoding="utf-8")
    outcomes = tmp_path / "o.jsonl"
    outcomes.write_text(
        json.dumps({"round_id": "r1", "payload": {"sends": 1}}) + "\n",
        encoding="utf-8",
    )
    code = main([str(decisions), "--outcomes", str(outcomes), "--json"])
    assert code == 0
    data = json.loads(capsys.readouterr().out)
    assert data["confusion"]["both_pass"] == 1
    assert data["false_trigger_rate"] == 1.0


def test_cli_empty_file_exits_1(tmp_path: Path) -> None:
    decisions = tmp_path / "d.jsonl"
    decisions.write_text("", encoding="utf-8")
    assert main([str(decisions)]) == 1


def test_render_marks_na() -> None:
    from dxkuma_agent.gating.replay import Report

    assert "n/a" in render(Report())
