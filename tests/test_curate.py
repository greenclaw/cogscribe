"""Curator core: apply a change-set as a validated, committed edit. No LLM (change-sets fed directly)."""
import json
import subprocess
import time
from datetime import date
from pathlib import Path

import pytest
from test_journal import (
    IGNORED,
    TRACKABLE,
    broken_check_ignore,
    outer_repo,
    outer_state,
)

from cogscribe.cli import main
from cogscribe.core import _split_frontmatter
from cogscribe.curate import CurateError, apply, load_changeset


def _note(mem: Path, name, front_extra="", body="body"):
    mem.mkdir(parents=True, exist_ok=True)
    (mem / f"{name}.md").write_text(f"---\nname: {name}\ndescription: old desc\ntype: project\n{front_extra}---\n{body}\n")


def _meta(path: Path):
    return _split_frontmatter(path.read_text(), path)[0]


def test_add_creates_note(tmp_path):
    mem = tmp_path / "m"
    mem.mkdir()
    cs = {"changes": [{"op": "ADD", "name": "pnpm", "type": "feedback", "description": "use pnpm", "body": "always pnpm"}]}
    assert apply(mem, cs, now=date(2026, 7, 2)) is True
    meta = _meta(mem / "pnpm.md")
    assert meta["description"] == "use pnpm" and meta["type"] == "feedback"
    assert meta["updated"] == date(2026, 7, 2)
    assert "always pnpm" in (mem / "pnpm.md").read_text()


def test_update_preserves_untouched_frontmatter(tmp_path):
    mem = tmp_path / "m"
    _note(mem, "hosting", front_extra="originSessionId: abc-123\n")
    apply(mem, {"changes": [{"op": "UPDATE", "target": "hosting", "description": "now on Fly.io"}]}, now=date(2026, 7, 2))
    meta = _meta(mem / "hosting.md")
    assert meta["description"] == "now on Fly.io"
    assert meta["originSessionId"] == "abc-123"  # don't clobber untouched frontmatter (guardrail)
    assert meta["updated"] == date(2026, 7, 2)


def test_invalidate_marks_and_keeps_note(tmp_path):
    mem = tmp_path / "m"
    _note(mem, "old", body="the old truth")
    apply(mem, {"changes": [{"op": "INVALIDATE", "target": "old", "invalidated_by": "new"}]})
    assert (mem / "old.md").exists()  # invalidate-don't-delete
    meta = _meta(mem / "old.md")
    assert meta["invalidated_by"] == "new"
    assert "the old truth" in (mem / "old.md").read_text()


def test_noop_and_dry_run_write_nothing(tmp_path):
    mem = tmp_path / "m"
    _note(mem, "x")
    before = (mem / "x.md").read_text()
    assert apply(mem, {"changes": [{"op": "UPDATE", "target": "x", "description": "changed"}]}, dry_run=True) is False
    assert (mem / "x.md").read_text() == before
    assert not (mem / ".git").exists()  # a dry run neither writes nor initializes a repo
    assert apply(mem, {"changes": [{"op": "NOOP"}]}) is False
    assert (mem / "x.md").read_text() == before


def test_noop_apply_still_snapshots_for_the_index_edit(tmp_path, git_repo):
    # the skill edits MEMORY.md after apply, also when the change-set is all NOOP: that edit needs a snapshot to undo
    mem = tmp_path / "m"
    _note(mem, "x")
    (mem / "MEMORY.md").write_text("# idx\n- [x](x.md)\n")
    assert apply(mem, {"changes": [{"op": "NOOP"}]}) is False
    assert "MEMORY.md" in _git(mem, "ls-files") and _git(mem, "status", "--porcelain") == ""
    outer = git_repo(tmp_path / "outer")
    _note(outer / "memory", "y")
    with pytest.raises(CurateError, match="inside repo"):  # nested: no undo for the index edit either
        apply(outer / "memory", {"changes": [{"op": "NOOP"}]})


def test_add_existing_and_update_missing_fail_loud(tmp_path):
    mem = tmp_path / "m"
    _note(mem, "dup")
    with pytest.raises(CurateError):
        apply(mem, {"changes": [{"op": "ADD", "name": "dup", "description": "x"}]})
    with pytest.raises(CurateError):
        apply(mem, {"changes": [{"op": "UPDATE", "target": "ghost", "description": "x"}]})


def test_diff_is_shown_before_write(tmp_path):
    mem = tmp_path / "m"
    mem.mkdir()
    seen = []
    apply(mem, {"changes": [{"op": "ADD", "name": "a", "description": "hello world", "body": "b"}]},
          now=date(2026, 7, 2), show=seen.append)
    assert "hello world" in seen[0] and "revert" in seen[1]  # the diff, then the commit with its undo


def test_apply_commits_in_git_repo(tmp_path):
    mem = tmp_path / "m"
    mem.mkdir()
    subprocess.run(["git", "init", "-q", str(mem)], check=True)
    subprocess.run(["git", "-C", str(mem), "config", "user.email", "t@t"], check=True)
    subprocess.run(["git", "-C", str(mem), "config", "user.name", "t"], check=True)
    apply(mem, {"changes": [{"op": "ADD", "name": "a", "description": "d", "body": "b"}]})
    log = subprocess.run(["git", "-C", str(mem), "log", "--oneline"], capture_output=True, text=True).stdout
    assert "cogscribe" in log and (mem / "a.md").exists()


def test_path_escape_fails_loud(tmp_path):
    # change-sets are LLM output = untrusted input; names/targets must stay inside the memory dir
    mem = tmp_path / "m"
    mem.mkdir()
    (tmp_path / "outside").mkdir()
    with pytest.raises(CurateError):
        apply(mem, {"changes": [{"op": "ADD", "name": "../outside/evil", "description": "x"}]})
    with pytest.raises(CurateError):
        apply(mem, {"changes": [{"op": "UPDATE", "target": "../escape", "description": "x"}]})
    assert not (tmp_path / "outside" / "evil.md").exists()


def test_add_into_subdir_is_allowed(tmp_path):
    # legit: notes live in subdirs (learnings/) — recursive discovery supports them
    mem = tmp_path / "m"
    mem.mkdir()
    assert apply(mem, {"changes": [{"op": "ADD", "name": "learnings/tip", "description": "d", "body": "b"}]})
    assert (mem / "learnings" / "tip.md").exists()


