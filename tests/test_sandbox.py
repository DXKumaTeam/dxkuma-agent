import pytest

from dxkuma_agent.config import DEFAULT_SANDBOX
from dxkuma_agent.runner.sandbox import SandboxConfigError, enforce, issues


def test_default_has_no_issues() -> None:
    assert issues(DEFAULT_SANDBOX) == []


def test_disabled_and_open_flags() -> None:
    assert "disabled" in issues({**DEFAULT_SANDBOX, "enabled": False})[0]
    assert any(
        "failIfUnavailable" in i
        for i in issues({**DEFAULT_SANDBOX, "failIfUnavailable": False})
    )
    assert any("白名单" in i for i in issues({**DEFAULT_SANDBOX, "network": {}}))
    assert any(
        "strictAllowlist" in i
        for i in issues({**DEFAULT_SANDBOX, "network": {"allow": ["x"]}})
    )


def test_enforce_fail_closed() -> None:
    with pytest.raises(SandboxConfigError):
        enforce({**DEFAULT_SANDBOX, "network": {}})
    disabled = {**DEFAULT_SANDBOX, "enabled": False}
    assert issues(disabled)


def test_enforce_open_mode_returns_issues() -> None:
    weak = {**DEFAULT_SANDBOX, "failIfUnavailable": False, "network": {}}
    assert enforce(weak)
