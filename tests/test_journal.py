"""Stop-hook git journal: every store change lands in the store's own git history, never blocking Stop."""
import io
import json
import os
import subprocess
import time

import pytest

from cogscribe import journal
from cogscribe.cli import main
from cogscribe.state import state_dir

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
    assert ".cogscribe/" in (mem / ".gitignore").read_text().splitlines()
    assert git(mem, "log", "--format=%s").splitlines() == ["cogscribe: journal abcdef12 (2 files)"]
    assert git(mem, "status", "--porcelain") == ""  # .cogscribe/pending.json ignored
    assert git(mem, "ls-files").split() == [".gitignore", "a.md"]


def test_dirty_repo_store_gets_one_commit_with_fixed_identity(mem, monkeypatch):
    stop(monkeypatch, mem)
    (mem / "a.md").write_text(NOTE + "more\n")
    (mem / "b.md").write_text(NOTE)
    stop(monkeypatch, mem, {"session_id": "s2", "transcript_path": "/t"})
    log = git(mem, "log", "--format=%an <%ae>|%s").splitlines()
    assert log[0] == "cogscribe <cogscribe@localhost>|cogscribe: journal s2 (2 files)" and len(log) == 2


def test_existing_gitignore_gets_the_line_appended_once(mem, monkeypatch):
    git(mem, "init", "-q")
    (mem / ".gitignore").write_text("*.tmp")
    stop(monkeypatch, mem)
    stop(monkeypatch, mem)
    assert (mem / ".gitignore").read_text() == "*.tmp\n.cogscribe/\n"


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
    monkeypatch.setattr("cogscribe.store.recall", lambda *a, **k: [])
    monkeypatch.setattr("cogscribe.rejections.surface", lambda found: [])
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"prompt": "where do we deploy the application?"})))
    capsys.readouterr()
    assert main(["hook", "--dir", str(d)]) == 0
    assert capsys.readouterr().out == f"cogscribe: journal is OFF - {d.resolve()} is inside repo {tmp_path.resolve()}\n"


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


def test_tracked_cogscribe_dir_is_untracked_once(mem, monkeypatch):
    git(mem, "init", "-q")
    (mem / ".cogscribe").mkdir()
    (mem / ".cogscribe" / "meta.json").write_text("{}")
    git(mem, "add", "-A")
    git(mem, "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.hooksPath=/dev/null", "commit", "-qm", "old")
    stop(monkeypatch, mem)
    assert ".cogscribe/meta.json" not in git(mem, "ls-files")
    (mem / ".cogscribe" / "meta.json").write_text('{"x": 1}')
    assert journal.commit(mem, "x") == "clean"


def test_gitfile_store_commits_and_honours_its_lock(tmp_path, mem, monkeypatch):
    git(mem, "init", "-q", f"--separate-git-dir={tmp_path / 'sep.git'}")
    assert (mem / ".git").is_file()
    stop(monkeypatch, mem)
    assert git(mem, "status", "--porcelain") == "" and "cogscribe: journal" in git(mem, "log", "--format=%s")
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
    monkeypatch.setenv("COGSCRIBE_DISABLE", "1")
    assert stop(monkeypatch, mem) == 0
    assert not (mem / ".git").exists()


def test_failing_git_exits_zero(mem, monkeypatch, capsys, tmp_path):
    fake = tmp_path / "fakegit"
    fake.write_text("#!/bin/sh\necho boom >&2\nexit 1\n")
    fake.chmod(0o755)
    monkeypatch.setattr(journal, "GIT", str(fake))
    assert stop(monkeypatch, mem) == 0
    assert "cogscribe journal:" in capsys.readouterr().err and not (mem / ".git").exists()
    monkeypatch.setattr(journal, "GIT", str(tmp_path / "missing-git"))
    assert stop(monkeypatch, mem) == 0


def test_payload_that_breaks_the_enqueue_still_commits(mem, monkeypatch, capsys):
    assert stop(monkeypatch, mem, "not json{") == 0
    assert "cogscribe pending:" in capsys.readouterr().err
    assert git(mem, "log", "--format=%s").splitlines() == ["cogscribe: journal unknown (2 files)"]


