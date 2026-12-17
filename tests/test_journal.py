"""Stop-hook git journal: every store change lands in the store's own git history, never blocking Stop."""
import io
import json
import os
import subprocess
import time

import pytest

from engram import journal
from engram.cli import main

NOTE = "---\nname: n\ndescription: d\ntype: project\n---\nbody\n"


def git(d, *a):
    return subprocess.run(["git", *a], cwd=d, capture_output=True, text=True, check=True).stdout


def stop(monkeypatch, mem, payload=None):
    raw = payload if isinstance(payload, str) else json.dumps(payload or {"session_id": "abcdef123456", "transcript_path": "/t"})
    monkeypatch.setattr("sys.stdin", io.StringIO(raw))
    return main(["pending", "add", "--dir", str(mem)])


@pytest.fixture
def mem(tmp_path):
    d = tmp_path / "mem"
    d.mkdir()
    (d / "a.md").write_text(NOTE)
    return d


def test_non_repo_store_is_initialized_ignored_and_committed(mem, monkeypatch):
    assert stop(monkeypatch, mem) == 0
    assert (mem / ".git").is_dir()
    assert ".engram/" in (mem / ".gitignore").read_text().splitlines()
    assert git(mem, "log", "--format=%s").splitlines() == ["engram: journal abcdef12 (2 files)"]
    assert git(mem, "status", "--porcelain") == ""  # .engram/pending.json ignored
    assert git(mem, "ls-files").split() == [".gitignore", "a.md"]


def test_dirty_repo_store_gets_one_commit_with_fixed_identity(mem, monkeypatch):
    stop(monkeypatch, mem)
    (mem / "a.md").write_text(NOTE + "more\n")
    (mem / "b.md").write_text(NOTE)
    stop(monkeypatch, mem, {"session_id": "s2", "transcript_path": "/t"})
    log = git(mem, "log", "--format=%an <%ae>|%s").splitlines()
    assert log[0] == "engram <engram@localhost>|engram: journal s2 (2 files)" and len(log) == 2


def test_existing_gitignore_gets_the_line_appended_once(mem, monkeypatch):
    git(mem, "init", "-q")
    (mem / ".gitignore").write_text("*.tmp")
    stop(monkeypatch, mem)
    stop(monkeypatch, mem)
    assert (mem / ".gitignore").read_text() == "*.tmp\n.engram/\n"


def test_clean_store_makes_no_commit(mem, monkeypatch):
    stop(monkeypatch, mem)
    assert journal.commit(mem, "x") == "clean"
    assert len(git(mem, "log", "--format=%s").splitlines()) == 1


def test_empty_store_is_left_alone(tmp_path, monkeypatch):
    d = tmp_path / "mem"
    d.mkdir()
    (d / "MEMORY.md").write_text("# index\n")
    assert stop(monkeypatch, d) == 0
    assert not (d / ".git").exists() and not (d / ".gitignore").exists()


def test_store_nested_in_another_repo_is_never_initialized_or_committed(tmp_path, monkeypatch, capsys):
    git(tmp_path, "init", "-q")
    d = tmp_path / "proj" / "memory"
    d.mkdir(parents=True)
    (d / "a.md").write_text(NOTE)
    assert stop(monkeypatch, d) == 0
    assert not (d / ".git").exists()
    assert subprocess.run(["git", "log"], cwd=tmp_path, capture_output=True).returncode != 0  # no commits
    monkeypatch.setattr("engram.store.recall", lambda *a, **k: [])
    monkeypatch.setattr("engram.rejections.surface", lambda found: [])
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"prompt": "where do we deploy the application?"})))
    capsys.readouterr()
    assert main(["hook", "--dir", str(d)]) == 0
    assert capsys.readouterr().out == f"engram: journal is OFF - {d.resolve()} is inside repo {tmp_path.resolve()}\n"


def test_held_index_lock_skips_silently(mem, monkeypatch):
    stop(monkeypatch, mem)
    (mem / "b.md").write_text(NOTE)
    (mem / ".git" / "index.lock").write_text("")
    assert stop(monkeypatch, mem) == 0
    assert journal.commit(mem, "x") == "busy"
    assert "b.md" in git(mem, "status", "--porcelain") and (mem / ".git" / "index.lock").exists()


