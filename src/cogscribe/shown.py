"""What the recall hook must not print: anything on an automatic notice, and a hit line the session already has.

Which lines a session has is read from its transcript, never assumed from what the hook printed: Claude Code records a
hook's output as an attachment, and a cancelled prompt, a rewind or a compaction takes it out of the context. A line
counts as shown when its attachment is on the parentUuid chain of the last record, below the last compaction, and an
assistant record follows it on that chain (a prompt cancelled before its answer still ends the chain on disk).

`shown/<session id>.json` in the state directory carries that over to the next prompt, so only the new part is scanned:
{offset: the first byte to scan, head: the uuid of the record the chain must reach from there, lines: [sha256]}. The
chain reaching another record means a rewind, and the lines are forgotten. Every doubt prints: a repeat is better than
a lost note.
ponytail: a rewind past an answered prompt is on disk only with the next prompt's record, so that one prompt does not
get lines the rewind removed; the one after it does. A prompt typed between parallel tool calls can repeat lines (the
chain may go on from a sibling record): 1 repeat in 621 real prompts. The part since the last prompt is read whole:
0.2 s for 70 MB.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import NamedTuple

from cogscribe.state import state_dir
from cogscribe.transcript import PASTED, READ_CAP

HEADER = ("cogscribe semantic recall (background context; verify before asserting — read the full note at its path if it "
          "matters):")
OLD_HEADER = HEADER.replace("cogscribe", "engram", 1)  # what a session from before the rename has in its context
# how a prompt starts that no person or agent wrote as a request; COGSCRIBE_SKIP_PREFIXES (one per line) adds more
NOTICES = ("<task-notification>", "[SYSTEM NOTIFICATION", "[INBOX]", "[horde watch]", "<bash-input>", "<bash-stdout>",
           "<local-command-stdout>")
PASTE_TAG = re.compile(r"\s*<pasted_content\b[^>]*>\s*")
SESSION = re.compile(r"[A-Za-z0-9_-]{1,128}")
KEEP_S = 7 * 86400  # a state file not written for this long goes


class State(NamedTuple):
    offset: int
    head: str | None
    lines: frozenset[str]


def is_notice(prompt: str) -> bool:
    prompt = prompt.lstrip()
    if (m := PASTED.match(prompt)) and (rest := prompt[m.end():].strip()):  # words typed after a paste are a request
        return is_notice(m[0]) and is_notice(rest)
    text = PASTE_TAG.sub("", prompt, count=1) if PASTE_TAG.match(prompt) else prompt
    more = (p.strip() for p in os.environ.get("COGSCRIBE_SKIP_PREFIXES", "").split("\n"))
    return text.startswith((*NOTICES, *(p for p in more if p)))


def digest(line: str) -> str:
    return hashlib.sha256(line.encode("utf-8", "surrogatepass")).hexdigest()


def _warn(what: str, e: Exception) -> None:
    print(f"cogscribe hook: {what}: {type(e).__name__}: {' '.join(str(e).split())[:200]}", file=sys.stderr)


def _file(mem_dir, payload: dict) -> Path | None:
    sid = payload.get("session_id")
    ok = isinstance(sid, str) and SESSION.fullmatch(sid) and isinstance(payload.get("transcript_path"), str)
    return state_dir(mem_dir) / "shown" / f"{sid}.json" if ok else None


def _load(f: Path) -> State | None:
    """The stored state; None when there is none or it is damaged."""
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        if type(d["offset"]) is int and d["offset"] >= 0 and isinstance(d["head"], str | None) \
                and isinstance(d["lines"], list):
            return State(d["offset"], d["head"], frozenset(d["lines"]))
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def seen(mem_dir, payload: dict) -> tuple[frozenset[str], State | None]:
    """(digests of the lines not to print again, the state to save after printing). Without a stored state nothing
    is held back. Never raises."""
    try:
        if (f := _file(mem_dir, payload)) is None:
            return frozenset(), None
        old = _load(f)
        try:
            if old and os.path.getsize(payload["transcript_path"]) < old.offset:  # it shrank: another file now
                old = None
            new = _scan(payload["transcript_path"], old)
        except FileNotFoundError:  # a session's first prompt: Claude Code has written nothing yet
            return frozenset(), State(0, None, frozenset())
        return new.lines if old else frozenset(), new
    except Exception as e:  # noqa: BLE001 — print everything, as without a state
        _warn("shown lines not read", e)
        return frozenset(), None


def save(mem_dir, payload: dict, state: State | None) -> None:
    """Store the state for the session's next prompt and drop old sessions' files. Never raises."""
    if state is None:
        return
    try:
        f = _file(mem_dir, payload)
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_name(f".{f.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps({**state._asdict(), "lines": sorted(state.lines)}), encoding="utf-8")
        os.replace(tmp, f)
        for p in f.parent.iterdir():
            if time.time() - p.stat().st_mtime > KEEP_S:
                p.unlink()
    except Exception as e:  # noqa: BLE001 — the next prompt prints everything again
        _warn("shown lines not saved", e)


def advance(mem_dir, payload) -> None:
    """Move a stored state on at a prompt that gets no recall: a session may get notices only for hours, and the next
    real prompt would read all of that at once. Never raises."""
    try:
        if (f := _file(mem_dir, payload)) and f.exists():
            save(mem_dir, payload, seen(mem_dir, payload)[1])
    except Exception as e:  # noqa: BLE001
        _warn("shown lines not read", e)


def _scan(path: str, old: State | None) -> State:
    """The state after the transcript's records from `old` on; without one, after its last READ_CAP bytes."""
    with open(path, "rb") as f:
        size = f.seek(0, os.SEEK_END)
        start = old.offset if old else max(0, size - READ_CAP)
        f.seek(start)
        data = f.read()
    records, leaf, pos = {}, None, start  # uuid -> (parent uuid, the line, its end)
    for n, line in enumerate(data.splitlines(keepends=True)):
        pos += len(line)
        if not line.endswith(b"\n") or (n == 0 and start and not old):  # still being written; cut by the cap
            continue
        ids = _ids(line)
        if ids:
            leaf = ids[0]
            records[leaf] = (ids[1], line, pos)

    # up the chain from the last record; what stands above its last assistant record was answered, so it is in context
    uuid, commit, lines, compacted = leaf, None, set(), False
    while uuid in records:
        parent, line, end = records.pop(uuid)  # pop: a damaged chain cannot loop
        compacted = b'"subtype":"compact_boundary"' in line or b'"isCompactSummary":true' in line
        if commit is None and (compacted or (b'"type":"assistant"' in line and _record(line).get("type") == "assistant")):
            commit = State(end, uuid, frozenset())
        if compacted:
            break
        if commit and b" semantic recall (" in line:
            lines.update(_printed(_record(line)))
        uuid = parent
    if leaf is None:  # nothing new
        return old or State(start, None, frozenset())
    if old and not compacted and uuid == old.head:
        lines |= old.lines
    # unanswered so far: the same part is scanned again next time, from the record the chain came out at
    at = commit or State(start, uuid, frozenset())
    return at._replace(lines=frozenset(lines))


