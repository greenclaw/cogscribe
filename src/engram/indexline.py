"""`engram index-line`: replace, add or drop a note's line in the store's MEMORY.md.

Claude Code refuses Edit/Write under ~/.claude in a headless dontAsk run (even with --add-dir), where the stores live,
so the automatic curator changes the index through this engram command. Applies check-note's MEMORY.md rule (no
secret). No commit: the journal commits MEMORY.md at the next Stop.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from urllib.parse import unquote

from engram import core, journal
from engram.curate import STORE_LOCK_WAIT_S, CurateError, _note_path
from engram.store import _atomic_write
from engram.sweep import INDEX_LINK


class IndexLineError(ValueError):
    """A refused call (exit 2): bad note path, bad line, 2+ matching lines."""


def _same(d: Path, target: str, note: Path, rel: str) -> bool:
    p = d / unquote(target)
    if p.exists() and note.exists():
        return os.path.samefile(p, note)
    return os.path.normpath(unquote(target)) == os.path.normpath(rel)


def _links(d: Path, ln: str, note: Path, rel: str) -> bool:
    return any("://" not in (t := a or b) and _same(d, t, note, rel) for a, b in INDEX_LINK.findall(ln))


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
        if not _links(d, line, note, rel):
            raise IndexLineError(f"--line holds no [..]({rel}) link to the note")
        if why := core.secret_error(line, index):
            raise IndexLineError(why)
    with journal.store_lock(d, STORE_LOCK_WAIT_S) as held:  # never interleaves with a journal or curate commit
        if not held:
            raise TimeoutError(f"the store lock {d / journal.STORE_LOCK} is held (a journal or curate commit) "
                               f"after {STORE_LOCK_WAIT_S:g} s — nothing written, re-run")
        text = index.read_bytes().decode("utf-8") if index.exists() else ""  # no newline translation
        chunks = re.findall(r"[^\n]*\n|[^\n]+$", text)  # each line with its own ending
        hits = [i for i, c in enumerate(chunks) if _links(d, c.rstrip("\r\n"), note, rel)]
        if line is None:
            if not hits:
                return f"no index line for {rel}"
            chunks = [c for i, c in enumerate(chunks) if i not in hits]
            verb, n = "dropped", len(hits)
        elif len(hits) > 1:
            raise IndexLineError(f"{core.INDEX_FILE} has {len(hits)} lines for {rel} (lines "
                                 f"{', '.join(str(i + 1) for i in hits)}); nothing written")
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
        _atomic_write(index, lambda f: f.write(data))
    return f"index-line: {verb} {n} line(s) for {rel}"