def test_stale_index_lock_is_removed_and_committed(mem, monkeypatch):
    stop(monkeypatch, mem)
    (mem / "b.md").write_text(NOTE)
    lock = mem / ".git" / "index.lock"
    lock.write_text("")
    old = time.time() - journal.STALE_LOCK_S - 5
    os.utime(lock, (old, old))
    stop(monkeypatch, mem)
    assert not lock.exists() and git(mem, "status", "--porcelain") == ""


def test_tracked_engram_dir_is_untracked_once(mem, monkeypatch):
    git(mem, "init", "-q")
    (mem / ".engram").mkdir()
    (mem / ".engram" / "meta.json").write_text("{}")
    git(mem, "add", "-A")
    git(mem, "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.hooksPath=/dev/null", "commit", "-qm", "old")
    stop(monkeypatch, mem)
    assert ".engram/meta.json" not in git(mem, "ls-files")
    (mem / ".engram" / "meta.json").write_text('{"x": 1}')
    assert journal.commit(mem, "x") == "clean"


def test_gitfile_store_commits_and_honours_its_lock(tmp_path, mem, monkeypatch):
    git(mem, "init", "-q", f"--separate-git-dir={tmp_path / 'sep.git'}")
    assert (mem / ".git").is_file()
    stop(monkeypatch, mem)
    assert git(mem, "status", "--porcelain") == "" and "engram: journal" in git(mem, "log", "--format=%s")
    (mem / "b.md").write_text(NOTE)
    (tmp_path / "sep.git" / "index.lock").write_text("")
    assert journal.commit(mem, "x") == "busy"


def test_case_variant_path_of_own_repo_root_is_not_nested(mem, monkeypatch):
    variant = mem.parent / mem.name.upper()
    if not variant.exists():
        pytest.skip("case-sensitive filesystem")
    stop(monkeypatch, mem)
    (mem / "b.md").write_text(NOTE)
    assert journal.nested(variant) is None
    assert journal.commit(variant, "x") == "committed"


def test_empty_store_in_another_repo_prints_no_off_line(tmp_path):
    git(tmp_path, "init", "-q")
    d = tmp_path / "memory"
    d.mkdir()
    assert journal.nested(d) is None
    (d / "a.md").write_text(NOTE)
    assert journal.nested(d) == tmp_path.resolve()


def test_kill_switch_does_nothing(mem, monkeypatch):
    monkeypatch.setenv("ENGRAM_DISABLE", "1")
    assert stop(monkeypatch, mem) == 0
    assert not (mem / ".git").exists()


def test_failing_git_exits_zero(mem, monkeypatch, capsys, tmp_path):
    fake = tmp_path / "fakegit"
    fake.write_text("#!/bin/sh\necho boom >&2\nexit 1\n")
    fake.chmod(0o755)
    monkeypatch.setattr(journal, "GIT", str(fake))
    assert stop(monkeypatch, mem) == 0
    assert "engram journal:" in capsys.readouterr().err and not (mem / ".git").exists()
    monkeypatch.setattr(journal, "GIT", str(tmp_path / "missing-git"))
    assert stop(monkeypatch, mem) == 0


def test_payload_that_breaks_the_enqueue_still_commits(mem, monkeypatch, capsys):
    assert stop(monkeypatch, mem, "not json{") == 0
    assert "engram pending:" in capsys.readouterr().err
    assert git(mem, "log", "--format=%s").splitlines() == ["engram: journal unknown (2 files)"]


def test_global_hook_that_fails_does_not_stop_the_commit(mem, monkeypatch, tmp_path):
    hooks = tmp_path / "hooks"
    hooks.mkdir()
    for h in ("pre-commit", "commit-msg", "post-commit"):
        (hooks / h).write_text("#!/bin/sh\nexit 1\n")
        (hooks / h).chmod(0o755)
    cfg = tmp_path / "gitconfig"
    cfg.write_text(f"[core]\n\thooksPath = {hooks}\n[commit]\n\tgpgsign = true\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(cfg))
    monkeypatch.setattr(journal, "_ENV", dict(os.environ))
    assert stop(monkeypatch, mem) == 0
    assert git(mem, "log", "--format=%s").startswith("engram: journal")
