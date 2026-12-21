"""Recorded rejections surfaced at prompt time by `cogscribe hook`.

A rejection entry is one whole note line (or the description) carrying a rejection marker, embedded as
`<note name>: <line>` (the line alone loses its referent). Entries are extra rows of the recall index
(kind 'rejection'), so they share its staleness check, lock and vector reuse; normal recall skips them.
The hook prints the ones whose raw cosine with the prompt clears a floor: a false surface only costs
context, so the floor sits lower than a reply-side judge would need (REJECT-1: one cosine score can't
tell a re-proposal from the accepted alternative, so the check moved to the prompt).
"""
from __future__ import annotations

import hashlib
import os
import re

MAX_LINES = 2  # PREC-1: the second line is as often relevant as the first, the third rarely adds one
CUT = 300
# The surface floor is the model's (embed.Model.reject_floor), calibrated on .horde/tasks/REJECT-2 and EMB-1 (untracked:
# real stores + transcripts), see CLAUDE.md hook entry.

QUOTED = re.compile(r'«[^»\n]*»|"[^"\n]*"|`[^`\n]*`')  # quoted words are mentions, not the line's claim
# A line that records a rejection: "do not / don't / never (re-)propose|suggest|offer|recommend", an
# owner/maintainer/user rejecting, a bare "rejected" (not "not rejected", "a rejection", "pnpm 10 rejects",
# "the gate rejected 8 of 17"), and the Russian forms ("отклонено", "не предлагать"). Calibrated on the
# owner's real store lines (REJECT-1).
REJECTION = re.compile(
    r"\b(?:do\s+not|don['’]t|never)\s+(?:re-?)?(?:propose|suggest|offer|recommend)"
    r"|\b(?:owner|maintainer|user)\b[^.;\n]{0,40}?\breject(?:s|ed|ing)\b"
    r"|(?<!not )\brejected\b(?!\s+\d)"
    r"|(?<!не )\bотклон\w*"
    r"|\bне\s+(?:пере)?предлага(?:ть|й)",
    re.IGNORECASE,
)
# Part of the index version stamp: a marker change re-extracts every store once.
REGEX_SHA = hashlib.sha256(f"{REJECTION.pattern}\0{QUOTED.pattern}\0{REJECTION.flags}".encode()).hexdigest()[:12]


def is_rejection(line: str) -> bool:
    # whitespace collapsed first: the fixed-width lookbehinds ("not ", "не ") then also see "not  rejected"
    return bool(REJECTION.search(one_line(QUOTED.sub(" ", line))))


def lines(note) -> list[str]:
    """The note's rejection lines (description first, then body lines, stripped, deduplicated);
    none for an invalidated note."""
    if note.invalidated_by:
        return []
    out = []
    for line in [note.description, *note.body.splitlines()]:
        line = line.strip()
        if line and line not in out and is_rejection(line):
            out.append(line)
    return out


def one_line(s) -> str:
    return " ".join(str(s).split())  # untrusted note text: no raw newline may forge an extra context line


def floor() -> float:
    raw = os.environ.get("COGSCRIBE_REJECT_SURFACE_FLOOR")  # read at use; an explicit value wins over the model's
    if raw is None:
        from cogscribe.embed import active

        return active().reject_floor
    try:
        return float(raw)
    except ValueError as e:
        raise ValueError(f"COGSCRIBE_REJECT_SURFACE_FLOOR must be a number, got {raw!r}") from e


def surface(found) -> list[str]:
    """Hook lines for the rejection rows of a `store.recall` result (`store.Hits`) that clear the floor,
    best first, at most MAX_LINES. A line already printed in its own note's hit (a description that is
    the rejection) is skipped."""
    tau = floor()
    shown = {}
    for h in found:
        shown.setdefault(h.path, []).append(f"{one_line(h.name)} — {one_line(h.description)}")
    out = []
    for cos, m in sorted(found.rejections(), key=lambda r: -r[0]):
        if cos < tau or len(out) == MAX_LINES:
            break
        text = one_line(m["text"])
        line = one_line(m["description"])
        if any(line in s for s in shown.get(m["path"], [])):
            continue
        out.append(f"- [rejected] {text[:CUT]} ({one_line(m['path'])})")
    return out
