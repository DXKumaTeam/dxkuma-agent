import os
from datetime import UTC, datetime, timedelta

from dxkuma_agent.domain import ChatKey, Scope
from dxkuma_agent.runner.workspace import ensure, path_for, prune, remove


def test_paths_are_deterministic_and_distinct(tmp_path) -> None:
    a = ChatKey("onebot12", Scope.GROUP, "g1")
    b = ChatKey("onebot12", Scope.GROUP, "g2")
    assert path_for(tmp_path, a) == path_for(tmp_path, a)
    assert path_for(tmp_path, a) != path_for(tmp_path, b)
    assert path_for(tmp_path, a).parent == tmp_path


def test_ensure_marker_and_remove(tmp_path) -> None:
    chat = ChatKey("onebot12", Scope.PRIVATE, "u:1")
    path = ensure(tmp_path, chat)
    assert path.is_dir()
    assert (path / "chat").read_text(encoding="utf-8") == str(chat)
    (path / "chat").write_text("kept", encoding="utf-8")
    ensure(tmp_path, chat)
    assert (path / "chat").read_text(encoding="utf-8") == "kept"
    remove(tmp_path, chat)
    assert not path.exists()
    remove(tmp_path, chat)


def test_prune_only_old(tmp_path) -> None:
    old = ensure(tmp_path, ChatKey("onebot12", Scope.PRIVATE, "old"))
    new = ensure(tmp_path, ChatKey("onebot12", Scope.PRIVATE, "new"))
    stamp = (datetime.now(UTC) - timedelta(days=40)).timestamp()
    os.utime(old, (stamp, stamp))
    assert prune(tmp_path, datetime.now(UTC) - timedelta(days=30)) == 1
    assert not old.exists() and new.exists()
    assert prune(tmp_path / "missing", datetime.now(UTC)) == 0
