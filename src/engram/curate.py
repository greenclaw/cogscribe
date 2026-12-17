"""Curator core: apply a Claude-produced change-set as a validated, git-committed edit.

Claude (via the /engram-curate skill) does the adjudication and emits a change-set; this module is the
deterministic half — it never decides, only applies ADD/UPDATE/INVALIDATE/NOOP. No approval step (owner
decision 2026-12-08/14): safety is the automated checks (change-set validation, secret refusal, retires
validation) plus undo — every apply lands as one pathspec-only commit in the store's own repo, after a journal
snapshot of any uncommitted note, so `git revert <sha>` removes exactly the curator's change.
Guardrails: never clobber untouched frontmatter (UPDATE), invalidate-don't-delete, commit for provenance.
"""
from __future__ import annotations

import difflib
import json
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

import yaml

from engram import core, journal


class CurateError(Exception):
    """A change-set can't be applied (bad shape, unknown op, missing target, ADD over an existing note)."""


def load_changeset(source: str) -> dict:
    text = sys.stdin.read() if source == "-" else Path(source).read_text(encoding="utf-8")
    try:
        cs = json.loads(text)
    except json.JSONDecodeError as e:
        raise CurateError(f"invalid change-set JSON: {e}") from e
    if not isinstance(cs, dict) or not isinstance(cs.get("changes"), list):
        raise CurateError("change-set must be an object with a 'changes' list")
    return cs


def auto_approvable(changeset: dict, threshold: float) -> bool:
    """bench_curate.py measurement only — it no longer gates anything (apply has no approval step since
    GATE-1). True iff every non-NOOP change carries a numeric confidence ≥ threshold AND no UPDATE edits a
    `body` (the old decision-3 predicate, kept so the bench can report coverage/risk). All-NOOP → False."""
    gated = False
    for ch in changeset.get("changes", []):
        if not isinstance(ch, dict) or ch.get("op") == "NOOP":
            continue
        if ch.get("op") == "UPDATE" and "body" in ch:
            return False
        c = ch.get("confidence")
        if isinstance(c, bool) or not isinstance(c, (int, float)) or c < threshold:
            return False  # missing/non-numeric confidence (untrusted LLM output) never auto-applies
        gated = True
    return gated


def _serialize(meta: dict, body: str) -> str:
    front = yaml.safe_dump(meta, allow_unicode=True, sort_keys=False)
    return f"---\n{front}---\n{body}" + ("" if body.endswith("\n") else "\n")


def _require(ch: dict, field: str) -> str:
    if field not in ch:
        raise CurateError(f"{ch.get('op', '?')}: missing required field {field!r}")
    return ch[field]


def _note_path(mem_dir: Path, name: str, op: str) -> Path:
    """Change-sets are LLM output — untrusted. Subdir notes are fine; escaping the store is not."""
    if not isinstance(name, str):
        raise CurateError(f"{op}: 'name' must be a string, got {type(name).__name__}")
    path = (mem_dir / f"{name}.md").resolve()
    if not path.is_relative_to(mem_dir.resolve()):
        raise CurateError(f"{op} {name}: path escapes the memory dir")
    if path.name == core.INDEX_FILE:
        raise CurateError(f"{op} {name}: refusing to write the {core.INDEX_FILE} index as a note")
    return path


def _resolve_target(mem_dir: Path, target: str, op: str) -> Path:
    """UPDATE/INVALIDATE reference a note by its recall id (frontmatter name), which may not match the
    filename for nested notes. Look it up; the index (MEMORY.md) is never a target (not in _iter_notes)."""
    from engram.store import _iter_notes

    for p in _iter_notes(mem_dir):
        meta, _ = core._split_frontmatter(p.read_text(encoding="utf-8"), p)
        rel = str(p.relative_to(mem_dir).with_suffix(""))
        if target in (str(meta.get("name", p.stem)), p.stem, rel):
            return p
    raise CurateError(f"{op} {target}: no such note")