def test_duplicate_target_fails_loud(tmp_path):
    # two ops on one note are both computed against the original text — last write would silently win
    mem = tmp_path / "m"
    _note(mem, "fact")
    with pytest.raises(CurateError):
        apply(mem, {"changes": [
            {"op": "UPDATE", "target": "fact", "description": "v2"},
            {"op": "INVALIDATE", "target": "fact", "invalidated_by": "newer"},
        ]})


def test_missing_required_field_raises_curate_error(tmp_path):
    mem = tmp_path / "m"
    mem.mkdir()
    with pytest.raises(CurateError) as ei:
        apply(mem, {"changes": [{"op": "ADD", "description": "no name"}]})
    assert "name" in str(ei.value)
    with pytest.raises(CurateError):
        apply(mem, {"changes": [{"op": "INVALIDATE", "target": "x"}]})  # no invalidated_by


def test_commit_does_not_sweep_prestaged_files(tmp_path, git_repo):
    mem = git_repo(tmp_path / "memory")  # the memory dir IS its own repo root
    (mem / "unrelated.txt").write_text("wip")
    subprocess.run(["git", "-C", str(mem), "add", "unrelated.txt"], check=True)  # user had this staged

    apply(mem, {"changes": [{"op": "ADD", "name": "note1", "description": "d", "body": "b"}]})

    shown = subprocess.run(["git", "-C", str(mem), "show", "--name-only", "--format=", "HEAD"],
                           capture_output=True, text=True).stdout
    assert "note1.md" in shown
    assert "unrelated.txt" not in shown  # cogscribe must not sweep the user's staged work
    status = subprocess.run(["git", "-C", str(mem), "status", "--short"], capture_output=True, text=True).stdout
    assert "unrelated.txt" in status  # still staged, untouched


def _git(mem, *args):
    # cogscribe's fixed identity: the test must not depend on the machine's git config (CI has no user.name)
    from cogscribe.journal import GIT_CFG, git_env

    return subprocess.run(["git", *GIT_CFG, "-C", str(mem), *args], capture_output=True, text=True, check=True,
                          env=git_env()).stdout


def test_cli_apply_from_stdin_without_terminal_writes_and_commits(tmp_path, monkeypatch, capsys):
    # agents run the CLI with the change-set on stdin and no TTY: no prompt, the change lands and is committed
    import io

    from cogscribe.cli import main

    mem = tmp_path / "m"
    mem.mkdir()
    cs = json.dumps({"changes": [{"op": "ADD", "name": "n", "description": "d", "body": "b"}]})
    monkeypatch.setattr("sys.stdin", io.StringIO(cs))
    assert main(["curate", "apply", "-", "--dir", str(mem)]) == 0
    assert (mem / "n.md").exists()
    out = capsys.readouterr().out
    assert "nothing applied" not in out and "applied" in out
    assert _git(mem, "log", "-1", "--format=%an <%ae>|%s") == "cogscribe <cogscribe@localhost>|cogscribe: curate (ADD)\n"
    assert _git(mem, "status", "--porcelain") == ""


def test_cli_dry_run_writes_nothing_and_commits_nothing(tmp_path, git_repo, capsys):
    from cogscribe.cli import main

    mem = git_repo(tmp_path / "m")
    cs = tmp_path / "cs.json"
    cs.write_text(json.dumps({"changes": [{"op": "ADD", "name": "n", "description": "dry desc", "body": "b"}]}))
    assert main(["curate", "apply", str(cs), "--dir", str(mem), "--dry-run"]) == 0
    assert not (mem / "n.md").exists()
    assert subprocess.run(["git", "-C", str(mem), "rev-parse", "-q", "--verify", "HEAD"]).returncode != 0
    out = capsys.readouterr().out
    assert "dry desc" in out and "nothing written" in out


def test_cli_yes_is_an_accepted_no_op(tmp_path):
    from cogscribe.cli import main

    mem = tmp_path / "m"
    mem.mkdir()
    cs = tmp_path / "cs.json"
    cs.write_text(json.dumps({"changes": [{"op": "ADD", "name": "n", "description": "d", "body": "b"}]}))
    assert main(["curate", "apply", str(cs), "--dir", str(mem), "--yes"]) == 0
    assert (mem / "n.md").exists()


def test_body_update_applies(tmp_path):
    mem = tmp_path / "m"
    _note(mem, "prose", body="hand-written text")
    assert apply(mem, {"changes": [{"op": "UPDATE", "target": "prose", "body": "rewritten text"}]}) is True
    text = (mem / "prose.md").read_text()
    assert "rewritten text" in text and "hand-written" not in text


def test_non_repo_store_gets_init_and_snapshot_before_write(tmp_path):
    mem = tmp_path / "m"
    _note(mem, "old", body="pre-existing")
    apply(mem, {"changes": [{"op": "ADD", "name": "new", "description": "d", "body": "b"}]})
    curate, snap = (_git(mem, "show", "--name-only", "--format=%an|%s", r) for r in ("HEAD", "HEAD~1"))
    assert curate.startswith("cogscribe|cogscribe: curate (ADD)") and "new.md" in curate and "old.md" not in curate
    assert snap.startswith("cogscribe|cogscribe: journal before curate") and "old.md" in snap and ".gitignore" in snap
    assert ".cogscribe/" in (mem / ".gitignore").read_text()


def test_nested_store_is_refused_and_nothing_written(tmp_path, git_repo, capsys):
    from cogscribe.cli import main

    outer = git_repo(tmp_path / "outer")
    mem = outer / "memory"
    _note(mem, "a")
    cs = tmp_path / "cs.json"
    cs.write_text(json.dumps({"changes": [{"op": "ADD", "name": "n", "description": "d", "body": "b"},
                                          {"op": "UPDATE", "target": "a", "description": "changed"}]}))
    assert main(["curate", "apply", str(cs), "--dir", str(mem)]) == 1
    assert "inside repo" in capsys.readouterr().err
    assert not (mem / "n.md").exists() and "old desc" in (mem / "a.md").read_text()
    assert not (mem / ".cogscribe").exists()  # refused before the store lock: nothing created
    assert subprocess.run(["git", "-C", str(outer), "rev-parse", "-q", "--verify", "HEAD"]).returncode != 0


