from dxkuma_agent.ops.explain import explain


def test_explain_silent_verdict() -> None:
    text = explain(
        {
            "kind": "silent",
            "trigger_path": "drive_tick",
            "payload": {
                "trigger_kind": "periodic",
                "verdict": "silent_level1",
                "score": 0.6,
                "threshold": 0.5,
                "reflection_offset": 0.0,
                "unlock_level": 0.6,
                "familiarity": 0.0,
                "affect": {"valence": 0.0, "energy": 0.0, "dominance": 0.0},
                "budget_remaining": 1.5,
            },
        }
    )
    assert "drive_tick" in text and "silent_level1" in text
    assert "阈值 0.5" in text
    assert "预算余量 1.5" in text


def test_explain_outcome_coverage() -> None:
    text = explain(
        {
            "kind": "outcome",
            "trigger_path": "reactive",
            "payload": {
                "sends": 1,
                "addressed": ["m1"],
                "skipped": ["m2"],
                "intents": ["i1"],
                "recalled_ids": ["e1"],
            },
        }
    )
    assert "发出 1 条" in text and "m1" in text and "跳过" in text and "m2" in text
    assert "i1" in text and "e1" in text


def test_explain_outcome_reports_send_failure() -> None:
    text = explain(
        {
            "kind": "outcome",
            "trigger_path": "drive_tick",
            "payload": {
                "sends": 0,
                "addressed": [],
                "skipped": ["m1"],
                "send_failed": 1,
            },
        }
    )
    assert "发送失败" in text and "1 条发送失败" in text


def test_explain_drift_veto_and_reflection_error() -> None:
    text = explain(
        {
            "kind": "drift_veto",
            "payload": {
                "lesson": "skill",
                "name": "少@",
                "reason": "太机械",
                "judge_failed": True,
            },
        }
    )
    assert "技能" in text and "少@" in text and "太机械" in text and "失败" in text
    knowledge = explain(
        {"kind": "drift_veto", "payload": {"lesson": "knowledge", "name": "生日"}}
    )
    assert "知识" in knowledge and "生日" in knowledge
    error = explain({"kind": "reflection_error", "payload": {"error": "down"}})
    assert "down" in error


def test_drift_words_cover_all_kinds() -> None:
    from dxkuma_agent.ops.explain import _DRIFT_WORDS

    assert set(_DRIFT_WORDS) == {"profile", "skill", "knowledge", "sticker"}
    sticker = explain(
        {"kind": "drift_veto", "payload": {"lesson": "sticker", "name": "u1"}}
    )
    assert "贴纸" in sticker


def test_explain_unknown_kind_falls_back() -> None:
    text = explain({"kind": "reaction_sent", "payload": {"emoji_id": "66"}})
    assert "reaction_sent" in text and "66" in text