def _ids(line: bytes) -> tuple[str, str | None] | None:
    """(uuid, parentUuid) of a record of the main conversation, else None. Parsing every record would take the hook's
    whole time allowance, so the usual shape is read from the bytes: a quote inside a JSON string is escaped, so
    these keys match only as keys."""
    if b'"parentUuid":' not in line:
        return None
    head = re.match(rb'\{"parentUuid":(?:"([^"\\]+)"|null),"isSidechain":(true|false),', line)
    if head and line.count(b'"uuid":"') == 1:
        if head[2] == b"true":
            return None
        i = line.index(b'"uuid":"') + 8
        return line[i:line.index(b'"', i)].decode(), head[1].decode() if head[1] else None
    r = _record(line)
    ok = isinstance(r.get("uuid"), str) and isinstance(r.get("parentUuid"), str | None) and not r.get("isSidechain")
    return (r["uuid"], r.get("parentUuid")) if ok else None


def _record(line: bytes) -> dict:
    """The parsed line; {} when it is damaged: the chain breaks there, which forgets the lines above it, while an
    error would repeat on every prompt."""
    try:
        r = json.loads(line)
    except ValueError:
        return {}
    return r if isinstance(r, dict) else {}


def _printed(r: dict) -> set[str]:
    """Digests of the hit lines in a record of this hook's output, as Claude Code put them into the context."""
    a = r.get("attachment")
    if not isinstance(a, dict) or a.get("hookEvent") != "UserPromptSubmit" or not isinstance(a.get("content"), str):
        return set()
    return {digest(ln) for ln in a["content"].replace(OLD_HEADER, HEADER).partition(HEADER)[2].split("\n") if ln.startswith("- ")}