def test_store_the_outer_repo_ignores_gets_its_commit(tmp_path):
    outer = tmp_path / "outer"
    mem = outer / "memory"
    _note(mem, "a")
    outer_repo(outer, IGNORED)
    before = outer_state(outer)
    assert apply(mem, {"changes": [{"op": "UPDATE", "target": "a", "description": "changed"}]}) is True
    assert _git(mem, "log", "--format=%s").splitlines() == ["cogscribe: curate (UPDATE)",
                                                            "cogscribe: journal before curate (2 files)"]
    assert outer_state(outer) == before


@pytest.mark.parametrize("ignore, force", TRACKABLE.values(), ids=TRACKABLE)
def test_store_the_outer_repo_could_track_is_refused(tmp_path, ignore, force):
    outer = tmp_path / "outer"
    mem = outer / "memory"
    _note(mem, "a")
    outer_repo(outer, ignore, *([mem / "a.md"] if force else []))
    before = outer_state(outer)
    with pytest.raises(CurateError, match="is inside repo"):
        apply(mem, {"changes": [{"op": "UPDATE", "target": "a", "description": "changed"}]})
    assert [p.name for p in mem.iterdir()] == ["a.md"] and "old desc" in (mem / "a.md").read_text()
    assert outer_state(outer) == before


def test_nested_refusal_names_the_three_ways_out(tmp_path, git_repo):
    outer = git_repo(tmp_path / "outer")
    _note(outer / "memory", "a")
    with pytest.raises(CurateError) as e:
        apply(outer / "memory", {"changes": [{"op": "NOOP"}]})
    assert str(e.value).endswith("(make the store its own repo, ignore it in the outer repo, or move it out)")


def test_failing_check_ignore_refuses_with_nothing_written(tmp_path, monkeypatch):
    outer = tmp_path / "outer"
    mem = outer / "memory"
    _note(mem, "a")
    outer_repo(outer, IGNORED)
    broken_check_ignore(tmp_path, monkeypatch)
    with pytest.raises(CurateError, match="nothing written: git check-ignore failed .*fatal: boom"):
        apply(mem, {"changes": [{"op": "UPDATE", "target": "a", "description": "changed"}]})
    assert [p.name for p in mem.iterdir()] == ["a.md"] and "old desc" in (mem / "a.md").read_text()


def test_uncommitted_target_edit_is_snapshotted_and_survives_revert(tmp_path):
    mem = tmp_path / "m"
    _note(mem, "fact", body="v1")
    apply(mem, {"changes": [{"op": "ADD", "name": "seed", "description": "d", "body": "b"}]})  # repo + snapshot
    p = mem / "fact.md"
    p.write_text(p.read_text().replace("v1", "session edit"))  # uncommitted session edit of the target
    apply(mem, {"changes": [{"op": "UPDATE", "target": "fact", "description": "curated"}]})
    assert _git(mem, "log", "-2", "--format=%s") == "cogscribe: curate (UPDATE)\ncogscribe: journal before curate (1 files)\n"
    _git(mem, "revert", "--no-edit", "HEAD")
    assert "session edit" in p.read_text() and "curated" not in p.read_text()


def test_failed_commit_rolls_back(tmp_path, monkeypatch):
    from cogscribe import curate

    mem = tmp_path / "m"
    _note(mem, "a")
    before = (mem / "a.md").read_text()

    def boom(*a, **k):
        raise subprocess.CalledProcessError(1, ["git", "commit"], stderr="disk full")

    monkeypatch.setattr(curate, "_commit", boom)
    with pytest.raises(CurateError, match="rolled back"):
        apply(mem, {"changes": [{"op": "ADD", "name": "n", "description": "d", "body": "b"},
                                {"op": "UPDATE", "target": "a", "description": "changed"}]})
    assert not (mem / "n.md").exists() and (mem / "a.md").read_text() == before


def test_journal_committing_the_write_first_is_not_rolled_back(tmp_path, monkeypatch):
    # a Stop journal landing between our write and our commit: HEAD holds the change, the tree must not go behind it
    from cogscribe import curate, journal

    mem = tmp_path / "m"
    _note(mem, "a")

    def journal_wins(d, rel, cs):
        journal._git(d, "add", "-A", "--", *rel)
        journal._git(d, "commit", "-q", "-m", "cogscribe: journal race", "--", *rel)
        raise subprocess.CalledProcessError(1, ["git", "commit"], stderr="nothing to commit")

    monkeypatch.setattr(curate, "_commit", journal_wins)
    assert apply(mem, {"changes": [{"op": "ADD", "name": "n", "description": "d", "body": "raced"},
                                   {"op": "UPDATE", "target": "a", "description": "changed"}]}) is True
    assert "raced" in (mem / "n.md").read_text() and "changed" in (mem / "a.md").read_text()
    assert _git(mem, "status", "--porcelain") == ""


def test_stale_index_lock_is_removed_fresh_one_refuses(tmp_path, monkeypatch):
    import os
    import time

    from cogscribe import curate

    monkeypatch.setattr(curate, "LOCK_WAIT_S", 0.2)
    mem = tmp_path / "m"
    _note(mem, "a")
    apply(mem, {"changes": [{"op": "ADD", "name": "seed", "description": "d", "body": "b"}]})
    lock = mem / ".git" / "index.lock"
    lock.write_text("")
    with pytest.raises(CurateError, match="index.lock"):  # held by a live git: refuse, write nothing
        apply(mem, {"changes": [{"op": "ADD", "name": "n", "description": "d", "body": "b"}]})
    assert not (mem / "n.md").exists()
    old = time.time() - 3600
    os.utime(lock, (old, old))  # a git killed mid-commit: removed, apply goes through
    assert apply(mem, {"changes": [{"op": "ADD", "name": "n", "description": "d", "body": "b"}]}) is True
    assert not lock.exists()


