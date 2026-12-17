"""Pending-store: the Stop hook enqueues finished sessions; the /engram-curate skill drains the queue, run by hand
or by `engram curate auto` (auto.py), which the Stop hook starts detached.

The queue is derived state under `.engram/` (like the index) — never a note, never committed. The hook
only RECORDS the session (fast, no LLM call); adjudication stays in the skill, offline —
this is the "strict superset of the manual flow": same curation path, auto-fed instead of hand-fed.
"""
from __future__ import annotations

import json
import os
import time
from contextlib import contextmanager
from pathlib import Path

from engram import journal

LOCK = ".engram/pending.lock"  # flock around every load-modify-save: the Stop hook's add vs the curator's clear/bump
LOCK_WAIT_S = 5.0  # writers hold it for milliseconds; past this the write fails loud (TimeoutError)


def _file(mem_dir) -> Path:
    return Path(mem_dir) / ".engram" / "pending.json"


def load(mem_dir) -> dict:
    """{session_id: {transcript_path, ts[, attempts]}}. A corrupt queue reads as empty — hook resilience beats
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
            raise TimeoutError(f"queue busy: {d / LOCK} held for {LOCK_WAIT_S:g} s")
        yield


def add(mem_dir, session_id: str, transcript_path: str) -> None:
    """Enqueue (dedup by session_id: Stop fires after every response — the latest entry wins)."""
    if not Path(mem_dir).is_dir():  # a typo'd --dir must not ghost-create a store
        raise FileNotFoundError(f"memory dir does not exist: {mem_dir}")
    with _locked(mem_dir):
        q = load(mem_dir)
        # a new entry: a later Stop of the session resets the curator's failed attempts
        q[str(session_id)] = {"transcript_path": str(transcript_path), "ts": time.time()}
        _save(mem_dir, q)


def _save(mem_dir, q: dict) -> None:
    # atomic: a reader racing a write (the Stop hook vs a curator run) must never see a half file, which reads
    # as an empty queue and the next add would then drop every other entry
    f = _file(mem_dir)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f".pending.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(q, ensure_ascii=False, indent=0), encoding="utf-8")
    os.replace(tmp, f)


def bump(mem_dir, session_ids, give_up: int) -> list[str]:
    """Count one failed curator attempt on each given queued session; a session reaching `give_up` attempts is
    dropped from the queue. Returns the dropped ids."""
    with _locked(mem_dir):
        q = load(mem_dir)
        dropped = []
        for sid in session_ids:
            if not isinstance(q.get(sid), dict):
                continue
            q[sid]["attempts"] = int(q[sid].get("attempts") or 0) + 1
            if q[sid]["attempts"] >= give_up:
                del q[sid]
                dropped.append(sid)
        _save(mem_dir, q)
        return dropped


def clear(mem_dir, session_ids=None, before: float | None = None) -> int:
    """Drop the given session ids (or everything); with `before`, only entries queued (ts) at or before it, so a
    session a new Stop re-queued after that stays. Returns how many were removed."""
    def drop(v) -> bool:
        return before is None or not isinstance(v, dict) or float(v.get("ts") or 0) <= before

    with _locked(mem_dir):
        q = load(mem_dir)
        ids = set(q) if session_ids is None else set(session_ids)
        keep = {k: v for k, v in q.items() if k not in ids or not drop(v)}
        removed = len(q) - len(keep)
        if removed:
            _save(mem_dir, keep)
        return removed
