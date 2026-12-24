"""Git journal for a memory store: the Stop hook commits whatever changed, so every write lands in history.

The store dir is its own repository (`git init` on first use). A store nested in another repository that does
not ignore it is left alone (`nested` names that repo for the recall hook's OFF line). Commits use a fixed
identity and run no user hooks or signing (GIT_CFG/git_env, shared with curate's commit). Only notes
(`*.md` at any depth) and the store's .gitignore are staged; other files stay untracked. A held index.lock skips (the next Stop commits
the same tree); one older than STALE_LOCK_S is a git killed mid-commit and is removed. Never pushes. commit()
raises on any other git failure; stop() (the Stop-hook entry) records it in ERROR_FILE for the recall hook's
OFF line and never raises.
"""
from __future__ import annotations

import fcntl
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from cogscribe.state import DIRS, state_dir

GIT = "git"
STALE_LOCK_S = 600
STORE_LOCK = "git.lock"  # in the state directory; flock: cogscribe's own git writers (journal, curate apply) never interleave
JOURNAL_LOCK_WAIT_S = 5.0  # the journal waits this long for curate, then returns "busy" (the next Stop commits)
ERROR_FILE = "journal-error"  # in the state directory: the last journal failure; removed by a later commit or a clean store
NOTES = (":(glob)**/*.md", ".gitignore")  # the only paths the journal stages (deletions and renames too)
# Every commit cogscribe makes in a store (journal and curate): fixed identity, no user hooks, no signing.
GIT_CFG = ["-c", "user.name=cogscribe", "-c", "user.email=cogscribe@localhost",
           "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false"]
# a caller's repo-location env (e.g. run from inside a git hook) must not redirect the store's git, and an
# identity env would override -c user.*
_DROP_ENV = {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_COMMON_DIR",
             "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_AUTHOR_DATE",
             "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "GIT_COMMITTER_DATE"}


def git_env() -> dict:
    """The environment for cogscribe's git calls in a store (read at use)."""
    return {k: v for k, v in os.environ.items() if k not in _DROP_ENV}


def _git(d: Path, *args, check=True) -> subprocess.CompletedProcess:
    return subprocess.run([GIT, *GIT_CFG, *args], cwd=d, env=git_env(), capture_output=True, text=True,
                          timeout=10, check=check)


class StoreLockError(OSError):
    """The store lock file cannot be created or opened (read-only store, the state directory a file or unwritable)."""


@contextmanager
def store_lock(d: Path, timeout: float, lock=STORE_LOCK):
    """Store-level mutual exclusion for cogscribe's git writes: yields True once held (released on exit), False after
    `timeout` seconds of waiting (0: one try). Separate from git's index.lock, which a commit frees between add and
    commit. `lock` names another lock file, in the state directory or absolute (auto.py's run locks). Raises StoreLockError
    (on entry, before the body) when the lock file cannot be made or opened."""
    p = state_dir(d) / lock
    try:
        p.parent.mkdir(exist_ok=True)
        fd = os.open(p, os.O_RDWR | os.O_CREAT, 0o600)
    except OSError as e:
        raise StoreLockError(f"cannot take the store lock {p}: {e}") from e
    try:
        end = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                held = True
                break
            except BlockingIOError:
                if time.monotonic() >= end:
                    held = False
                    break
                time.sleep(0.05)
        yield held
    finally:
        os.close(fd)  # closing the descriptor releases the flock


def _has_notes(d: Path) -> bool:
    return any(p.name != "MEMORY.md" and DIRS.isdisjoint(p.relative_to(d).parts) for p in d.rglob("*.md"))


def _toplevel(d: Path) -> Path | None:
    """The root of the repository d (resolved) belongs to, or None when it is in none, or only inside one that ignores
    it: d may then become its own. Raises when git cannot tell."""
    r = _git(d, "rev-parse", "--show-toplevel", "--show-prefix", check=False)
    if r.returncode == 0:
        root, prefix = r.stdout.split("\n")[:2]  # prefix: d below root, empty when d is the root
        top = Path(root).resolve()
        if not _inside(top, d):
            return top
        # the absolute path, not ".": with `memory/*` git calls "." ignored though the outer repo may track a note;
        # exit 1 also when the outer index holds a file below d. Git's spelling of the path, not d's: it matches the
        # index by exact case, and on macOS d keeps the case it was typed in
        r = _git(d, "check-ignore", "-q", str(top / prefix), check=False)
        if r.returncode == 1:
            return top
        if r.returncode != 0:
            raise RuntimeError(f"git check-ignore failed in {d}: {' '.join(r.stderr.split())[:200]}")
        if (d / ".git").exists():  # git skipped it (damaged) and found the outer repo: never re-init over it
            raise RuntimeError(f"git cannot read {d / '.git'}: it finds {top} instead")
        return None
    if (d / ".git").exists():  # a repo git can't read (corrupt, unsafe owner): never re-init over it
        raise RuntimeError(f"git rev-parse failed in {d}: {' '.join(r.stderr.split())[:200]}")
    return None


def _inside(top: Path | None, d: Path) -> bool:
    # samefile, not ==: macOS paths are case-insensitive and git may report another case than cwd
    return top is not None and not os.path.samefile(top, d)


def nested(mem_dir) -> Path | None:
    """The other repository, not ignoring it, that a store with notes sits inside (journal OFF), else None. Never raises."""
    try:
        d = Path(mem_dir).resolve()
        if not _has_notes(d):  # the journal does nothing here anyway; no git call for an empty store
            return None
        top = _toplevel(d)
        return top if _inside(top, d) else None
    except Exception:  # noqa: BLE001 — the recall hook's extra line, never its failure
        return None


def _ensure_ignore(d: Path) -> None:
    f, ignore = d / ".gitignore", state_dir(d).name
    text = f.read_text(encoding="utf-8") if f.exists() else ""
    if f"{ignore}/" not in text.splitlines():
        f.write_text(text + ("" if not text or text.endswith("\n") else "\n") + ignore + "/\n", encoding="utf-8")
        # a repo that already tracked the state directory would re-commit the index at every Stop: untrack it once
        _git(d, "rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", ignore)


def commit(mem_dir, session_id) -> str:
    """Commit a dirty store; returns what happened (for tests and logs)."""
    d = Path(mem_dir).resolve()
    if not d.is_dir():
        raise FileNotFoundError(f"memory dir does not exist: {mem_dir}")
    if not _has_notes(d):
        return "empty"
    try:
        with store_lock(d, JOURNAL_LOCK_WAIT_S) as held:
            return _commit_locked(d, session_id) if held else "busy"
    except StoreLockError as e:
        # an unlockable state directory would fail cogscribe's other writers the same way, so nothing to exclude: run the
        # commit anyway, then raise so stop() records the lock error (ERROR_FILE when writable, else stderr)
        res = _commit_locked(d, session_id)
        raise StoreLockError(f"ran without the store lock (result: {res}): {e}") from e  # outcome first: logs cut at 300


def _commit_locked(d: Path, session_id) -> str:
    top = _toplevel(d)
    if _inside(top, d):
        return "nested"
    if top is None:
        _git(d, "init", "-q")
    _ensure_ignore(d)
    # --git-path: .git may be a gitfile (worktree, --separate-git-dir), not a directory
    lock = d / _git(d, "rev-parse", "--git-path", "index.lock").stdout.strip()
    try:
        if time.time() - lock.stat().st_mtime < STALE_LOCK_S:
            return "busy"
        lock.unlink()  # stale: a git killed mid-commit would keep the journal off forever
    except FileNotFoundError:
        pass
    changed = _git(d, "status", "--porcelain", "-uall", "--", *NOTES).stdout.splitlines()
    if not changed:
        return "clean"
    try:
        _git(d, "add", "-A", "--", *NOTES)
        # pathspec: commit only notes even when something else left other files staged in the index
        _git(d, "commit", "-q", "--no-verify", "-m", f"cogscribe: journal {str(session_id or 'unknown')[:8]} ({len(changed)} files)",
             "--", *NOTES)
    except subprocess.CalledProcessError as e:
        # busy only when another git really holds the lock: "Unable to create index.lock: Permission denied"
        # (an unwritable .git) names the lock too, and is a failure that must show
        if "index.lock" in (e.stderr or "") and lock.exists():
            return "busy"
        raise RuntimeError(f"git {e.cmd[len(GIT_CFG) + 1]} failed: {' '.join((e.stderr or '').split())[:200]}") from e
    return "committed"


def utc_now() -> str:
    return f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}"