def test_symlinked_note_outside_store_is_refused_before_any_git(tmp_path):
    mem = tmp_path / "m"
    mem.mkdir()
    outside = tmp_path / "outside.md"
    outside.write_text("---\nname: ext\ndescription: old desc\ntype: project\n---\nbody\n")
    (mem / "ext.md").symlink_to(outside)
    with pytest.raises(CurateError, match="outside the memory dir"):
        apply(mem, {"changes": [{"op": "UPDATE", "target": "ext", "description": "changed"}]})
    assert "old desc" in outside.read_text() and not (mem / ".git").exists()


def test_failed_write_mid_batch_rolls_back_earlier_writes(tmp_path):
    mem = tmp_path / "m"
    _note(mem, "fact")
    cs = {"changes": [{"op": "ADD", "name": "a", "description": "d", "body": "b"},
                      {"op": "ADD", "name": "fact.md/x", "description": "d", "body": "b"}]}  # parent is a file
    with pytest.raises(CurateError, match="rolled back"):
        apply(mem, cs)
    assert not (mem / "a.md").exists() and _git(mem, "status", "--porcelain") == ""


def test_unrestorable_file_is_named(tmp_path, monkeypatch):
    from cogscribe import curate

    mem = tmp_path / "m"
    _note(mem, "a")

    def boom(d, rel, cs):
        mem.chmod(0o555)  # the new note can no longer be removed
        raise subprocess.CalledProcessError(1, ["git", "commit"], stderr="disk full")

    monkeypatch.setattr(curate, "_commit", boom)
    try:
        with pytest.raises(CurateError, match="n.md could not be restored"):
            apply(mem, {"changes": [{"op": "ADD", "name": "n", "description": "d", "body": "b"},
                                    {"op": "UPDATE", "target": "a", "description": "changed"}]})
        assert "old desc" in (mem / "a.md").read_text()  # the other file was still restored
    finally:
        mem.chmod(0o755)


def test_unwritable_single_note_is_not_reported_applied(tmp_path, capsys):
    # the write fails and leaves the note as in HEAD: that is a failure, not "HEAD already holds the change"
    from cogscribe.cli import main

    mem = tmp_path / "m"
    _note(mem, "a")
    (mem / "a.md").chmod(0o444)
    cs = tmp_path / "cs.json"
    cs.write_text(json.dumps({"changes": [{"op": "UPDATE", "target": "a", "description": "changed"}]}))
    try:
        assert main(["curate", "apply", str(cs), "--dir", str(mem)]) == 1
    finally:
        (mem / "a.md").chmod(0o644)
    assert "rolled back" in capsys.readouterr().err
    assert "old desc" in (mem / "a.md").read_text()
    assert "cogscribe: curate" not in _git(mem, "log", "--format=%s")


def test_restore_handles_a_write_cut_inside_a_multibyte_char(tmp_path, monkeypatch):
    from cogscribe import curate

    mem = tmp_path / "m"
    _note(mem, "a", body="заметка")
    _note(mem, "b")
    before = {n: (mem / f"{n}.md").read_text() for n in ("a", "b")}

    def cut(d, rel, cs):
        (mem / "a.md").write_bytes("---\nname: a\n---\nза".encode()[:-1])  # half of a Cyrillic char
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(curate, "_commit", cut)
    with pytest.raises(CurateError, match="rolled back"):
        apply(mem, {"changes": [{"op": "UPDATE", "target": "a", "description": "x"},
                                {"op": "UPDATE", "target": "b", "description": "y"}]})
    assert {n: (mem / f"{n}.md").read_text() for n in ("a", "b")} == before


def test_unwritable_crlf_note_rolls_back_intact(tmp_path, capsys):
    from cogscribe.cli import main

    mem = tmp_path / "m"
    mem.mkdir()
    p = mem / "a.md"
    raw = b"---\r\nname: a\r\ndescription: old desc\r\ntype: project\r\n---\r\nbody\r\n"
    p.write_bytes(raw)
    p.chmod(0o444)
    cs = tmp_path / "cs.json"
    cs.write_text(json.dumps({"changes": [{"op": "UPDATE", "target": "a", "description": "changed"}]}))
    try:
        assert main(["curate", "apply", str(cs), "--dir", str(mem)]) == 1
    finally:
        p.chmod(0o644)
    err = capsys.readouterr().err
    assert "rolled back" in err and "could not be restored" not in err
    assert p.read_bytes() == raw


def test_rollback_waits_for_a_journal_holding_the_lock(tmp_path, monkeypatch):
    # a Stop journal holds index.lock and commits our write a moment after our own commit failed. Like real git it
    # moves HEAD first and releases the lock last (rename index.lock -> index), so once the lock is gone HEAD is final
    import os
    import threading

    from cogscribe import curate, journal

    mem = tmp_path / "m"
    _note(mem, "a")
    lock, index, alt = mem / ".git" / "index.lock", mem / ".git" / "index", tmp_path / "alt-index"
    env = {**journal.git_env(), "GIT_INDEX_FILE": str(alt)}  # git_env drops GIT_INDEX_FILE: set it after

    def git(*args):
        subprocess.run(["git", *journal.GIT_CFG, "-C", str(mem), *args], env=env, check=True, capture_output=True)

    def journal_late(d, rel, cs):
        lock.write_text("")  # the journal took the lock before our add

        def land():
            git("read-tree", "HEAD")
            git("add", "-A", "--", *rel)
            git("commit", "-q", "-m", "cogscribe: journal race", "--", *rel)  # HEAD moves while the lock is held
            os.replace(alt, lock)
            os.replace(lock, index)  # release, as git does

        t = threading.Timer(0.2, land)
        t.start()
        monkeypatch.setattr(curate, "_landing", t, raising=False)
        raise subprocess.CalledProcessError(128, ["git", "add"], stderr="index.lock: File exists")

    monkeypatch.setattr(curate, "_commit", journal_late)
    assert apply(mem, {"changes": [{"op": "UPDATE", "target": "a", "description": "changed"}]}) is True
    curate._landing.join()
    assert "changed" in (mem / "a.md").read_text() and _git(mem, "status", "--porcelain") == ""


# --- one store lock for cogscribe's git writers (journal commit vs curate apply) -------------------------------

