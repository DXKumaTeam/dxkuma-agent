from dataclasses import fields

from dxkuma_agent.adapters.capabilities import FALLBACK, CapabilitySet


def test_every_capability_has_fallback() -> None:
    for f in fields(CapabilitySet):
        assert f.name in FALLBACK


def test_edit_fallback_choice() -> None:
    assert CapabilitySet(edit=True).edit_or_resend()
    assert not CapabilitySet(edit=False).edit_or_resend()