def record_error(err: Path, text: str, who: str) -> None:
    """Write a failure line to an error file the recall hook shows as an OFF line (journal-error, auto-error); the
    line also goes to stderr. Never raises: when the file is unwritable, stderr is all that is left."""
    print(f"cogscribe {who}: {text}", file=sys.stderr)
    try:
        err.parent.mkdir(exist_ok=True)
        err.write_text(text + "\n", encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        print(f"cogscribe {who}: cannot record the failure: {e}", file=sys.stderr)


def read_error(err: Path) -> str | None:
    """An error file's text as one bounded line, or None (absent, the usual case, or unreadable). Never raises."""
    try:
        return " ".join(err.read_text(encoding="utf-8").split())[:400] or None
    except Exception:  # noqa: BLE001
        return None


def stop(mem_dir, session_id) -> str:
    """The Stop-hook entry: commit, keep ERROR_FILE in step (written on failure, removed by a commit or a clean
    store, or a store that is empty or nested — nothing left to fail). Never raises: a hook must not block, and a failure shows through the recall hook instead."""
    err = state_dir(mem_dir) / ERROR_FILE
    try:
        res = commit(mem_dir, session_id)
    except Exception as e:  # noqa: BLE001
        line = f"{type(e).__name__}: {' '.join(str(e).split())}"[:300]
        record_error(err, f"{line} ({utc_now()})", "journal")
        return "error"
    if res != "busy":  # busy: another git holds the lock, the failure (if any) is still unresolved
        try:
            err.unlink(missing_ok=True)
        except OSError:
            pass
    return res


def off_reason(mem_dir) -> str | None:
    """Why the journal is off for the recall hook's line (nested wins over a recorded failure), else None.
    Never raises."""
    try:
        d = Path(mem_dir).resolve()
        top = nested(d)
        if top is not None:
            return f"{d} is inside repo {top}"
        return read_error(state_dir(d) / ERROR_FILE)
    except Exception:  # noqa: BLE001 — never the hook's failure
        return None