def test_journal_started_during_apply_waits_for_it(tmp_path, monkeypatch):
    import threading

    from cogscribe import curate, journal

    mem = tmp_path / "m"
    _note(mem, "a")
    _note(mem, "b")
    apply(mem, {"changes": [{"op": "NOOP"}]})  # repo + snapshot
    res, real_commit = {}, curate._commit

    def commit_with_journal_racing(d, rel, cs):
        (mem / "b.md").write_text((mem / "b.md").read_text() + "session edit\n")  # something for the journal
        t = threading.Thread(target=lambda: res.setdefault("j", journal.commit(mem, "racer")))
        t.start()
        t.join(0.5)
        res["blocked"] = t.is_alive()  # the journal must wait on the store lock, not interleave
        res["t"] = t
        real_commit(d, rel, cs)

    monkeypatch.setattr(curate, "_commit", commit_with_journal_racing)
    assert apply(mem, {"changes": [{"op": "UPDATE", "target": "a", "description": "curated"}]}) is True
    res["t"].join()
    assert res["blocked"] and res["j"] == "committed"
    assert _git(mem, "log", "-2", "--format=%s") == "cogscribe: journal racer (1 files)\ncogscribe: curate (UPDATE)\n"
    assert _git(mem, "status", "--porcelain") == ""  # HEAD and tree agree


def test_apply_started_during_a_journal_commit_waits_for_it(tmp_path, monkeypatch):
    import threading

    from cogscribe import journal

    mem = tmp_path / "m"
    _note(mem, "a")
    _note(mem, "b")
    apply(mem, {"changes": [{"op": "NOOP"}]})
    (mem / "b.md").write_text((mem / "b.md").read_text() + "session edit\n")
    in_journal, real_git, res = threading.Event(), journal._git, {}

    def slow_git(d, *args, **kw):  # the journal pauses between its add and its commit (index.lock is free there)
        out = real_git(d, *args, **kw)
        if threading.current_thread().name == "journal" and args[:1] == ("add",):
            in_journal.set()
            time.sleep(0.5)
        return out

    monkeypatch.setattr(journal, "_git", slow_git)
    t = threading.Thread(target=lambda: res.setdefault("j", journal.commit(mem, "first")), name="journal")
    t.start()
    assert in_journal.wait(5)
    assert apply(mem, {"changes": [{"op": "UPDATE", "target": "a", "description": "curated"}]}) is True
    t.join()
    assert res["j"] == "committed"
    assert _git(mem, "log", "-2", "--format=%s") == "cogscribe: curate (UPDATE)\ncogscribe: journal first (1 files)\n"
    assert _git(mem, "status", "--porcelain") == ""


def test_store_lock_held_too_long_refuses_apply_and_busies_the_journal(tmp_path, monkeypatch):
    from cogscribe import curate, journal

    monkeypatch.setattr(curate, "STORE_LOCK_WAIT_S", 0.2)
    monkeypatch.setattr(journal, "JOURNAL_LOCK_WAIT_S", 0.2)
    mem = tmp_path / "m"
    _note(mem, "a")
    with journal.store_lock(mem, 0) as held:
        assert held
        with pytest.raises(CurateError, match="git.lock"):
            apply(mem, {"changes": [{"op": "ADD", "name": "n", "description": "d", "body": "b"}]})
        assert journal.commit(mem, "x") == "busy"
    assert not (mem / "n.md").exists() and not (mem / ".git").exists()


@pytest.mark.parametrize("how", ["readonly-store", "cogscribe-is-a-file"])
def test_unlockable_store_is_a_clean_error(tmp_path, capsys, how):
    from cogscribe.cli import main

    mem = tmp_path / "m"
    _note(mem, "a")
    if how == "cogscribe-is-a-file":
        (mem / ".cogscribe").write_text("not a dir")
    else:
        mem.chmod(0o555)
    cs = tmp_path / "cs.json"
    cs.write_text(json.dumps({"changes": [{"op": "UPDATE", "target": "a", "description": "changed"}]}))
    try:
        assert main(["curate", "apply", str(cs), "--dir", str(mem)]) == 1
    finally:
        mem.chmod(0o755)
    err = capsys.readouterr().err
    assert "cannot take the store lock" in err and "nothing written" in err
    assert "old desc" in (mem / "a.md").read_text() and not (mem / ".git").exists()


def test_load_changeset(tmp_path):
    f = tmp_path / "cs.json"
    f.write_text(json.dumps({"changes": [{"op": "NOOP"}]}))
    assert load_changeset(str(f))["changes"][0]["op"] == "NOOP"
    bad = tmp_path / "bad.json"
    bad.write_text("[]")  # not an object with a 'changes' list
    with pytest.raises(CurateError):
        load_changeset(str(bad))


# --- retires (SWEEP-2) ----------------------------------------------------------------------------

def test_add_with_retires_writes_it(tmp_path):
    mem = tmp_path / "m"
    mem.mkdir()
    ids = ["build-01.example.internal", "10.20.30.40"]
    cs = {"changes": [{"op": "ADD", "name": "host-off", "description": "old build host decommissioned",
                       "body": "gone", "retires": ids}]}
    assert apply(mem, cs)
    assert _meta(mem / "host-off.md")["retires"] == ids


@pytest.mark.parametrize("bad", ["aws", ["ab"], [1234], None])
def test_bad_retires_is_rejected(tmp_path, bad):
    mem = tmp_path / "m"
    _note(mem, "host-off")
    for ch in ({"op": "ADD", "name": "new", "description": "d", "body": "b", "retires": bad}, {"op": "UPDATE", "target": "host-off", "retires": bad}):
        with pytest.raises(CurateError, match="retires"):
            apply(mem, {"changes": [ch]})


def test_update_replaces_retires_where_it_lives(tmp_path):
    mem = tmp_path / "m"
    _note(mem, "top", front_extra="retires: [old-host.internal]\n")
    _note(mem, "nested", front_extra="metadata:\n  retires: [old-host.internal]\n")
    _note(mem, "none")
    new = ["new-id.internal"]
    cs = {"changes": [{"op": "UPDATE", "target": t, "retires": new} for t in ("top", "nested", "none")]}
    apply(mem, cs)
    assert _meta(mem / "top.md")["retires"] == new
    nested = _meta(mem / "nested.md")
    assert "retires" not in nested and nested["metadata"]["retires"] == new
    assert _meta(mem / "none.md")["retires"] == new