def _as_body(body) -> str:
    if not isinstance(body, str):
        raise CurateError(f"'body' must be a string, got {type(body).__name__}")
    return body


def _as_retires(ch: dict) -> list:
    if err := core.retires_error(ch["retires"]):
        raise CurateError(f"{ch.get('op')} {ch.get('name') or ch.get('target')}: {err}")
    return [s.strip() for s in ch["retires"]]


def _edit_for(mem_dir: Path, ch, today: date):
    """Return (path, new_text) for a change, or None for NOOP."""
    if not isinstance(ch, dict):
        raise CurateError(f"each change must be an object, got {type(ch).__name__}")
    op = ch.get("op")
    if op == "NOOP":
        return None
    if op == "ADD":
        name = _require(ch, "name")
        path = _note_path(mem_dir, name, op)
        if path.exists():
            raise CurateError(f"ADD {name}: note already exists (use UPDATE)")
        meta = {"name": name, "description": str(ch.get("description", "")),
                "type": ch.get("type", "reference"), "updated": today}
        if "retires" in ch:
            meta["retires"] = _as_retires(ch)
        return path, _serialize(meta, _as_body(ch.get("body", "")))
    if op in ("UPDATE", "INVALIDATE"):
        path = _resolve_target(mem_dir, _require(ch, "target"), op)
        meta, body = core._split_frontmatter(path.read_text(encoding="utf-8"), path)
        if op == "UPDATE":
            meta["updated"] = today  # content changed → refresh recency
            if "description" in ch:
                meta["description"] = str(ch["description"])
            if "type" in ch:
                meta["type"] = ch["type"]
            if "importance" in ch:
                meta["importance"] = ch["importance"]
            if "retires" in ch:  # replace it where it lives; top-level wins on read, so a nested copy is moot
                nested = meta.get("metadata")
                where = nested if "retires" not in meta and isinstance(nested, dict) and "retires" in nested else meta
                where["retires"] = _as_retires(ch)
            if "body" in ch:
                body = _as_body(ch["body"])
        else:  # INVALIDATE — mark superseded, keep note+body, do NOT refresh recency (Zep)
            meta["invalidated_by"] = _require(ch, "invalidated_by")
        return path, _serialize(meta, body)
    raise CurateError(f"unknown op {op!r}")


def _diff(edits, mem_dir: Path) -> str:
    out = []
    for path, new, old in edits:
        rel = path.relative_to(mem_dir) if path.is_relative_to(mem_dir) else path
        out += difflib.unified_diff((old or "").splitlines(True), new.splitlines(True),
                                    fromfile=f"a/{rel}", tofile=f"b/{rel}")
    return "".join(out)


def _refuse_nested(d: Path) -> None:
    """Read-only: a store inside another repo can get no provenance commit of its own."""
    try:
        top = journal._toplevel(d)
    except (subprocess.SubprocessError, OSError, RuntimeError) as e:
        raise CurateError(f"cannot read the git state of {d} — nothing written: {_git_detail(e)}") from e
    if journal._inside(top, d):
        raise CurateError(f"{d} is inside repo {top}: no provenance commit possible — nothing written "
                          "(make the store its own repo or move it out)")


