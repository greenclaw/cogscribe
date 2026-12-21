"""`cogscribe index-line`: replace, add or drop a note's line in the store's MEMORY.md.

Claude Code refuses Edit/Write under ~/.claude in a headless dontAsk run (even with --add-dir), where the stores live,
so the automatic curator changes the index through this cogscribe command. Applies check-note's MEMORY.md rule (no
secret). No commit: the journal commits MEMORY.md at the next Stop.
"""
from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from urllib.parse import unquote

from cogscribe import core, journal
from cogscribe.curate import STORE_LOCK_WAIT_S, CurateError, _note_path
from cogscribe.state import state_dir
from cogscribe.sweep import INDEX_LINK


class IndexLineError(ValueError):
    """A refused call (exit 2): bad note path, bad line, 2+ matching lines."""


def _entry(d: Path, ln: str, note: Path) -> bool:
    """ln is note's index entry: a `- ` line whose FIRST link targets note (a prose line citing it, or another
    note's entry that also links it, is no match). note is resolved; by inode when both exist (a case-insensitive
    filesystem's other spelling), else by resolved path (a deleted note's line, symlinked dirs resolved alike)."""
    m = INDEX_LINK.search(ln) if ln.startswith("- ") else None
    if not m or "://" in (t := unquote(m.group(1) or m.group(2))):
        return False
    p = d / t
    try:
        if p.exists() and note.exists():
            return os.path.samefile(p, note)
        return p.resolve() == note
    except (OSError, ValueError):  # a target no path can be (an embedded NUL from %00): not this note's entry
        return False


def _write(index: Path, data: bytes) -> None:
    """Atomic: a temp file next to the real file (a symlinked MEMORY.md is written through, stays a symlink), removed
    on any failure, then os.replace."""
    target = index.resolve()
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
    try:
        with open(fd, "wb") as f:
            f.write(data)
        if target.exists():
            mode = target.stat().st_mode & 0o7777
        else:  # what an Edit/Write would create, not mkstemp's 0600
            umask = os.umask(0)
            os.umask(umask)
            mode = 0o666 & ~umask
        os.chmod(tmp, mode)
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def index_line(d, rel: str, line: str | None = None) -> str:
    """Replace (one match) or add (none) `line` for note file `rel`, or drop every matching line when line is None.
    Returns the stdout summary. Every other byte of MEMORY.md is kept (line endings, trailing newline)."""
    d = Path(d)
    if not rel.endswith(".md"):
        raise IndexLineError(f"{rel}: the note file must end in .md")
    try:
        note = _note_path(d, rel[:-3], "index-line")  # curate's containment: inside the store, never MEMORY.md
    except CurateError as e:
        raise IndexLineError(str(e)) from None
    index = d / core.INDEX_FILE
    if line is not None:
        if "\n" in line or "\r" in line:
            raise IndexLineError("--line must be one line (no newline)")
        if not line.startswith("- "):
            raise IndexLineError("--line must start with '- '")
        if not note.is_file():
            raise IndexLineError(f"{rel}: no such note")
        if not _entry(d, line, note):
            raise IndexLineError(f"--line must start '- [..]({rel})': its first link must be the note")
        if why := core.secret_error(line, index):
            raise IndexLineError(why)
    with journal.store_lock(d, STORE_LOCK_WAIT_S) as held:  # never interleaves with a journal or curate commit
        if not held:
            raise TimeoutError(f"the store lock {state_dir(d) / journal.STORE_LOCK} is held (a journal or curate commit) "
                               f"after {STORE_LOCK_WAIT_S:g} s — nothing written, re-run")
        try:
            text = index.read_bytes().decode("utf-8") if index.exists() else ""  # no newline translation
        except UnicodeDecodeError as e:
            raise IndexLineError(f"{core.INDEX_FILE} is not valid UTF-8 ({e.reason} at byte {e.start}); "
                                 "nothing written") from None
        chunks = re.findall(r"[^\n]*\n|[^\n]+$", text)  # each line with its own ending
        hits = [i for i, c in enumerate(chunks) if _entry(d, c.rstrip("\r\n"), note)]
        if line is not None and len(hits) == 1 and (why := core.bare_ref_error(line, index, chunks[hits[0]])):
            raise IndexLineError(why)  # only a #N the replaced line did not hold (check-note's rule)
        if line is not None and not hits and (why := core.bare_ref_error(line, index)):
            raise IndexLineError(why)
        if line is None:
            if not hits:
                return f"no index line for {rel}"
            kept = [c for i, c in enumerate(chunks) if i not in hits]
            if kept and hits[-1] == len(chunks) - 1 and not chunks[-1].endswith("\n"):  # dropped an unterminated end
                kept[-1] = kept[-1].rstrip("\r\n")
            chunks = kept
            verb, n = "dropped", len(hits)
        elif len(hits) > 1:
            raise IndexLineError(f"{core.INDEX_FILE} has {len(hits)} lines for {rel} (lines "
                                 f"{', '.join(str(i + 1) for i in hits)}); nothing written. Run --drop for {rel}, then --line")
        elif hits:
            c = chunks[hits[0]]
            chunks[hits[0]] = line + c[len(c.rstrip("\r\n")):]
            verb, n = "replaced", 1
        else:
            eol = "\r\n" if chunks and chunks[0].endswith("\r\n") else "\n"
            if chunks and not chunks[-1].endswith("\n"):
                chunks[-1] += eol
            chunks.append(line + eol)
            verb, n = "added", 1
        data = "".join(chunks).encode("utf-8")
        _write(index, data)
    return f"index-line: {verb} {n} line(s) for {rel}"
