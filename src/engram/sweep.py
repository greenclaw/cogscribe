"""Read-only curation sweep: candidates for stale memory the curator should look at.

Three kinds: `dated-lines` (a note holding several distinct ISO dates on different lines — a later line may
supersede an earlier one), `retired-subject` (opt-in, `--subject`: a note saying something was switched off, paired
by raw cosine with notes that may still describe it) and `retired-identifier` (a live note or MEMORY.md line naming
an identifier a note lists in `retires:`, the recording note's own leftover lines included; model-free, and it
replaces retired-subject for that note). Integrity kinds (model-free):
`dangling-link` ([[target]] matching no note), `link-invalid` (a live note linking an invalidated one) and
`index-invalid` (a MEMORY.md line pointing to a missing or invalidated note). The sweep only lists; the engram-curate skill decides and
emits change-set ops. Acked candidate keys live in `.engram/sweep-acks.json` (derived state like the index).
"""
from __future__ import annotations

import functools
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote

import yaml

from engram.core import (
    _FRONTMATTER,
    INDEX_FILE,
    RETIREMENT,
    MemoryNoteError,
    meta_retires_error,
    parse_note,
)
from engram.store import INDEX_DIR, _atomic_write, _iter_notes, _lock, recall

__all__ = ["RETIREMENT"]  # re-exported: the marker list lives in core (check-note hot path)

DATE = re.compile(r"\b20\d\d-\d\d-\d\d\b")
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


@functools.lru_cache(maxsize=1024)  # the hook matches the same ids on every prompt
def _id_re(ident: str) -> re.Pattern:
    # No identifier char directly around it; a trailing "." counts as one only when an identifier char follows
    # (a sentence period after a host still matches, also before ) " ` ,): 10.20.30.4 ≠ 10.20.30.40,
    # build-01 ≠ rebuild-01 / build-01.old.
    return re.compile(r"(?<![A-Za-z0-9_.-])" + re.escape(ident) + r"(?![A-Za-z0-9_-]|\.[A-Za-z0-9_-])",
                      re.IGNORECASE)


def matched_ids(line: str, ids) -> list[str]:
    """The identifiers of `ids` that `line` names (sorted, as given)."""
    return sorted({i for i in ids if _id_re(i).search(line)})


def scan_lines(text: str) -> list[tuple[int, str]]:
    """(1-based file line number, line) for the description and body lines of a note's raw text; other
    frontmatter keys (retires itself, names, dates) are skipped. Text without frontmatter: every line."""
    end = _front_end(text)
    out, desc = [], False
    for i, ln in enumerate(text.split("\n"), start=1):
        if i <= end:
            if 1 < i < end and ln and not ln[0].isspace() and not ln.startswith("-"):
                desc = ln.startswith("description:")  # a new top-level key; continuations keep the state
            if not (desc and 1 < i < end):
                continue
        out.append((i, ln))
    return out


def _front_end(text: str) -> int:
    """The file line number of the closing frontmatter ---, or 0 when the text has no frontmatter."""
    m = _FRONTMATTER.match(text)
    try:  # as core._split_frontmatter: a block that is not a YAML mapping (a --- rule) is body
        front = m and isinstance(yaml.safe_load(m.group(1)), dict)
    except yaml.YAMLError:
        front = False
    return m.group(1).count("\n") + 3 if front else 0  # opening ---, frontmatter lines, closing ---


def _front(path) -> dict:
    m = _FRONTMATTER.match(Path(path).read_text(encoding="utf-8"))
    meta = yaml.safe_load(m.group(1)) if m else {}  # parse_note already proved it parses
    return meta if isinstance(meta, dict) else {}


def retired_identifier(r, hit_name: str, hit_path: Path) -> dict | None:
    """The candidate for note `r` (with non-empty retires) against the file at hit_path, or None. In r itself,
    its description and the lines matching RETIREMENT state the retirement and are skipped; the rest (a leftover
    recipe naming the old file) is stale like any other line."""
    text = hit_path.read_text(encoding="utf-8")
    own_end = _front_end(text) if hit_path == Path(r.path) else None
    lines = [{"line": i, "text": ln.strip()[:LINE_CAP], "identifiers": ids}
             for i, ln in scan_lines(text)
             if not (own_end is not None and (i <= own_end or RETIREMENT.search(ln)))
             and (ids := matched_ids(ln, r.retires))]
    if not lines:
        return None
    found = sorted({i for ln in lines for i in ln["identifiers"]})
    # Key over the matched ids (not r's whole list, so extending it keeps judged hits acked) + the hit file.
    h = hashlib.sha256(b"retired-identifier\0" + r.name.encode())
    for part in [*found, hit_name, text]:
        h.update(b"\0" + part.encode())
    return {"kind": "retired-identifier", "key": h.hexdigest(), "name": r.name, "path": str(r.path),
            "note": {"name": hit_name, "path": str(hit_path)}, "identifiers": found, "lines": lines}