def _ensure_undo(d: Path) -> None:
    """Before any write: the store is its own repo (journal init path) and every note is committed (a journal
    snapshot), so the curate commit holds only the curator's change. Refuses (CurateError) otherwise."""
    try:
        top = journal._toplevel(d)
        if journal._inside(top, d):
            raise CurateError(f"{d} is inside repo {top}: no provenance commit possible — nothing written "
                              "(make the store its own repo or move it out)")
        if top is None:
            journal._git(d, "init", "-q")
        journal._ensure_ignore(d)
        # as journal.commit: a lock older than STALE_LOCK_S is a git killed mid-commit; a fresh one fails below
        lock = d / journal._git(d, "rev-parse", "--git-path", "index.lock").stdout.strip()
        try:
            if time.time() - lock.stat().st_mtime >= journal.STALE_LOCK_S:
                lock.unlink()
        except FileNotFoundError:
            pass
        # git fails a pathspec that matches nothing: a store with no note yet snapshots only its .gitignore
        specs = journal.NOTES if next(d.rglob("*.md"), None) else (".gitignore",)
        n = len(journal._git(d, "status", "--porcelain", "-uall", "--", *specs).stdout.splitlines())
        if n:
            journal._git(d, "add", "-A", "--", *specs)
            journal._git(d, "commit", "-q", "--no-verify", "-m", f"engram: journal before curate ({n} files)",
                         "--", *specs)
    except CurateError:
        raise
    except (subprocess.SubprocessError, OSError, RuntimeError) as e:
        raise CurateError(f"cannot snapshot {d} before writing — nothing written: {_git_detail(e)}") from e


def _git_detail(e: Exception) -> str:
    err = getattr(e, "stderr", None)
    if isinstance(err, bytes):
        err = err.decode(errors="replace")
    return " ".join((err or str(e)).split())[:300]


def _commit(d: Path, rel: list[str], changeset: dict) -> None:
    ops = ", ".join(sorted({c.get("op") for c in changeset["changes"]
                            if isinstance(c, dict) and c.get("op") != "NOOP"}))
    journal._git(d, "add", "-A", "--", *rel)  # the journal's identity: no owner hooks, address or signing
    journal._git(d, "commit", "-q", "--no-verify", "-m", f"engram: curate ({ops})", "--", *rel)  # pathspec-only


def _in_head(d: Path, rel: list[str]) -> bool:
    """Every path is tracked and matches HEAD: the write is committed (by us, or by a Stop journal that ran
    between our write and our commit). False on any git failure."""
    st = journal._git(d, "status", "--porcelain", "-uall", "--", *rel, check=False)
    ls = journal._git(d, "ls-files", "--", *rel, check=False)
    return st.returncode == ls.returncode == 0 and not st.stdout.strip() and len(ls.stdout.splitlines()) == len(rel)


STORE_LOCK_WAIT_S = 30.0  # how long apply waits for engram's store lock (a journal commit) before refusing
LOCK_WAIT_S = 10.0  # how long a failed commit waits for another git's index.lock before deciding to roll back


def _wait_unlocked(d: Path) -> None:
    """Wait (bounded) for another git's index.lock to go, so HEAD is final before _in_head reads it."""
    try:
        lock = d / journal._git(d, "rev-parse", "--git-path", "index.lock").stdout.strip()
    except (subprocess.SubprocessError, OSError):
        return
    end = time.monotonic() + LOCK_WAIT_S
    while lock.exists() and time.monotonic() < end:
        time.sleep(0.05)


def _restore(written) -> list[str]:
    """Put each written file back to its original bytes (None: remove it), each on its own; names the ones that
    failed. Bytes, not text: a write cut short may end inside a multibyte character, and CRLF must survive."""
    stuck = []
    for path, orig in written:
        try:
            current = path.read_bytes() if path.exists() else None
            if current == orig:
                continue
            if orig is None:
                path.unlink()
            else:
                path.write_bytes(orig)
        except OSError:
            stuck.append(path.name)
    return stuck