def test_curate_commit_uses_cogscribe_identity_and_runs_no_hooks(tmp_path, monkeypatch):
    mem = tmp_path / "m"
    _note(mem, "a")
    subprocess.run(["git", "init", "-q", str(mem)], check=True)
    hooks = tmp_path / "hooks"
    hooks.mkdir()
    for h in ("pre-commit", "commit-msg"):
        (hooks / h).write_text("#!/bin/sh\nexit 1\n")
        (hooks / h).chmod(0o755)
    subprocess.run(["git", "-C", str(mem), "config", "core.hooksPath", str(hooks)], check=True)
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "owner@example.com")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "owner@example.com")
    apply(mem, {"changes": [{"op": "ADD", "name": "b", "description": "d", "body": "x"}]})
    log = subprocess.run(["git", "-C", str(mem), "log", "--format=%an <%ae>|%ce|%s"], capture_output=True,
                         text=True, check=True).stdout
    assert log == ("cogscribe <cogscribe@localhost>|cogscribe@localhost|cogscribe: curate (ADD)\n"
                   "cogscribe <cogscribe@localhost>|cogscribe@localhost|cogscribe: journal before curate (2 files)\n")


@pytest.mark.parametrize("op", ["ADD", "UPDATE", "INVALIDATE"])
def test_changeset_carrying_a_key_fails_whole(tmp_path, op):
    mem = tmp_path / "m"
    _note(mem, "a")
    key = "AKIA" + "EXAMPLE0" * 2
    ch = {"ADD": {"op": op, "name": "b", "description": "d", "body": f"aws key {key}"},
          "UPDATE": {"op": op, "target": "a", "body": f"aws key {key}"},
          "INVALIDATE": {"op": op, "target": "a", "invalidated_by": key}}[op]
    cs = {"changes": [{"op": "ADD", "name": "ok", "description": "d", "body": "fine"}, ch]}
    with pytest.raises(CurateError, match="aws access key id") as e:
        apply(mem, cs)
    assert key not in str(e.value) and not (mem / "ok.md").exists()


# --- SWEEP-4: fix-links -------------------------------------------------------------------------

def _links_store(tmp_path):
    mem = tmp_path / "m"
    mem.mkdir()
    (mem / "foo_bar.md").write_text("---\nname: other-name\ndescription: d\ntype: project\n---\nb\n")
    (mem / "x_y.md").write_text("---\nname: x_y\ndescription: d\ntype: project\n---\nb\n")
    (mem / "x-y-2.md").write_text("---\nname: X Y\ndescription: d\ntype: project\n---\nb\n")
    front = "---\nname: hub\ndescription: 'links [[foo-bar]] in the description stay'\ntype: project\n---\n"
    body = "a [[foo-bar|the foo]] b [[x-y]] c [[nowhere]] d `[[foo-bar]]`\r\nagain [[Foo Bar#sec]]\n"
    (mem / "hub.md").write_bytes((front + body).encode())
    return mem, front


def test_fix_links_rewrites_only_unambiguous_near_misses(tmp_path, capsys):
    mem, front = _links_store(tmp_path)
    _git(mem, "init", "-q")
    assert main(["curate", "fix-links", "--dir", str(mem)]) == 0
    out = capsys.readouterr().out
    assert "fixed 2 link(s) in 1 note(s); left 1 ambiguous, 1 unmatched" in out
    raw = (mem / "hub.md").read_bytes().decode()
    assert raw == front + ("a [[foo_bar|the foo]] b [[x-y]] c [[nowhere]] d `[[foo-bar]]`\r\n"
                           "again [[foo_bar#sec]]\n")  # alias + section kept, CRLF and frontmatter bytes intact
    log = _git(mem, "log", "--format=%s", "-2").splitlines()
    assert log[0] == "cogscribe: fix-links (2 links in 1 notes)" and log[1].startswith("cogscribe: journal before curate")
    assert _git(mem, "show", "--name-only", "--format=", "HEAD").split() == ["hub.md"]
    assert main(["curate", "fix-links", "--dir", str(mem)]) == 0  # idempotent: nothing left to fix
    assert "fixed 0 link(s)" in capsys.readouterr().out


