import pytest

from dxkuma_agent.runner.speech import SpeechFormatter

FIXES = [["滴蜡熊", "迪拉熊"], ["mai", "mai1"]]


def test_ascii_replacement_respects_word_boundary() -> None:
    f = SpeechFormatter(FIXES)
    assert f.render("maimai 的滴蜡熊说 mai~") == "maimai 的迪拉熊说 mai1~"
    assert f.render("mai") == "mai1"
    assert f.render("mai1 不用再改") == "mai1 不用再改"


def test_bracketed_inner_and_action_are_dropped() -> None:
    f = SpeechFormatter(FIXES)
    assert f.render("【好难mai…】这个本熊不懂mai~（歪头）") == "这个本熊不懂mai1~"


def test_nested_brackets_and_spacing() -> None:
    f = SpeechFormatter()
    assert f.render("【想（其实）想】 你好  （歪头）") == "你好"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("【嗯】", "嗯"),
        ("（歪头）", "歪头"),
        ("【在吗", "在吗"),
        ("前半（后半", "前半后半"),
    ],
)
def test_unpaired_or_only_brackets_keep_content(raw: str, expected: str) -> None:
    assert SpeechFormatter().render(raw) == expected


def test_only_markers_fall_back_to_original() -> None:
    assert SpeechFormatter().render("（）【】") == "（）【】"


def test_plain_text_spacing_collapsed_and_fixes_applied() -> None:
    assert SpeechFormatter(FIXES).render("滴蜡熊来了  哈") == "迪拉熊来了 哈"


def test_display_strips_marks_but_keeps_pronunciation() -> None:
    f = SpeechFormatter(FIXES)
    assert f.render_display("【好难】这个本熊不懂mai~（歪头）") == "这个本熊不懂mai~"
    assert f.render_display("【在吗") == "在吗"
    assert f.render_display("（）【】") == "（）【】"


@pytest.mark.parametrize(
    "bad",
    [
        [["a"]],
        [["", "x"]],
        [["ok", "x"], ["a", "b", "c"]],
    ],
)
def test_malformed_pairs_fail_fast(bad: list[list[str]]) -> None:
    with pytest.raises(ValueError, match="SPEECH_FIXES"):
        SpeechFormatter(bad)  # type: ignore[arg-type]
