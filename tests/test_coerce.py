from dxkuma_agent.coerce import as_bool


def test_string_truth_table() -> None:
    assert as_bool("true") is True
    assert as_bool(" YES ") is True
    assert as_bool("false") is False
    assert as_bool("0") is False
    assert as_bool("null") is False


def test_unknown_defaults_by_policy() -> None:
    assert as_bool("maybe") is False
    assert as_bool("maybe", unknown=True) is True


def test_none_and_non_strings() -> None:
    assert as_bool(None, True) is True
    assert as_bool(None) is False
    assert as_bool(1) is True
    assert as_bool(0) is False
