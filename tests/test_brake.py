from dxkuma_agent.runner.state import BrakeCounter


def test_exempt_tools_do_not_count() -> None:
    b = BrakeCounter(layer1=2, layer2=3)
    for _ in range(10):
        assert b.on_assistant_turn(["reply", "react", "poke", "commit_memory"]) == 0
    assert b.substantive_turns == 0
    assert not b.layer2_active


def test_layer_transitions() -> None:
    b = BrakeCounter(layer1=2, layer2=4)
    assert b.on_assistant_turn(["search_memory"]) == 0
    assert b.on_assistant_turn(["search_memory"]) == 1
    # 第一层只发一次
    assert b.on_assistant_turn(["search_memory"]) == 0
    assert b.on_assistant_turn(["search_memory"]) == 2
    assert b.layer2_active


def test_layer2_allows_only_reply_react_poke_and_commit() -> None:
    b = BrakeCounter(layer1=1, layer2=1)
    b.on_assistant_turn(["bash"])
    assert b.allows("reply")
    assert b.allows("react")
    assert b.allows("poke")
    assert b.allows("commit_memory")
    assert not b.allows("search_memory")


def test_pure_text_turn_counts() -> None:
    b = BrakeCounter(layer1=1, layer2=9)
    assert b.on_assistant_turn([]) == 1
