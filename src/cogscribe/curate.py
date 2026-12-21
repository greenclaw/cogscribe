"""Curator core: apply a Claude-produced change-set as a validated, git-committed edit.

Claude (via the /cogscribe-curate skill) does the adjudication and emits a change-set; this module is the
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

from cogscribe import core, journal
from cogscribe.state import state_dir


class CurateError(Exception):
    """A change-set can't be applied (bad shape, unknown op, missing target, ADD over an existing note)."""

    def __init__(self, message: str):
        # messages echo untrusted names: never a key, never a second line
        message = core.SECRET.sub("<redacted>", message)
        super().__init__("".join(c if c.isprintable() else repr(c)[1:-1] for c in message))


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
        raise CurateError(f"{_who(ch)}: missing required field {field!r}")
    return ch[field]


def _who(ch: dict) -> str:
    op = ch.get("op", "?")
    who = ch.get("name" if op == "ADD" else "target")
    return f"{op} {who}" if isinstance(who, str) and who else str(op)  # never the repr of a list/dict: it may hold a key


def _strings(value) -> list[str]:
    """Every string in a raw change-set value."""
    if isinstance(value, dict):
        value = [*value, *value.values()]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return [value] if isinstance(value, str) else []


def _holds_key(value) -> bool:
    """Checked on the raw value: an escaped newline or a cut-off repr gets past the redaction in CurateError."""
    return any(core.SECRET.search(s) for s in _strings(value))


_WRITTEN = ("name", "target", "description", "body", "type", "importance", "retires", "invalidated_by")


def _raw_secret(ch: dict, path: Path) -> str | None:
    """core.secret_error over the raw values, which no YAML escape or line wrap has touched yet."""
    return next((e for s in _strings([ch.get(f) for f in _WRITTEN]) if (e := core.secret_error(s, path))), None)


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
    from cogscribe.store import _iter_notes

    if not isinstance(target, str):
        raise CurateError(f"{op}: 'target' must be a string, got {type(target).__name__}")
    for p in _iter_notes(mem_dir):
        meta, _ = core._split_frontmatter(p.read_text(encoding="utf-8"), p)
        rel = str(p.relative_to(mem_dir).with_suffix(""))
        if target in (str(meta.get("name", p.stem)), p.stem, rel):
            return p
    raise CurateError(f"{op} {target}: no such note")


def _visible(value: str) -> bool:
    """False for text that shows nothing: blank, or only zero-width/control characters."""
    return any(c.isprintable() and not c.isspace() for c in value)


def _text(ch: dict, field: str) -> str:
    value = _require(ch, field)
    if not isinstance(value, str) or not _visible(value):
        got = "blank" if isinstance(value, str) else type(value).__name__
        raise CurateError(f"{_who(ch)}: {field!r} must be a non-blank string, got {got}")
    return value


def _as_retires(ch: dict) -> list:
    if err := core.retires_error(ch["retires"]):
        if _holds_key(ch["retires"]):
            err = "'retires' is invalid and holds what looks like a secret (value not shown)"
        raise CurateError(f"{_who(ch)}: {err}")
    return [s.strip() for s in ch["retires"]]


