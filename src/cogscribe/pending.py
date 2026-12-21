"""Pending-store: the Stop hook enqueues finished sessions; the /cogscribe-curate skill drains the queue, run by hand
or by `cogscribe curate auto` (auto.py), which the Stop hook starts detached.

The queue is derived state in the state directory (state.py; like the index) — never a note, never committed. The hook
only RECORDS the session (fast, no LLM call); adjudication stays in the skill, offline —
this is the "strict superset of the manual flow": same curation path, auto-fed instead of hand-fed.

Next to the queue, `curated.json` holds how far automatic runs have read each session (auto.py): session id ->
{offset: the first unread transcript byte (a line start), ts, transcript_path; fails, end: failed runs over the part
offset..end; run: a run in progress holds the part, ack: its curator cleared the session}.
"""
from __future__ import annotations

import json
import os
import time
from contextlib import contextmanager
from pathlib import Path

from cogscribe import journal
from cogscribe.state import state_dir

LOCK = "pending.lock"  # in the state directory; flock around every load-modify-save of both files: the Stop hook vs the curator
LOCK_WAIT_S = 5.0  # writers hold it for milliseconds; past this the write fails loud (TimeoutError)


def _file(mem_dir, name: str = "pending") -> Path:
    return state_dir(mem_dir) / f"{name}.json"


def load(mem_dir) -> dict:
    """{session_id: {transcript_path, ts}}. A corrupt queue reads as empty — hook resilience beats
    strictness here (the queue is rederivable convenience, not curated data)."""
    f = _file(mem_dir)
    try:
        q = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except (ValueError, OSError):
        return {}
    return q if isinstance(q, dict) else {}


@contextmanager
def _locked(mem_dir):
    d = Path(mem_dir)
    if not d.is_dir():  # nothing to modify (clear on a missing store); add refuses before this
        yield
        return
    with journal.store_lock(d, LOCK_WAIT_S, LOCK) as held:
        if not held:
            raise TimeoutError(f"queue busy: {state_dir(d) / LOCK} held for {LOCK_WAIT_S:g} s")
        yield


def add(mem_dir, session_id: str, transcript_path: str) -> None:
    """Enqueue (dedup by session_id: Stop fires after every response — the latest entry wins)."""
    if not Path(mem_dir).is_dir():  # a typo'd --dir must not ghost-create a store
        raise FileNotFoundError(f"memory dir does not exist: {mem_dir}")
    with _locked(mem_dir):
        q = load(mem_dir)
        q[str(session_id)] = {"transcript_path": str(transcript_path), "ts": time.time()}
        _save(mem_dir, q)


def _save(mem_dir, q: dict, name: str = "pending") -> None:
    # atomic: a reader racing a write (the Stop hook vs a curator run) must never see a half file, which reads
    # as an empty queue and the next add would then drop every other entry
    f = _file(mem_dir, name)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f".{name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(q, ensure_ascii=False, indent=0), encoding="utf-8")
    os.replace(tmp, f)


def progress(mem_dir) -> dict:
    """curated.json. A corrupt one reads as empty (the sessions are read again from their start, the curator's NOOP
    handles it); an unreadable one raises, since a save over it would lose every session's progress."""
    try:
        c = json.loads(_file(mem_dir, "curated").read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}
    return {k: v for k, v in c.items() if isinstance(v, dict)} if isinstance(c, dict) else {}


@contextmanager
def progress_update(mem_dir):
    """Load-modify-save of curated.json under the queue lock: yields the dict to change."""
    with _locked(mem_dir):
        c = progress(mem_dir)
        yield c
        _save(mem_dir, c, "curated")


def clear(mem_dir, session_ids=None, before: float | None = None) -> int:
    """Drop the given session ids (or everything); with `before`, only entries queued (ts) at or before it, so a
    session a new Stop re-queued after that stays. A session whose part an automatic run holds is not dropped by a
    clear with `before`: the clear whose `before` is that run's start acknowledges the part, and the run decides (more
    text may be unread). Returns how many were removed or acknowledged."""
    def drop(v) -> bool:
        return before is None or not isinstance(v, dict) or float(v.get("ts") or 0) <= before

    with _locked(mem_dir):
        q = load(mem_dir)
        ids = set(q) if session_ids is None else set(session_ids)
        acked = []
        if before is not None:
            c = progress(mem_dir)
            held = {i for i in ids if c.get(i, {}).get("run") is not None}
            if acked := [i for i in held if c[i]["run"] == before]:
                for i in acked:
                    c[i]["ack"] = True
                _save(mem_dir, c, "curated")
            ids -= held
        keep = {k: v for k, v in q.items() if k not in ids or not drop(v)}
        removed = len(q) - len(keep)
        if removed:
            _save(mem_dir, keep)
        return removed + len(acked)