def test_global_hook_that_fails_does_not_stop_the_commit(mem, monkeypatch, tmp_path):
    hooks = tmp_path / "hooks"
    hooks.mkdir()
    for h in ("pre-commit", "commit-msg", "post-commit"):
        (hooks / h).write_text("#!/bin/sh\nexit 1\n")
        (hooks / h).chmod(0o755)
    cfg = tmp_path / "gitconfig"
    cfg.write_text(f"[core]\n\thooksPath = {hooks}\n[commit]\n\tgpgsign = true\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(cfg))
    assert stop(monkeypatch, mem) == 0
    assert git(mem, "log", "--format=%s").startswith("cogscribe: journal")


def hook_out(monkeypatch, capsys, mem, prompt="hi"):
    monkeypatch.setattr("cogscribe.store.recall", lambda *a, **k: [])
    monkeypatch.setattr("cogscribe.rejections.surface", lambda found: [])
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"prompt": prompt})))
    capsys.readouterr()
    assert main(["hook", "--dir", str(mem)]) == 0
    return capsys.readouterr().out


@pytest.fixture
def readonly_git(mem, monkeypatch):
    stop(monkeypatch, mem)
    gitdir = mem / ".git"
    subprocess.run(["chmod", "-R", "a-w", str(gitdir)], check=True)
    yield gitdir
    subprocess.run(["chmod", "-R", "u+w", str(gitdir)], check=True)


def test_unwritable_git_raises_not_busy(mem, readonly_git):
    (mem / "b.md").write_text(NOTE)
    with pytest.raises(RuntimeError, match="index.lock"):
        journal.commit(mem, "x")


def test_failure_is_recorded_shown_once_and_cleared_by_a_good_commit(mem, monkeypatch, capsys, readonly_git):
    (mem / "b.md").write_text(NOTE)
    assert stop(monkeypatch, mem) == 0
    err = state_dir(mem) / journal.ERROR_FILE
    assert err.read_text().startswith("RuntimeError: git add failed: ") and err.read_text().count("\n") == 1
    for prompt in ("hi", "/retro now", "where do we deploy the application?"):  # every run, skipped ones too
        out = hook_out(monkeypatch, capsys, mem, prompt)
        assert out.count("cogscribe: journal is OFF - ") == 1 and out.startswith("cogscribe: journal is OFF - RuntimeError: git add")
        assert out.count("\n") == 1
    subprocess.run(["chmod", "-R", "u+w", str(readonly_git)], check=True)
    assert stop(monkeypatch, mem) == 0
    assert not err.exists() and hook_out(monkeypatch, capsys, mem) == ""
    assert "b.md" in git(mem, "show", "--name-only", "--format=", "HEAD")


def test_clean_store_clears_a_recorded_failure(mem, monkeypatch):
    stop(monkeypatch, mem)
    (state_dir(mem) / journal.ERROR_FILE).write_text("RuntimeError: old (2026-01-01T00:00:00Z)\n")
    assert journal.stop(mem, "x") == "clean" and not (state_dir(mem) / journal.ERROR_FILE).exists()


def test_nested_line_wins_over_a_recorded_failure(tmp_path, monkeypatch, capsys):
    git(tmp_path, "init", "-q")
    d = tmp_path / "memory"
    (d / ".cogscribe").mkdir(parents=True)
    (d / "a.md").write_text(NOTE)
    (state_dir(d) / journal.ERROR_FILE).write_text("RuntimeError: x\n")
    assert hook_out(monkeypatch, capsys, d) == f"cogscribe: journal is OFF - {d.resolve()} is inside repo {tmp_path.resolve()}\n"


def test_only_notes_and_gitignore_are_committed(mem, monkeypatch):
    stop(monkeypatch, mem)
    (mem / "gone.md").write_text(NOTE)
    stop(monkeypatch, mem)
    (mem / "gone.md").unlink()
    (mem / "notes" / "sub").mkdir(parents=True)
    (mem / "notes" / "sub" / "x.md").write_text(NOTE)
    (mem / "debug.log").write_text("log")
    (mem / "shot.png").write_bytes(b"\x89PNG")
    assert journal.commit(mem, "s3") == "committed"
    assert git(mem, "log", "-1", "--format=%s") == "cogscribe: journal s3 (2 files)\n"
    assert git(mem, "ls-files").split() == [".gitignore", "a.md", "notes/sub/x.md"]
    assert sorted(git(mem, "status", "--porcelain").splitlines()) == ["?? debug.log", "?? shot.png"]
    assert journal.commit(mem, "s4") == "clean"  # untracked non-notes don't make the store dirty