def _edit_for(mem_dir: Path, ch, today: date):
    """Return (path, new_text) for a change, or None for NOOP."""
    if not isinstance(ch, dict):
        raise CurateError(f"each change must be an object, got {type(ch).__name__}")
    op = ch.get("op")
    if op == "NOOP":
        return None
    if op == "ADD":
        name = _text(ch, "name")
        if not _visible(name.split("/")[-1]):
            raise CurateError(f"ADD {name}: 'name' must not end in a blank file name")
        path = _note_path(mem_dir, name, op)
        if path.exists():
            raise CurateError(f"ADD {name}: note already exists (use UPDATE)")
        meta = {"name": name, "description": _text(ch, "description"),
                "type": ch.get("type", "reference"), "updated": today}
        if "retires" in ch:
            meta["retires"] = _as_retires(ch)
        return path, _serialize(meta, _text(ch, "body"))
    if op in ("UPDATE", "INVALIDATE"):
        path = _resolve_target(mem_dir, _require(ch, "target"), op)
        meta, body = core._split_frontmatter(path.read_text(encoding="utf-8"), path)
        if op == "UPDATE":
            meta["updated"] = today  # content changed → refresh recency
            if "description" in ch:
                meta["description"] = _text(ch, "description")
            if "type" in ch:
                meta["type"] = ch["type"]
            if "importance" in ch:
                meta["importance"] = ch["importance"]
            if "retires" in ch:  # replace it where it lives; top-level wins on read, so a nested copy is moot
                nested = meta.get("metadata")
                where = nested if "retires" not in meta and isinstance(nested, dict) and "retires" in nested else meta
                where["retires"] = _as_retires(ch)
            if "body" in ch:
                body = _text(ch, "body")
        else:  # INVALIDATE — mark superseded, keep note+body, do NOT refresh recency (Zep)
            meta["invalidated_by"] = _require(ch, "invalidated_by")
        return path, _serialize(meta, body)
    raise CurateError("unknown op (holds what looks like a secret)" if _holds_key(op) else f"unknown op {op!r}")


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
            journal._git(d, "commit", "-q", "--no-verify", "-m", f"cogscribe: journal before curate ({n} files)",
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


def _commit(d: Path, rel: list[str], message: str) -> None:
    journal._git(d, "add", "-A", "--", *rel)  # the journal's identity: no owner hooks, address or signing
    journal._git(d, "commit", "-q", "--no-verify", "-m", message, "--", *rel)  # pathspec-only


def _in_head(d: Path, rel: list[str]) -> bool:
    """Every path is tracked and matches HEAD: the write is committed (by us, or by a Stop journal that ran
    between our write and our commit). False on any git failure."""
    st = journal._git(d, "status", "--porcelain", "-uall", "--", *rel, check=False)
    ls = journal._git(d, "ls-files", "--", *rel, check=False)
    return st.returncode == ls.returncode == 0 and not st.stdout.strip() and len(ls.stdout.splitlines()) == len(rel)


STORE_LOCK_WAIT_S = 30.0  # how long apply waits for cogscribe's store lock (a journal commit) before refusing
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
        old = path.read_text(encoding="utf-8") if path.exists() else None
        # every resulting note: INVALIDATE writes free-text invalidated_by (bare_refs scans it); only new bare #N refs count
        if err := _raw_secret(ch, path) or core.secret_error(new, path) or core.bare_ref_error(new, path, old):
            raise CurateError(f"{_who(ch)}: {err}")
        if path in seen:  # edits are computed against the original text — a second op would silently win
            raise CurateError(f"multiple ops target {path.name}; merge them into one change")
        seen.add(path)
        if new != old:  # an identical re-apply is no change, not an empty commit
            edits.append((path, new, old))
    if edits:
        show(_diff(edits, mem_dir))
    if dry_run:
        return False
    ops = ", ".join(sorted({c.get("op") for c in changeset["changes"] if isinstance(c, dict) and c.get("op") != "NOOP"}))
    return _land(mem_dir.resolve(), edits, f"cogscribe: curate ({ops})", show)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _land(d: Path, edits, message: str, show, read=_read) -> bool:
    """Write edits [(path, new, old)] and make one provenance commit, under the store lock after the undo
    precondition; `read` re-reads a note for the TOCTOU check the way `old` was read."""
    for path, _new, _old in edits:  # a symlinked note must not carry the write (or the commit) out of the store
        if not path.resolve().is_relative_to(d):
            raise CurateError(f"{path.name} resolves outside the memory dir — nothing written")
    rel = [str(p.resolve().relative_to(d)) for p, _, _ in edits]
    _refuse_nested(d)  # read-only refusals first: a refused store gets no lock file either
    try:
        with journal.store_lock(d, STORE_LOCK_WAIT_S) as held:  # no journal commit interleaves from here to the end
            if not held:
                raise CurateError(f"store busy: {state_dir(d) / journal.STORE_LOCK} held by another cogscribe git write for "
                                  f"{STORE_LOCK_WAIT_S:g} s — nothing written, re-run curate")
            return _apply_locked(d, edits, rel, message, show, read)
    except journal.StoreLockError as e:  # raised on entry only: nothing ran
        raise CurateError(f"{e} — nothing written") from e


def _apply_locked(d: Path, edits, rel, message: str, show, read) -> bool:
    # also with no edits: the MEMORY.md index edits the skill makes after apply take this snapshot as their undo
    _ensure_undo(d)
    if not edits:
        return False
    for path, _new, old in edits:  # TOCTOU: an edit landing since the diff was computed must not be clobbered
        current = read(path) if path.exists() else None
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
        _commit(d, rel, message)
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


def fix_links(mem_dir, *, dry_run: bool = False, show=print) -> dict:
    """Rewrite each [[target]] / [[target|alias]] outside code in a live note's body that resolves to no note but
    loosely matches exactly one live note to that note's file stem (alias and #section kept). A byte-level
    substitution of the link text: frontmatter, other bytes and MEMORY.md stay as they are, no recency bump.
    Ambiguous (2+ loose matches) and unmatched links are counted and left alone; a note that does not parse is
    skipped and named. One provenance commit, like apply. Returns {fixed, notes, ambiguous, unmatched, skipped};
    raises CurateError (nothing written) like apply."""
    from cogscribe.store import _iter_notes

    mem_dir = Path(mem_dir)
    if not mem_dir.is_dir():
        raise CurateError(f"memory dir does not exist: {mem_dir}")
    # A note parse_note refuses (bad YAML, an impossible date, non-UTF-8) still resolves links by its stem and
    # line-read name (core.read_header) but is not rewritten: one bad note must not stop the fixes of every other
    # (AUTO-1 runs this unattended); it is named.
    entries, skipped = [], []
    for p in _iter_notes(mem_dir):
        try:
            n = core.parse_note(p)
            entries.append((p, n.name, bool(n.invalidated_by), True))
        except (core.MemoryNoteError, ValueError, OSError) as e:  # ValueError: a bad date, UnicodeDecodeError
            skipped.append(str(e) if isinstance(e, core.MemoryNoteError) else f"{p.name}: {type(e).__name__}: {e}")
            entries.append((p, *core.read_header(p), False))
    idx = core.link_index((p, name, inv) for p, name, inv, _ in entries)
    edits, counts = [], {"fixed": 0, "notes": 0, "ambiguous": 0, "unmatched": 0, "skipped": skipped}
    for path, _name, invalidated, ok in entries:
        if invalidated or not ok:
            continue
        old = _raw(path)
        folded = old.replace("\r\n", "\n")  # same line count; the parser needs \n frontmatter delimiters
        end, lines = core._front_end(folded), old.split("\n")
        for i, _ln, prose in core._prose_lines(folded):
            if i <= end:  # the body only: a description's links stay as written
                continue
            for m in reversed(list(core.LINK.finditer(prose))):  # right to left: earlier columns stay valid
                t = core._link_target(m.group(1))
                stems = core.near_miss(t, idx) if t else None
                if stems is None:
                    continue
                if len(stems) != 1:
                    counts["unmatched" if not stems else "ambiguous"] += 1
                    continue
                ln = lines[i - 1]
                _, sep, section = ln[m.start(1):m.end(1)].partition("#")  # the original text: prose blanks code
                lines[i - 1] = ln[:m.start(1)] + stems[0] + sep + section + ln[m.end(1):]
                counts["fixed"] += 1
        new = "\n".join(lines)
        if new != old:
            if err := core.secret_error(new, path) or core.bare_ref_error(new, path, old):  # as apply
                raise CurateError(f"fix-links {path.name}: {err}")
            edits.append((path, new, old))
    counts["notes"] = len(edits)
    if edits:
        show(_diff(edits, mem_dir))
    if edits and not dry_run:
        _land(mem_dir.resolve(), edits, f"cogscribe: fix-links ({counts['fixed']} links in {len(edits)} notes)", show,
              read=_raw)
    return counts


def _raw(path: Path) -> str:
    """The note's exact text (read_text folds CRLF): fix-links writes back every byte it does not substitute."""
    return path.read_bytes().decode("utf-8")