# [[target]] / [[target|alias]]; the target resolves to a note whose file stem or frontmatter name equals it.
LINK = re.compile(r"\[\[([^\[\]|\n]+?)(?:\|[^\[\]\n]*)?\]\]")
# A MEMORY.md line's markdown link target file: [Title](file.md), (<my file.md>), (file.md "title" or 'title'); an #anchor is ignored.
INDEX_LINK = re.compile(r"\]\(\s*(?:<([^<>\n]+?\.md)(?:#[^<>\n]*)?>|([^()\s#<>]+\.md)(?:#[^()\s]*)?)(?:\s+(?:\"[^\"\n]*\"|'[^'\n]*'))?\s*\)")
CODE_SPAN = re.compile(r"`+[^`\n]*`+")
FENCE = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)?(`{3,}|~{3,})(.*)$")  # also a fence opened on a list item


def _link_target(raw: str) -> str:
    """[[note#section]] and [[note.md]] resolve to note."""
    t = raw.split("#", 1)[0].strip()
    return t[:-3] if t.lower().endswith(".md") else t


def _prose_lines(text: str):
    """scan_lines minus fenced code blocks, with inline code spans blanked: [[x]] in code documents syntax."""
    # fence: the opening run; closed only by a line holding just that char, at least as long (no list marker:
    # a "- ```" inside a block is code). Opened on a list item, it also ends at the first non-blank line indented
    # less than the item's content (CommonMark ends the item there), so an unclosed one hides only its item.
    fence, item_indent = None, 0
    for i, ln in scan_lines(text):
        if fence:
            s = ln.strip()
            if s and set(s) == {fence[0]} and len(s) >= len(fence):
                fence = None
                continue
            if not (item_indent and s and len(ln) - len(ln.lstrip()) < item_indent):
                continue
            fence = None  # the list item ended; this line is prose again
        m = FENCE.match(ln)
        if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):  # ```x``` on one line is an inline span
            fence, item_indent = m.group(1), (m.start(1) if ln.lstrip()[0] not in "`~" else 0)
            continue
        yield i, ln, CODE_SPAN.sub("", ln)


def _loose(s: str) -> str:
    return re.sub(r"[-_ ]+", "-", s.strip().lower())


def _ref(n) -> dict:
    return {"name": n.name, "path": str(n.path), "invalidated_by": n.invalidated_by}


def _h(kind: str, *parts: str) -> str:
    h = hashlib.sha256(kind.encode())
    for p in parts:
        h.update(b"\0" + p.encode())
    return h.hexdigest()


def integrity(mem_dir: Path, all_notes, live) -> list[dict]:
    """dangling-link / link-invalid (from live notes) and index-invalid (from MEMORY.md). Targets resolve
    against all_notes, invalidated ones included."""
    # Stem before name, live before invalidated, then sorted discovery order: a live note's stem is never
    # shadowed by an invalidated note's name.
    by_stem, by_name, loose = {}, {}, {}
    for n in sorted(all_notes, key=lambda n: bool(n.invalidated_by)):
        by_stem.setdefault(Path(n.path).stem, n)
        by_name.setdefault(n.name, n)
        for k in (Path(n.path).stem, n.name):
            loose.setdefault(_loose(k), (k, n))
    out = []
    for n in live:
        text = Path(n.path).read_text(encoding="utf-8")
        hits: dict[str, list[dict]] = {}
        for i, ln, prose in _prose_lines(text):
            for t in dict.fromkeys(_link_target(m.group(1)) for m in LINK.finditer(prose)):
                if not t:  # [[#heading]]: a same-note heading link
                    continue
                hits.setdefault(t, []).append({"line": i, "text": ln.strip()[:LINE_CAP]})
        for t, lines in hits.items():
            tgt = by_stem.get(t) or by_name.get(t)
            if tgt is None:
                link, hint = loose.get(_loose(t), (None, None))
                # The hint note is involved too: an acked "write later" link comes back once a near match exists.
                key = _h("dangling-link", n.name, text, t, *((hint.name, Path(hint.path).read_text(encoding="utf-8"))
                                                           if hint else ()))
                out.append({"kind": "dangling-link", "key": key,
                            "name": n.name, "path": str(n.path), "target": t, "lines": lines,
                            "hint": hint and {"link": link, "name": hint.name, "path": str(hint.path),
                                              "invalidated_by": hint.invalidated_by}})
            elif tgt.invalidated_by:
                out.append({"kind": "link-invalid", "key": _key("link-invalid", [n, tgt]),
                            "name": n.name, "path": str(n.path), "target": _ref(tgt), "lines": lines})
    index = mem_dir / INDEX_FILE
    if not index.is_file():
        return out
    # By inode, not path: on a case-insensitive filesystem (Old-Note.md) the typed case survives resolve().
    by_file = {(st.st_dev, st.st_ino): n for n in all_notes if (st := Path(n.path).stat())}
    for i, ln in enumerate(index.read_text(encoding="utf-8").split("\n"), start=1):
        for f in dict.fromkeys(unquote(a or b) for a, b in INDEX_LINK.findall(ln)):
            if "://" in f:
                continue
            p = mem_dir / f
            tgt = by_file.get((st.st_dev, st.st_ino)) if p.is_file() and (st := p.stat()) else None
            if p.is_file() and (tgt is None or not tgt.invalidated_by):
                continue  # live note (or a non-note file that exists)
            ref = _ref(tgt) if tgt else {"name": None, "path": None, "invalidated_by": None}
            # Key over the index line + the target note, not all of MEMORY.md: every new note adds an index line.
            key = _h("index-invalid", ln, f, tgt.name if tgt else "", Path(tgt.path).read_text(encoding="utf-8") if tgt else "")
            out.append({"kind": "index-invalid", "key": key, "name": INDEX_FILE, "path": str(index),
                        "target": {"file": f, **ref}, "lines": [{"line": i, "text": ln.strip()[:LINE_CAP]}]})
    return out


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