def test_files_staged_by_someone_else_are_not_committed(mem, monkeypatch):
    stop(monkeypatch, mem)
    (mem / "debug.log").write_text("log")
    git(mem, "add", "debug.log")
    (mem / "b.md").write_text(NOTE)
    assert journal.commit(mem, "x") == "committed"
    assert git(mem, "show", "--name-only", "--format=", "HEAD").split() == ["b.md"]
    assert "debug.log" not in git(mem, "ls-tree", "-r", "--name-only", "HEAD")


def test_empty_store_clears_a_recorded_failure(tmp_path):
    d = tmp_path / "mem"
    (d / ".cogscribe").mkdir(parents=True)
    (state_dir(d) / journal.ERROR_FILE).write_text("RuntimeError: old\n")
    assert journal.stop(d, "x") == "empty" and not (state_dir(d) / journal.ERROR_FILE).exists()


def test_identity_env_does_not_change_the_author(mem, monkeypatch):
    for k in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME"):
        monkeypatch.setenv(k, "owner")
    for k in ("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(k, "owner@example.com")
    stop(monkeypatch, mem)
    assert git(mem, "log", "--format=%an <%ae>|%cn <%ce>") == "cogscribe <cogscribe@localhost>|cogscribe <cogscribe@localhost>\n"


# --- the store lock cannot be taken: commit anyway, keep the failure visible --------------------------------

def test_cogscribe_path_that_is_a_file_still_commits_and_reports_on_stderr(mem, monkeypatch, capsys):
    git(mem, "init", "-q")
    (mem / ".cogscribe").write_text("not a dir")
    assert stop(monkeypatch, mem) == 0
    assert "cogscribe: journal" in git(mem, "log", "-1", "--format=%s")  # committed without the lock
    err = capsys.readouterr().err
    assert "StoreLockError" in err and "ran without the store lock (result: committed):" in err
    assert "cannot record the failure" in err  # ERROR_FILE lives under the same .cogscribe path


def test_unopenable_lock_file_still_commits_and_records_journal_error(mem, monkeypatch):
    (mem / ".cogscribe").mkdir()
    lock = state_dir(mem) / journal.STORE_LOCK
    lock.write_text("")
    lock.chmod(0o000)
    try:
        assert journal.stop(mem, "abcdef12") == "error"
    finally:
        lock.chmod(0o600)
    assert "cogscribe: journal abcdef12" in git(mem, "log", "-1", "--format=%s")
    recorded = (state_dir(mem) / journal.ERROR_FILE).read_text()
    assert "StoreLockError" in recorded and "ran without the store lock (result: committed):" in recorded


# --- a store inside another repository that ignores it is its own repository; one it tracks, or would, is refused --

IGNORED = "/*\n!/.gitignore\n"
TRACKABLE = {  # the outer repository holds, or could still take, a file of the store: (its .gitignore, force-add a note)
    "note in the outer index": (IGNORED, True), "files only": ("*.md\n", False),
    "contents": ("memory/*\n", False), "contents but notes": ("memory/*\n!memory/*.md\n", False),
}


def outer_repo(outer, ignore, *force_add):
    """A repository with one commit of its .gitignore; `force_add` paths are staged on top."""
    outer.mkdir(exist_ok=True)
    git(outer, "init", "-q")
    (outer / ".gitignore").write_text(ignore)
    git(outer, "add", ".gitignore")
    git(outer, *journal.GIT_CFG, "commit", "-q", "-m", "seed")
    if force_add:
        git(outer, "add", "-f", *map(str, force_add))


def outer_state(outer):
    return git(outer, "rev-parse", "HEAD"), git(outer, "ls-files", "-s"), git(outer, "status", "--porcelain")


def broken_check_ignore(tmp_path, monkeypatch):
    fake = tmp_path / "fakegit"
    fake.write_text('#!/bin/sh\ncase " $* " in *" check-ignore "*) echo "fatal: boom" >&2; exit 128;; esac\nexec git "$@"\n')
    fake.chmod(0o755)
    monkeypatch.setattr(journal, "GIT", str(fake))


@pytest.fixture
def inner(tmp_path):
    d = tmp_path / "outer" / "memory"
    d.mkdir(parents=True)
    (d / "a.md").write_text(NOTE)
    return d


def test_store_the_outer_repo_ignores_gets_its_own_journal(inner, monkeypatch, capsys):
    outer_repo(inner.parent, IGNORED)
    before = outer_state(inner.parent)
    assert stop(monkeypatch, inner) == 0
    assert (inner / ".git").is_dir()
    assert git(inner, "log", "--format=%s").splitlines() == ["cogscribe: journal abcdef12 (2 files)"]
    assert not (state_dir(inner) / journal.ERROR_FILE).exists() and git(inner, "remote") == ""
    assert hook_out(monkeypatch, capsys, inner) == ""
    assert outer_state(inner.parent) == before


@pytest.mark.parametrize("ignore, force", TRACKABLE.values(), ids=TRACKABLE)
def test_store_the_outer_repo_could_track_stays_nested(inner, monkeypatch, capsys, ignore, force):
    outer = inner.parent
    outer_repo(outer, ignore, *([inner / "a.md"] if force else []))
    before = outer_state(outer)
    assert stop(monkeypatch, inner) == 0
    assert not (inner / ".git").exists() and not (inner / ".gitignore").exists()
    assert hook_out(monkeypatch, capsys, inner) == f"cogscribe: journal is OFF - {inner.resolve()} is inside repo {outer.resolve()}\n"
    assert git(outer, "ls-files", "-s") == before[1] and git(outer, "rev-parse", "HEAD") == before[0]


def test_case_variant_path_of_a_store_in_the_outer_index_stays_nested(inner):
    outer, variant = inner.parent, inner.parent / "MEMORY"
    if not variant.exists():
        pytest.skip("case-sensitive filesystem")
    outer_repo(outer, IGNORED, inner / "a.md")
    assert journal.nested(variant) == outer.resolve()  # git matches its index by exact case
    assert journal.commit(variant, "x") == "nested" and not (inner / ".git").exists()


def test_failing_check_ignore_initializes_nothing_and_is_recorded(inner, tmp_path, monkeypatch, capsys):
    outer_repo(inner.parent, IGNORED)
    broken_check_ignore(tmp_path, monkeypatch)
    assert stop(monkeypatch, inner) == 0
    assert not (inner / ".git").exists() and not (inner / ".gitignore").exists()
    assert "RuntimeError: git check-ignore failed" in hook_out(monkeypatch, capsys, inner)
    assert "fatal: boom" in (state_dir(inner) / journal.ERROR_FILE).read_text()
    git(inner, "init", "-q")  # the store's own repository wins before check-ignore is asked
    assert journal.stop(inner, "x") == "committed"


def test_check_ignore_timeout_initializes_nothing_and_is_recorded(inner, monkeypatch):
    outer_repo(inner.parent, IGNORED)
    real = journal._git

    def slow(d, *a, **k):
        if a[0] == "check-ignore":
            raise subprocess.TimeoutExpired("git check-ignore", 10)
        return real(d, *a, **k)

    monkeypatch.setattr(journal, "_git", slow)
    assert journal.stop(inner, "x") == "error"
    assert not (inner / ".git").exists()
    assert "check-ignore" in (state_dir(inner) / journal.ERROR_FILE).read_text()


def test_damaged_own_repo_in_an_ignoring_outer_repo_is_not_initialized_over(inner):
    outer_repo(inner.parent, IGNORED)
    (inner / ".git").mkdir()  # no HEAD: git skips it and finds the outer repository
    (inner / ".git" / "config").write_text("")
    assert journal.stop(inner, "x") == "error"
    assert [p.name for p in (inner / ".git").iterdir()] == ["config"]
    assert str(inner.resolve() / ".git") in (state_dir(inner) / journal.ERROR_FILE).read_text()