def apply(mem_dir, changeset: dict, now: date | None = None, *, dry_run: bool = False, show=print) -> bool:
    """Validate a change-set, `show` its diff, then (unless dry_run) write it and commit it in the store's repo.
    Returns True iff changes were written and committed. Raises CurateError and writes nothing on any
    validation, snapshot, write or commit failure (a file it could not restore is named in the error).
    Without dry_run the undo precondition runs even when nothing changes, so a following index edit has a snapshot."""
    mem_dir = Path(mem_dir)
    if not mem_dir.is_dir():
        raise CurateError(f"memory dir does not exist: {mem_dir}")
    today = now or date.today()
    edits = []
    seen: set[Path] = set()
    for ch in changeset["changes"]:
        e = _edit_for(mem_dir, ch, today)
        if e is None:
            continue
        path, new = e
        if err := core.secret_error(new, path):  # every resulting note: INVALIDATE writes free-text invalidated_by
            raise CurateError(f"{ch['op']} {ch.get('name') or ch.get('target')}: {err}")
        if path in seen:  # edits are computed against the original text — a second op would silently win
            raise CurateError(f"multiple ops target {path.name}; merge them into one change")
        seen.add(path)
        old = path.read_text(encoding="utf-8") if path.exists() else None
        if new != old:  # an identical re-apply is no change, not an empty commit
            edits.append((path, new, old))
    if edits:
        show(_diff(edits, mem_dir))
    if dry_run:
        return False
    d = mem_dir.resolve()
    for path, _new, _old in edits:  # a symlinked note must not carry the write (or the commit) out of the store
        if not path.resolve().is_relative_to(d):
            raise CurateError(f"{path.name} resolves outside the memory dir — nothing written")
    rel = [str(p.resolve().relative_to(d)) for p, _, _ in edits]
    _refuse_nested(d)  # read-only refusals first: a refused store gets no .engram/git.lock either
    try:
        with journal.store_lock(d, STORE_LOCK_WAIT_S) as held:  # no journal commit interleaves from here to the end
            if not held:
                raise CurateError(f"store busy: {journal.STORE_LOCK} held by another engram git write for "
                                  f"{STORE_LOCK_WAIT_S:g} s — nothing written, re-run curate")
            return _apply_locked(d, edits, rel, changeset, show)
    except journal.StoreLockError as e:  # raised on entry only: nothing ran
        raise CurateError(f"{e} — nothing written") from e


def _apply_locked(d: Path, edits, rel, changeset: dict, show) -> bool:
    # also with no edits: the MEMORY.md index edits the skill makes after apply take this snapshot as their undo
    _ensure_undo(d)
    if not edits:
        return False
    for path, _new, old in edits:  # TOCTOU: an edit landing since the diff was computed must not be clobbered
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if current != old:
            raise CurateError(f"{path.name} changed since the diff was shown — re-run curate")
    written = []
    all_written = False
    try:
        for path, new, _old in edits:
            path.parent.mkdir(parents=True, exist_ok=True)  # subdir notes (learnings/...)
            # the original BYTES (read_text folds CRLF): compare and restore with them; recorded before the write,
            # so a write cut short is restored too
            written.append((path, path.read_bytes() if path.exists() else None))
            path.write_text(new, encoding="utf-8")
        all_written = True
        _commit(d, rel, changeset)
    except (subprocess.SubprocessError, OSError) as e:
        _wait_unlocked(d)  # a Stop journal holding the lock may be committing our write right now
        if all_written and _in_head(d, rel):  # only a _commit failure: restoring would put the tree behind HEAD
            show(f"(the curate commit failed, but HEAD already holds the change: {_git_detail(e)})")
            return True
        stuck = _restore(written)  # no commit → no undo → take the write back
        journal._git(d, "reset", "-q", "--", *rel, check=False)
        if stuck:
            raise CurateError(f"write/commit failed and {', '.join(stuck)} could not be restored — "
                              f"see git -C {d} status: {_git_detail(e)}") from e
        raise CurateError(f"write/commit failed — changes rolled back, nothing written: {_git_detail(e)}") from e
    head = journal._git(d, "rev-parse", "--short", "HEAD", check=False)  # informational: never triggers a rollback
    sha = head.stdout.strip() if head.returncode == 0 else "HEAD"
    show(f"committed {sha} in {d} (undo: git -C {d} revert {sha})")
    return True