def sweep(mem_dir, subject: bool = False) -> list[dict]:
    """All un-acked candidates; retired-subject (recall, the model) only with subject=True. Raises FileNotFoundError (no store) / MemoryNoteError (bad note)."""
    mem_dir = Path(mem_dir)
    if not mem_dir.is_dir():
        raise FileNotFoundError(f"memory dir does not exist: {mem_dir}")
    all_notes = [parse_note(p) for p in _iter_notes(mem_dir)]
    notes = [n for n in all_notes if not n.invalidated_by]
    for n in notes:  # parse is lenient on retires (recall stays on); the sweep must not pass a bad list as clean
        if err := meta_retires_error(_front(n.path)):  # also a present-but-null key (parse reads it as absent)
            raise MemoryNoteError(f"{Path(n.path).name}: {err}")
    by_path = {str(n.path): n for n in notes}
    out = []
    for n in notes:
        if d := dated_lines(n):
            out.append({"kind": "dated-lines", "key": _key("dated-lines", [n]),
                        "name": n.name, "path": str(n.path), **d})
    index = mem_dir / INDEX_FILE  # loaded into every session, so its stale lines matter most
    targets = [(n.name, Path(n.path)) for n in notes] + ([(INDEX_FILE, index)] if index.is_file() else [])
    for r in notes:
        if not r.retires:
            continue
        for name, path in targets:
            if c := retired_identifier(r, name, path):
                out.append(c)
    out += integrity(mem_dir, all_notes, notes)
    try:
        # ponytail: opt-in; marker-word pairing was mostly feature-toggle noise on real stores (2026-12-17 replay)
        out += _retired_subjects(mem_dir, notes, by_path) if subject else []
    except (KeyboardInterrupt, SystemExit, MemoryNoteError):  # a bad note stays fail-loud (exit 1)
        raise
    except BaseException as e:  # model/tokenizer/index, a Rust panic (PanicException): drops only this kind
        print(f"engram curate sweep: retired-subject skipped - {type(e).__name__}: {' '.join(str(e).split())[:300]}",
              file=sys.stderr)
    acked = load_acks(mem_dir)
    return [c for c in out if c["key"] not in acked]


def _retired_subjects(mem_dir, notes, by_path) -> list[dict]:
    out, seen = [], set()  # one candidate per unordered pair: two retiring notes near each other pair once
    for n in notes:
        if n.retires:  # its identifiers are the precise signal; no marker+neighbour pairing
            continue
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
    return out


def render(cands: list[dict]) -> str:
    """Plain mode: one readable block per candidate."""
    blocks = []
    for c in cands:
        head = f"[{c['kind']}] {c['name']} ({c['path']})\n  key: {c['key']}"
        if c["kind"] in ("dangling-link", "link-invalid", "index-invalid"):
            t = c["target"]
            if c["kind"] == "dangling-link":
                hint = c["hint"]
                what = f"  target: [[{t}]]" + (f"; hint: [[{hint['link']}]] ({hint['path']})" if hint else "") + (
                    f" (invalidated by {hint['invalidated_by']})" if hint and hint["invalidated_by"] else "")
            elif c["kind"] == "link-invalid":
                what = f"  target: {t['name']} (invalidated by {t['invalidated_by']}) ({t['path']})"
            else:
                what = f"  target: {t['file']} " + (f"({t['name']} invalidated by {t['invalidated_by']})"
                                                     if t["name"] else "(missing)")
            blocks.append("\n".join([head, what, *(f"  | {ln['line']}: {ln['text']}" for ln in c["lines"])]))
            continue
        if c["kind"] == "dated-lines":
            body = f"  dates: {', '.join(c['dates'])}"
        elif c["kind"] == "retired-identifier":
            nb = c["note"]
            blocks.append("\n".join([head, f"  identifiers: {', '.join(c['identifiers'])}",
                                      f"  in: {nb['name']} ({nb['path']})",
                                      *(f"  | {ln['line']}: {ln['text']}" for ln in c["lines"])]))
            continue
        else:
            nb = c["neighbour"]
            body = f"  markers: {', '.join(c['markers'])}\n  neighbour: {nb['name']} ({nb['path']}) cosine {nb['cosine']:.3f}"
        blocks.append("\n".join([head, body, *(f"  | {ln}" for ln in c["lines"])]))
    return "\n\n".join(blocks)
