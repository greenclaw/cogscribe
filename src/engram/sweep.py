"""Read-only curation sweep: candidates for stale memory the curator should look at.

Two kinds: `dated-lines` (a note holding several distinct ISO dates on different lines — a later line may
supersede an earlier one) and `retired-subject` (a note saying something was switched off, paired by raw
cosine with notes that may still describe it). The sweep only lists; the engram-curate skill decides and
emits change-set ops. Acked candidate keys live in `.engram/sweep-acks.json` (derived state like the index).
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

from engram.core import parse_note
from engram.store import INDEX_DIR, _atomic_write, _iter_notes, _lock, recall

DATE = re.compile(r"\b20\d\d-\d\d-\d\d\b")
# Word-start boundary, open end (inflections). Not "removed"/"disabled": too common for unrelated meanings.
RETIREMENT = re.compile(
    r"\b(?:decommission\w*|switched\s+off|shut\s+down|turned\s+off|torn\s+down|retired|sunset|deprecated"
    r"|no\s+longer\s+(?:used|in\s+use|exists|available)"
    r"|выключ\w*|отключ\w*|выведен\w*\s+из\s+эксплуатации|снят\w*\s+с\s+эксплуатации|списан\w*)",
    re.IGNORECASE,
)
NEIGHBOURS = 5
LINE_CAP = 200


def _lines(note) -> list[str]:
    return [s for s in (ln.strip() for ln in [*note.description.splitlines(), *note.body.splitlines()]) if s]


def dated_lines(note) -> dict | None:
    """{dates, lines} when the note's description + body hold 2+ distinct ISO dates on 2+ lines."""
    lines = [ln for ln in _lines(note) if DATE.search(ln)]
    dates = sorted({d for ln in lines for d in DATE.findall(ln)})
    if len(lines) < 2 or len(dates) < 2:
        return None
    return {"dates": dates, "lines": [ln[:LINE_CAP] for ln in lines]}


def retirement(note) -> dict | None:
    """{markers, lines} when the note's description + body match a retirement marker."""
    lines = [ln for ln in _lines(note) if RETIREMENT.search(ln)]
    if not lines:
        return None
    markers = sorted({m.group(0).lower() for ln in lines for m in RETIREMENT.finditer(ln)})
    return {"markers": markers, "lines": [ln[:LINE_CAP] for ln in lines]}


def _key(kind: str, notes) -> str:
    h = hashlib.sha256(kind.encode())
    for n in notes:
        h.update(b"\0" + n.name.encode() + b"\0" + Path(n.path).read_bytes())
    return h.hexdigest()


def _acks_file(mem_dir) -> Path:
    return Path(mem_dir) / INDEX_DIR / "sweep-acks.json"


def load_acks(mem_dir) -> set[str]:
    """A missing or corrupt acks file reads as empty (rederivable convenience, like pending.json)."""
    try:
        data = json.loads(_acks_file(mem_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    return {k for k in data if isinstance(k, str)} if isinstance(data, list) else set()


def ack(mem_dir, keys) -> int:
    """Add keys (unknown ones too — they never match). Returns the number of stored keys."""
    if not Path(mem_dir).is_dir():  # no ghost store
        raise FileNotFoundError(f"memory dir does not exist: {mem_dir}")
    f = _acks_file(mem_dir)
    with _lock(mem_dir):  # concurrent --ack runs must not drop each other's keys
        old = load_acks(mem_dir)
        try:
            raw = f.read_text(encoding="utf-8").strip() if f.exists() else ""
        except (OSError, ValueError):
            raw = "?"
        if not old and raw not in ("", "[]"):
            print(f"engram curate sweep: {f} was unreadable; earlier acks are lost, starting afresh", file=sys.stderr)
        acks = sorted(old | set(keys))
        _atomic_write(f, lambda fh: fh.write(json.dumps(acks, indent=0).encode("utf-8")))
    return len(acks)


def sweep(mem_dir) -> list[dict]:
    """All un-acked candidates. Raises FileNotFoundError (no store) / MemoryNoteError (bad note)."""
    mem_dir = Path(mem_dir)
    if not mem_dir.is_dir():
        raise FileNotFoundError(f"memory dir does not exist: {mem_dir}")
    notes = [n for n in map(parse_note, _iter_notes(mem_dir)) if not n.invalidated_by]
    by_path = {str(n.path): n for n in notes}
    out, seen = [], set()  # one candidate per unordered pair: two retiring notes near each other pair once
    for n in notes:
        if d := dated_lines(n):
            out.append({"kind": "dated-lines", "key": _key("dated-lines", [n]),
                        "name": n.name, "path": str(n.path), **d})
    for n in notes:
        r = retirement(n)
        if not r:
            continue
        # Raw cosine, not recall's blended score: the blend ranks exactly the older stale notes down.
        # Query = description + marker lines (embed truncates at 512 tokens, so not the whole body).
        query = "\n".join([n.description, *r["lines"]])
        hits = [h for h in recall(mem_dir, query, k=len(notes) + 1) if h.path != str(n.path) and h.path in by_path]
        hits.sort(key=lambda h: h.relevance, reverse=True)
        for h in hits[:NEIGHBOURS]:  # recall already dropped invalidated rows and those below the floor
            nb = by_path[h.path]
            if frozenset((h.path, str(n.path))) in seen:
                continue
            seen.add(frozenset((h.path, str(n.path))))
            out.append({"kind": "retired-subject", "key": _key("retired-subject", [n, nb]),
                        "name": n.name, "path": str(n.path), **r,
                        "neighbour": {"name": nb.name, "path": h.path, "cosine": round(h.relevance, 4)}})
    acked = load_acks(mem_dir)
    return [c for c in out if c["key"] not in acked]


def render(cands: list[dict]) -> str:
    """Plain mode: one readable block per candidate."""
    blocks = []
    for c in cands:
        head = f"[{c['kind']}] {c['name']} ({c['path']})\n  key: {c['key']}"
        if c["kind"] == "dated-lines":
            body = f"  dates: {', '.join(c['dates'])}"
        else:
            nb = c["neighbour"]
            body = f"  markers: {', '.join(c['markers'])}\n  neighbour: {nb['name']} ({nb['path']}) cosine {nb['cosine']:.3f}"
        blocks.append("\n".join([head, body, *(f"  | {ln}" for ln in c["lines"])]))
    return "\n\n".join(blocks)