def test_fix_links_dry_run_writes_nothing(tmp_path, capsys):
    mem, _ = _links_store(tmp_path)
    before = (mem / "hub.md").read_bytes()
    assert main(["curate", "fix-links", "--dir", str(mem), "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "+a [[foo_bar|the foo]]" in out and "dry run: nothing written" in out
    assert (mem / "hub.md").read_bytes() == before and not (mem / ".git").exists()


def test_fix_links_skips_invalidated_notes_and_targets(tmp_path):
    from cogscribe.curate import fix_links

    mem = tmp_path / "m"
    mem.mkdir()
    (mem / "old_one.md").write_text("---\nname: old_one\ndescription: d\ntype: project\ninvalidated_by: n\n---\nb\n")
    (mem / "gone.md").write_text("---\nname: gone\ndescription: d\ntype: project\ninvalidated_by: n\n---\n[[old-one]]\n")
    (mem / "live.md").write_text("---\nname: live\ndescription: d\ntype: project\n---\n[[old-one]]\n")
    assert fix_links(mem, dry_run=True, show=lambda s: None) == {"fixed": 0, "notes": 0, "ambiguous": 0,
                                                                  "unmatched": 1, "skipped": []}


def test_fix_links_skips_and_names_an_unparsable_note_and_fixes_the_rest(tmp_path, capsys):
    mem, _ = _links_store(tmp_path)
    (mem / "bad.md").write_text("---\nname: bad\ndescription: lists are [{uuid: data}] x\n---\n[[foo-bar]]\n")
    assert main(["curate", "fix-links", "--dir", str(mem), "--dry-run"]) == 0
    res = capsys.readouterr()
    assert "fixed 2 link(s) in 1 note(s)" in res.out and "skipped, not parsed: bad.md" in res.err


def test_fix_links_keeps_code_text_in_a_section(tmp_path):
    from cogscribe.curate import fix_links

    mem, _ = _links_store(tmp_path)
    (mem / "sec.md").write_text("---\nname: sec\ndescription: d\ntype: project\n---\n[[foo-bar#The `curate` command]]\n")
    _git(mem, "init", "-q")
    fix_links(mem, show=lambda s: None)
    assert (mem / "sec.md").read_text().endswith("[[foo_bar#The `curate` command]]\n")


def test_fix_links_survives_bad_dates_bytes_and_keeps_unparsed_names_and_invalidation(tmp_path, capsys):
    mem, _ = _links_store(tmp_path)
    (mem / "date.md").write_text("---\nname: date\ndescription: d\nupdated: 2026-02-30\n---\nb\n")
    (mem / "bytes.md").write_bytes(b"---\nname: zap-zop\n---\n\xff\xfe\n")  # non-UTF-8, name != stem
    (mem / "zap_zop.md").write_text("---\nname: zap_zop\ndescription: d\ntype: project\n---\nb\n")
    # invalidated, non-UTF-8, stem loosely matching [[dead-one]]: counted live, the link would be rewritten to it
    (mem / "dead_one.md").write_bytes(b"---\nname: rip-note\ninvalidated_by: n\n---\n\xff\n")
    # an unparsable note named like the link: [[baz-qux]] resolves to it, never rewritten to baz_qux
    (mem / "other.md").write_text("---\nname: baz-qux\ndescription: a: b\n---\nb\n")
    (mem / "baz_qux.md").write_text("---\nname: baz_qux\ndescription: d\ntype: project\n---\nb\n")
    # an unparsable invalidated note is no rewrite target
    (mem / "gone_note.md").write_text("---\nname: gone_note\ndescription: a: b\ninvalidated_by: n\n---\nb\n")
    (mem / "links.md").write_text("---\nname: links\ndescription: d\ntype: project\n---\n[[baz-qux]] [[gone-note]] [[zap-zop]] [[dead-one]]\n")
    assert main(["curate", "fix-links", "--dir", str(mem), "--dry-run"]) == 0
    res = capsys.readouterr()
    assert "fixed 2 link(s) in 1 note(s); left 1 ambiguous, 3 unmatched" in res.out  # hub's own links only
    assert all(f"skipped, not parsed: {f}" in res.err for f in ("date.md", "bytes.md", "other.md", "gone_note.md"))
    assert "+[[baz" not in res.out and "zap_zop]]" not in res.out and "dead_one" not in res.out


# --- REF-1: bare #N references ----------------------------------------------------------------------------

def test_add_with_a_bare_ref_fails_and_writes_nothing(tmp_path):
    mem = tmp_path / "m"
    mem.mkdir()
    cs = {"changes": [{"op": "ADD", "name": "fix", "type": "project", "description": "d", "body": "fixed in #7"}]}
    with pytest.raises(CurateError, match=r"^ADD fix: fix\.md: bare #N reference\(s\) #7; write t:#N"):
        apply(mem, cs)
    assert list(mem.iterdir()) == []


def test_update_keeping_an_old_bare_ref_passes_adding_one_fails(tmp_path):
    mem = tmp_path / "m"
    _note(mem, "fix", body="fixed in PR #3")
    assert apply(mem, {"changes": [{"op": "UPDATE", "target": "fix", "description": "new desc"}]}) is True
    before = (mem / "fix.md").read_text()
    with pytest.raises(CurateError, match=r"UPDATE fix: fix\.md: bare #N reference\(s\) #4;"):
        apply(mem, {"changes": [{"op": "UPDATE", "target": "fix", "body": "fixed in PR #3 and PR #4"}]})
    assert (mem / "fix.md").read_text() == before


def test_fix_links_to_a_stem_with_a_space_creates_no_bare_ref(tmp_path):
    from cogscribe.curate import fix_links
    mem = tmp_path / "m"
    _note(mem, "Stem Name")
    _note(mem, "x", body="see [[stem-name#2]]")
    assert fix_links(mem, dry_run=True, show=lambda s: None)["fixed"] == 1  # raised CurateError if the rewrite counted as a new #2


def test_invalidate_with_a_bare_ref_fails_a_slug_passes(tmp_path):
    mem = tmp_path / "m"
    _note(mem, "old")
    with pytest.raises(CurateError, match=r"INVALIDATE old: old\.md: bare #N reference\(s\) #3;"):
        apply(mem, {"changes": [{"op": "INVALIDATE", "target": "old", "invalidated_by": "superseded by PR #3"}]})
    assert "invalidated_by" not in (mem / "old.md").read_text()
    assert apply(mem, {"changes": [{"op": "INVALIDATE", "target": "old", "invalidated_by": "new-note"}]}) is True


def test_invalidate_with_a_long_wrapped_reason_still_fails(tmp_path):
    mem = tmp_path / "m"
    _note(mem, "old")
    why = "superseded by the consolidation of the pool notes after the long review that happened in PR #3"
    with pytest.raises(CurateError, match=r"bare #N reference\(s\) #3;"):
        apply(mem, {"changes": [{"op": "INVALIDATE", "target": "old", "invalidated_by": why}]})


# --- ADD-1: description and body are required -------------------------------------------------------------

_ABSENT = object()
_GOOD = {"op": "ADD", "name": "good", "description": "d", "body": "b"}
_BAD = [(op, f, v) for op in ("ADD", "UPDATE") for f in ("description", "body")
        for v in (_ABSENT, "", " \n\t", "\u200b\ufeff", None, 42, ["x"])
        if not (op == "UPDATE" and v is _ABSENT)]  # absent on UPDATE: see the untouched test below


@pytest.mark.parametrize("op,field,value", _BAD)
def test_blank_or_non_string_text_refuses_the_whole_changeset(tmp_path, capsys, op, field, value):
    mem = tmp_path / "m"
    _note(mem, "a")
    _git(mem, "init", "-q")  # no commit yet: a refusal must not snapshot either
    before = (mem / "a.md").read_bytes()
    bad = {"op": "ADD", "name": "bad", "description": "d", "body": "b"} if op == "ADD" else {"op": "UPDATE", "target": "a"}
    if value is _ABSENT:
        del bad[field]
    else:
        bad[field] = value
    cs = tmp_path / "cs.json"
    cs.write_text(json.dumps({"changes": [_GOOD, bad]}))
    assert main(["curate", "apply", str(cs), "--dir", str(mem)]) == 1
    err = capsys.readouterr().err
    assert f"{op} {'bad' if op == 'ADD' else 'a'}:" in err and f"'{field}'" in err
    assert sorted(p.name for p in mem.iterdir()) == [".git", "a.md"] and (mem / "a.md").read_bytes() == before
    assert subprocess.run(["git", "-C", str(mem), "rev-list", "--all"], capture_output=True, text=True).stdout == ""


@pytest.mark.parametrize("change", [{"description": "new"}, {"body": "new"}, {"type": "feedback"}])
def test_update_leaves_an_omitted_description_or_body_untouched(tmp_path, change):
    mem = tmp_path / "m"
    _note(mem, "a")
    assert apply(mem, {"changes": [{"op": "UPDATE", "target": "a", **change}]}) is True
    meta, body = _split_frontmatter((mem / "a.md").read_text(), mem / "a.md")
    assert meta["description"] == change.get("description", "old desc")
    assert body.strip() == change.get("body", "body")


@pytest.mark.parametrize("name", ["", "  ", "\u200b", "learnings/", "learnings/ "])
def test_add_with_a_blank_name_writes_nothing(tmp_path, name):
    mem = tmp_path / "m"
    mem.mkdir()
    with pytest.raises(CurateError, match="'name'"):
        apply(mem, {"changes": [{**_GOOD, "name": name}]})
    assert list(mem.iterdir()) == []


@pytest.mark.parametrize("extra", [{"body": ""}, {"retires": "x"}, {}])  # field, retires and secret errors
def test_error_does_not_echo_a_key_shaped_or_multiline_name(tmp_path, extra):
    mem = tmp_path / "m"
    mem.mkdir()
    key = "AKIA" + "EXAMPLE0" * 2
    for name, leak in ((key, key), ("a\nforged line", "\n")):
        ch = {**_GOOD, "name": name, **(extra or {"body": f"key {key}"})}
        with pytest.raises(CurateError) as e:
            apply(mem, {"changes": [ch]})
        assert leak not in str(e.value)


@pytest.mark.parametrize("change", [{"body": ""}, {"retires": "x"}, {"body": "fixed in #7"}])
def test_update_error_names_the_target_not_a_stray_name(tmp_path, change):
    mem = tmp_path / "m"
    _note(mem, "a")
    with pytest.raises(CurateError, match=r"^UPDATE a: "):
        apply(mem, {"changes": [{"op": "UPDATE", "target": "a", "name": "new-slug", **change}]})


_KEY = "AKIA" + "EXAMPLE0" * 2


@pytest.mark.parametrize("change", [{"op": "x\n" + _KEY}, {"retires": "x\n" + _KEY}, {"retires": ["a\n" + _KEY, 1]},
                                    {"retires": {"k": ["\t" + _KEY]}}, {"retires": "y" * 45 + " " + _KEY}])
def test_error_does_not_echo_a_key_from_a_repr_value(tmp_path, change):
    mem = tmp_path / "m"
    mem.mkdir()
    with pytest.raises(CurateError) as e:
        apply(mem, {"changes": [{**_GOOD, **change}]})
    assert "AKIA" not in str(e.value)


@pytest.mark.parametrize("change", [{**_GOOD, "name": ["x\n" + _KEY]}, {**_GOOD, "name": {"k": "x\n" + _KEY}},
                                    {"op": "UPDATE", "target": ["x\n" + _KEY], "body": "b"},
                                    {"op": "INVALIDATE", "target": ["x\n" + _KEY], "invalidated_by": "n"}])
def test_non_string_name_or_target_is_refused_by_type_not_echoed(tmp_path, change):
    mem = tmp_path / "m"
    _note(mem, "a")
    with pytest.raises(CurateError, match="string, got (list|dict)") as e:
        apply(mem, {"changes": [change]})
    assert "AKIA" not in str(e.value)


_PEM = "word " * 12 + "-----BEGIN RSA " + "PRIVATE KEY-----"  # long enough for YAML to wrap inside the header
_HIDDEN = ["x\t" + _KEY, "x\n" + _KEY, "x\x07\n" + _KEY, "x\x07" + _KEY, _PEM]


@pytest.mark.parametrize("value", _HIDDEN)
@pytest.mark.parametrize("change", [
    {**_GOOD, "name": "bad", "description": None}, {**_GOOD, "name": "bad", "type": None},
    {**_GOOD, "name": "bad", "retires": [None]}, {**_GOOD, "name": "bad", "body": None},
    {"op": "UPDATE", "target": "a", "description": None}, {"op": "UPDATE", "target": "a", "importance": None},
    {"op": "INVALIDATE", "target": "a", "invalidated_by": None}])
def test_apply_refuses_a_key_that_yaml_escapes_or_wraps(tmp_path, capsys, change, value):
    mem = tmp_path / "m"
    _note(mem, "a")
    before = (mem / "a.md").read_bytes()
    change = {k: value if v is None else [value] if v == [None] else v for k, v in change.items()}
    cs = tmp_path / "cs.json"
    cs.write_text(json.dumps({"changes": [_GOOD, change]}))
    assert main(["curate", "apply", str(cs), "--dir", str(mem)]) == 1
    res = capsys.readouterr()
    assert "holds what looks like a secret" in res.err and "AKIA" not in res.out + res.err
    assert [p.name for p in mem.iterdir()] == ["a.md"] and (mem / "a.md").read_bytes() == before


@pytest.mark.parametrize("esc", ["\\U00110000", "\\UFFFFFFFF"])  # chr() ValueError, OverflowError inside yaml.scan
def test_add_whose_body_starts_with_an_out_of_range_yaml_escape_is_written(tmp_path, capsys, esc):
    mem = tmp_path / "m"
    mem.mkdir()
    cs = tmp_path / "cs.json"
    cs.write_text(json.dumps({"changes": [{**_GOOD, "body": f'---\nx: "{esc}"\n---\ntext'}]}))
    assert main(["curate", "apply", str(cs), "--dir", str(mem)]) == 0
    assert esc in (mem / "good.md").read_text()
