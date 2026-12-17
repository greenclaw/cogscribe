"""Git journal for a memory store: the Stop hook commits whatever changed, so every write lands in history.

The store dir is its own repository (`git init` on first use). A store nested in another repository is left
alone (`nested` names that repo for the recall hook's OFF line). Commits use a fixed identity and run no
user hooks or signing. A busy index.lock skips (the next Stop commits the same tree); one older than
STALE_LOCK_S is a git killed mid-commit and is removed. Never pushes. Raises on git failure: the caller
(`engram pending add`) turns any error into a stderr line and exit 0.
"""
from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

GIT = "git"
STALE_LOCK_S = 600
IGNORE = ".engram/"
_CFG = ["-c", "user.name=engram", "-c", "user.email=engram@localhost",
        "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false"]
# a caller's repo-location env (e.g. run from inside a git hook) must not redirect the store's git
_ENV = {k: v for k, v in os.environ.items()
        if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_COMMON_DIR")}


def _git(d: Path, *args, check=True) -> subprocess.CompletedProcess:
    return subprocess.run([GIT, *_CFG, *args], cwd=d, env=_ENV, capture_output=True, text=True,
                          timeout=10, check=check)


def _has_notes(d: Path) -> bool:
    return any(p.name != "MEMORY.md" and ".engram" not in p.relative_to(d).parts for p in d.rglob("*.md"))


def _toplevel(d: Path) -> Path | None:
    """The repo root holding d, or None when d is in no repository."""
    r = _git(d, "rev-parse", "--show-toplevel", check=False)
    if r.returncode == 0:
        return Path(r.stdout.strip()).resolve()
    if (d / ".git").exists():  # a repo git can't read (corrupt, unsafe owner): never re-init over it
        raise RuntimeError(f"git rev-parse failed in {d}: {' '.join(r.stderr.split())[:200]}")
    return None


def _inside(top: Path | None, d: Path) -> bool:
    # samefile, not ==: macOS paths are case-insensitive and git may report another case than cwd
    return top is not None and not os.path.samefile(top, d)


def nested(mem_dir) -> Path | None:
    """The other repository a store with notes sits inside (journal OFF), else None. Never raises."""
    try:
        d = Path(mem_dir).resolve()
        if not _has_notes(d):  # the journal does nothing here anyway; no git call for an empty store
            return None
        top = _toplevel(d)
        return top if _inside(top, d) else None
    except Exception:  # noqa: BLE001 — the recall hook's extra line, never its failure
        return None


def _ensure_ignore(d: Path) -> None:
    f = d / ".gitignore"
    text = f.read_text(encoding="utf-8") if f.exists() else ""
    if IGNORE not in text.splitlines():
        f.write_text(text + ("" if not text or text.endswith("\n") else "\n") + IGNORE + "\n", encoding="utf-8")
        # a repo that already tracked .engram/ would re-commit the index at every Stop: untrack it once
        _git(d, "rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", IGNORE.rstrip("/"))


def commit(mem_dir, session_id) -> str:
    """Commit a dirty store; returns what happened (for tests and logs)."""
    d = Path(mem_dir).resolve()
    if not d.is_dir():
        raise FileNotFoundError(f"memory dir does not exist: {mem_dir}")
    if not _has_notes(d):
        return "empty"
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
    changed = _git(d, "status", "--porcelain", "-uall").stdout.splitlines()
    if not changed:
        return "clean"
    try:
        _git(d, "add", "-A")
        _git(d, "commit", "-q", "--no-verify", "-m", f"engram: journal {str(session_id or 'unknown')[:8]} ({len(changed)} files)")
    except subprocess.CalledProcessError as e:
        if "index.lock" in (e.stderr or ""):  # another git took the lock after our check
            return "busy"
        raise RuntimeError(f"git {e.cmd[len(_CFG) + 1]} failed: {' '.join((e.stderr or '').split())[:200]}") from e
    return "committed"
