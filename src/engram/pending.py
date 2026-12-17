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
from pathlib import Path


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


def add(mem_dir, session_id: str, transcript_path: str) -> None:
    """Enqueue (dedup by session_id: Stop fires after every response — the latest entry wins)."""
    if not Path(mem_dir).is_dir():  # a typo'd --dir must not ghost-create a store
        raise FileNotFoundError(f"memory dir does not exist: {mem_dir}")
    q = load(mem_dir)
    # a new entry: a later Stop of the session resets the curator's failed attempts
    q[str(session_id)] = {"transcript_path": str(transcript_path), "ts": time.time()}
    _save(mem_dir, q)


def _save(mem_dir, q: dict) -> None:
    # atomic: a reader racing a write (the Stop hook vs a curator run) must never see a half file, which reads
    # as an empty queue and the next add would then drop every other entry
    # ponytail: no lock across load+save; two writers in the same instant can still lose one update
    f = _file(mem_dir)
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f".pending.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(q, ensure_ascii=False, indent=0), encoding="utf-8")
    os.replace(tmp, f)


def bump(mem_dir, session_ids, give_up: int) -> list[str]:
    """Count one failed curator attempt on each given queued session; a session reaching `give_up` attempts is
    dropped from the queue. Returns the dropped ids."""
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


def clear(mem_dir, session_ids=None) -> int:
    """Drop the given session ids (or everything). Returns how many were removed."""
    q = load(mem_dir)
    keep = {} if session_ids is None else {k: v for k, v in q.items() if k not in set(session_ids)}
    removed = len(q) - len(keep)
    if removed:
        _save(mem_dir, keep)
    return removed
