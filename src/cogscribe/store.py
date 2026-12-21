"""Local index (numpy .npy + meta.json) and semantic recall over memory/*.md.

Markdown stays the source of truth; this index is a rebuildable secondary (guardrail). For a
few-hundred-note store a dense matrix + one matmul is plenty — no sqlite-vec, no service.
"""
from __future__ import annotations

import atexit
import contextlib
import fcntl
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np

from cogscribe import journal, rejections
from cogscribe.core import INDEX_FILE, note_importance, parse_note, recency_decay, score
from cogscribe.embed import Embedder, model_key
from cogscribe.state import DIRS, state_dir

BODY_HEAD = 500  # chars of body embedded alongside the description
# Index layout version + the rejection-marker regex digest, stamped on every meta.json row: an index from
# older code or another regex is stale, so it rebuilds once (vector reuse embeds only the new rows).
# ponytail: per-row, not a top-level key — meta.json stays a list the previous release can still read.
INDEX_STAMP = f"4:{rejections.REGEX_SHA}"  # 4: note rows carry `retires`
PARTIAL = f"{INDEX_STAMP}:partial"  # the stamp of an unfinished build's rows: reusable, and always stale
BATCH = 4  # texts embedded between two saves: what a killed build loses, and how far a budget can overrun
# (4 texts of the maximum length take ~1.7 s on a loaded laptop; batches of 8 are only ~5% faster per note)
ERROR_FILE = "index-error"  # in the state directory: the last detached build's failure; removed by the next complete build
BUILD_FILE = "index-build"  # in the state directory: the detached build's pid, until it ends by itself; a dead pid = it was killed
HOOK_BUDGET = "10"  # seconds; Claude Code cancels a UserPromptSubmit hook at 30 s and discards its output

# Abstention floor on RAW cosine: drop hits below it so an unrelated query returns nothing rather than
# a confidently-wrong top hit. Conservative by design — bge-m3's relevant/irrelevant cosine bands
# overlap (~0.37–0.45), and false abstention (hiding a real memory) is worse than a weak match, so the
# default sits safely below observed real-hit cosines. A bench-calibrated knob (RESEARCH.md §6).
DEFAULT_FLOOR = "0.35"


def _env_floor() -> float:
    raw = os.environ.get("COGSCRIBE_RELEVANCE_FLOOR", DEFAULT_FLOOR)  # read at use, not frozen at import
    try:
        return float(raw)
    except ValueError as e:
        raise ValueError(f"COGSCRIBE_RELEVANCE_FLOOR must be a number, got {raw!r}") from e


def hook_budget() -> float:
    """Seconds one `cogscribe hook` may take while the index is not ready: the lock wait, the model load and embedding
    together (the hook stops those at nine tenths of it)."""
    raw = os.environ.get("COGSCRIBE_HOOK_BUDGET_S") or HOOK_BUDGET  # read at use
    try:
        return float(raw)
    except ValueError as e:
        raise ValueError(f"COGSCRIBE_HOOK_BUDGET_S must be a number, got {raw!r}") from e


@dataclass
class Hit:
    name: str
    description: str
    type: str
    path: str
    score: float
    relevance: float


def _paths(mem_dir: Path) -> tuple[Path, Path, Path]:
    d = state_dir(mem_dir)
    return d, d / "index.npy", d / "meta.json"


def _iter_notes(mem_dir: Path):
    """Recursive: real stores nest notes (e.g. learnings/). Skip the MEMORY.md index at any level and
    anything under the state directory."""
    mem_dir = Path(mem_dir)
    for p in sorted(mem_dir.rglob("*.md")):
        if p.name == INDEX_FILE or not DIRS.isdisjoint(p.relative_to(mem_dir).parts):
            continue
        yield p


def _embed_text(note) -> str:
    return f"{note.name}. {note.description}\n{note.body[:BODY_HEAD]}".strip()


def _atomic_write(path: Path, write) -> None:
    """Write via a temp file + os.replace so a concurrent reader never sees a torn/half-written file."""
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        write(f)
    os.replace(tmp, path)


@contextmanager
def _lock(mem_dir: Path, deadline: float | None = None):
    """Exclusive flock serializing rebuilds — two concurrent first-recall rebuilds would otherwise
    each load the (heavy) model and race their writes. Yields True once held; with a `deadline`
    (time.monotonic), False when another process still holds it then. POSIX-only (fcntl); Windows isn't a target."""
    d = state_dir(mem_dir)
    d.mkdir(parents=True, exist_ok=True)
    with open(d / ".lock", "w") as f:  # closing it releases the flock
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | (0 if deadline is None else fcntl.LOCK_NB))
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    yield False
                    return
                time.sleep(0.05)
        yield True


def build_index(mem_dir) -> int:
    """(Re)build the index over `mem_dir` (full rebuild, atomic writes). Raises if the dir is missing."""
    mem_dir = Path(mem_dir)
    if not mem_dir.is_dir():  # a typo'd --dir must error, not auto-create an empty ghost store
        raise FileNotFoundError(f"memory dir does not exist: {mem_dir}")
    with _lock(mem_dir):
        _build(mem_dir, reuse=False)  # explicit `cogscribe index` = full re-embed (escape hatch)
        return sum(1 for m in _load(mem_dir)[1] if m.get("kind") != "rejection")


def _ensure_fresh(mem_dir: Path, deadline: float | None = None) -> bool:
    """Rebuild iff the source drifted. Re-checks staleness after acquiring the lock, so a recall that
    waited behind a concurrent rebuild skips its own (no double model-load, no duplicate work).
    False when `deadline` passed first: what is embedded is saved and a detached process finishes the index
    (none when another process holds the lock: that one is building)."""
    if not _is_stale(mem_dir):
        _clear_error(mem_dir)
        return True
    if not mem_dir.is_dir():  # before _lock — it makes the state directory (would ghost-create the store)
        raise FileNotFoundError(f"memory dir does not exist: {mem_dir}")
    with _lock(mem_dir, deadline) as held:
        if not held:
            return False
        if not _is_stale(mem_dir) or _build(mem_dir, deadline=deadline):
            _clear_error(mem_dir)
            return True
    _spawn_finish(mem_dir)  # after the lock is free
    return False


def _clear_error(mem_dir: Path) -> None:
    """The index matches the store: whatever failed before is over (the hook reads the error before recall)."""
    with contextlib.suppress(OSError):
        (state_dir(mem_dir) / ERROR_FILE).unlink(missing_ok=True)


def _spawn_finish(mem_dir: Path) -> None:
    """Start `cogscribe index --resume` detached: it outlives the hook. A failure to start is recorded in ERROR_FILE."""
    d = os.path.abspath(mem_dir)  # not resolved: index rows carry the path as the hook spells it
    try:
        # -P as in auto.maybe_spawn: the hook's cwd (the session's project) never lands on sys.path
        p = subprocess.Popen([sys.executable, "-P", "-m", "cogscribe.cli", "index", "--resume", "--dir", d],
                             start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, close_fds=True)
        (state_dir(mem_dir) / BUILD_FILE).write_text(str(p.pid), encoding="utf-8")
    except Exception as e:  # noqa: BLE001 — the hook still prints its hits; the failure shows on the next prompt
        _record_failure(mem_dir, "spawn: ", e)


def _record_failure(mem_dir: Path, what: str, e: BaseException) -> None:
    line = f"{journal.utc_now()} {what}{type(e).__name__}: {' '.join(str(e).split())}"[:300]
    journal.record_error(state_dir(mem_dir) / ERROR_FILE, line, "index")


def resume_index(mem_dir) -> int:
    """`cogscribe index --resume`: finish or refresh the index, embedding only what is missing (the hook starts it
    detached). A failure is recorded in ERROR_FILE, which `cogscribe hook` shows; returns the exit code. BUILD_FILE goes
    in both cases: one left behind with a dead pid is a build that was killed or never got here."""
    mem_dir = Path(mem_dir)
    try:
        _ensure_fresh(mem_dir)
        (state_dir(mem_dir) / BUILD_FILE).unlink(missing_ok=True)
        return 0
    except BaseException as e:  # a Rust panic from the embedder is a BaseException
        if mem_dir.is_dir():  # a missing store gets no ghost state directory
            _record_failure(mem_dir, "", e)
            if journal.read_error(state_dir(mem_dir) / ERROR_FILE):  # not written (a full disk): the dead pid still tells
                (state_dir(mem_dir) / BUILD_FILE).unlink(missing_ok=True)
        else:
            print(f"cogscribe index: {e}", file=sys.stderr)
        if isinstance(e, (KeyboardInterrupt, SystemExit)):
            raise
        return 1


def _text_key(text: str) -> str:
    """Reuse key for a note's vector: the embedder (embed.model_key) + the exact embedded text — an edit or a model
    switch changes it, so a stale vector is never reused."""
    return hashlib.sha256(f"{model_key()}\0{text}".encode()).hexdigest()


def _row_sha(row) -> str:
    return hashlib.sha256(np.ascontiguousarray(row, dtype=np.float32).tobytes()).hexdigest()[:16]


def _old_vectors(mem_dir: Path) -> dict:
    """{text key: vector} from the current index; {} if it's missing, corrupt or predates keys.
    A key gets its vector by the digest recorded next to it, not by position: index.npy and meta.json are two
    files, and a process killed between their writes leaves a pair from two saves, whose common rows stay good."""
    try:
        mat, meta = _load(mem_dir)
        by_sha = {_row_sha(row): row for row in mat}
        return {m["key"]: by_sha[m["vsha"]] for m in meta if "key" in m and m.get("vsha") in by_sha}
    except Exception:  # noqa: BLE001 — a rebuildable cache: any unreadable state means "embed afresh"
        return {}


def _build(mem_dir: Path, reuse: bool = True, deadline: float | None = None) -> bool:
    """Embed what is missing, BATCH texts at a time, saving after each batch: a build that is killed or runs into
    `deadline` (time.monotonic; then False) loses at most the batch in flight, the next one reuses the rest."""
    # stat() BEFORE reading/embedding: an edit landing during the multi-second embed then differs
    # from the recorded fingerprint, so the next staleness check catches it (edit-during-rebuild race).
    snap = [(p.stat(), parse_note(p)) for p in _iter_notes(mem_dir)]
    # One row per note, plus one per rejection line (kind 'rejection', excluded from normal recall).
    rows_src = []  # (stat, note, embedded text, rejection line or None)
    for st, n in snap:
        rows_src.append((st, n, _embed_text(n), None))
        rows_src += [(st, n, f"{n.name}: {line}", line) for line in rejections.lines(n)]
    keys = [_text_key(t) for _, _, t, _ in rows_src]
    state_dir(mem_dir).mkdir(parents=True, exist_ok=True)

    # Incremental: embed only new/changed notes (a full ~300-note embed takes ~40 s).
    old = _old_vectors(mem_dir)
    vecs = dict(old) if reuse else {}
    # A full re-embed of an index that has every row leaves it in place until the end, and one that lacks some keeps
    # the old rows in its partial saves: killed or failing, it must not cost recall the vectors it had.
    whole = all(k in old for k in keys)
    todo = list({k: t for k, (_, _, t, _) in zip(keys, rows_src) if k not in vecs}.items())
    took = 0.0  # the last batch's time: the next one starts only if it should end before the deadline
    for i in range(0, len(todo), BATCH):
        t0 = time.monotonic()
        if deadline is not None and t0 + took >= deadline:
            _save(mem_dir, rows_src, keys, {**old, **vecs}, PARTIAL)
            return False
        batch = todo[i:i + BATCH]
        vecs.update(zip([k for k, _ in batch], Embedder().encode([t for _, t in batch])))
        took = time.monotonic() - t0
        if i + BATCH < len(todo) and not whole:
            _save(mem_dir, rows_src, keys, {**old, **vecs}, PARTIAL)
    _save(mem_dir, rows_src, keys, vecs, INDEX_STAMP)
    _clear_error(mem_dir)
    return True


def _save(mem_dir: Path, rows_src, keys, vecs: dict, stamp: str) -> None:
    """Write the rows that have a vector, each file atomically. ponytail: the whole index on every batch (about
    20 ms for 300 notes); append-only shards if stores grow to many thousands."""
    have = [(src, k) for src, k in zip(rows_src, keys) if k in vecs]
    mat = np.stack([vecs[k] for _, k in have]).astype(np.float32) if have else np.zeros((0, 1024), dtype=np.float32)
    meta = []
    for ((st, n, text, line), key), row in zip(have, mat):
        updated = n.updated or date.fromtimestamp(st.st_mtime)
        meta.append({
            "path": str(n.path),
            "name": n.name,
            "description": n.description if line is None else line,
            "type": n.type,
            "importance": note_importance(n),
            "updated": updated.isoformat(),
            # A rejection row reads as invalidated to a release without `kind`, whose recall skips it, so an
            # older binary on an upgraded index never prints it as a hit (new code selects rows by `kind`).
            "invalidated": bool(n.invalidated_by) or line is not None,
            "mtime_ns": st.st_mtime_ns,
            "size": st.st_size,
            "key": key,
            "vsha": _row_sha(row),
            "v": stamp,
            **({} if line is None else {"kind": "rejection", "text": text}),
            **({"retires": n.retires} if line is None and n.retires else {}),  # the hook's retired-id suffix
        })
    _, npy, metaf = _paths(mem_dir)
    _atomic_write(npy, lambda f: np.save(f, mat))
    _atomic_write(metaf, lambda f: f.write(json.dumps(meta, ensure_ascii=False, indent=0).encode("utf-8")))


def _load(mem_dir: Path):
    _, npy, metaf = _paths(mem_dir)
    if not npy.exists() or not metaf.exists():
        raise FileNotFoundError(f"No cogscribe index under {mem_dir}; run `cogscribe index --dir {mem_dir}` first.")
    return np.load(npy), json.loads(metaf.read_text())


def _load_matching(mem_dir: Path) -> tuple[np.ndarray, list, bool]:
    """(matrix, rows, whole): _load() while another process may be saving. The pair is two renames, so one that does
    not match is read again; after that only rows matching their vector's digest are returned and whole is False,
    as for files that are missing or unreadable (no rows)."""
    mat, meta, ok = np.zeros((0, 1024), dtype=np.float32), [], []
    for _ in range(5):
        try:
            mat, meta = _load(mem_dir)
            ok = [i for i, m in enumerate(meta[:len(mat)]) if m.get("vsha") == _row_sha(mat[i])]
        except (OSError, ValueError, EOFError):
            return np.zeros((0, 1024), dtype=np.float32), [], False
        if len(ok) == len(meta) == len(mat):
            return mat, meta, True
        time.sleep(0.02)
    return mat[ok], [meta[i] for i in ok], False


def _fingerprint(mem_dir: Path) -> dict:
    fp = {}
    for p in _iter_notes(mem_dir):
        st = p.stat()
        fp[str(p)] = [st.st_mtime_ns, st.st_size]
    return fp


def _is_stale(mem_dir: Path) -> bool:
    """Rebuild when the source drifts. Compares each note's (mtime_ns, size) to the index, so adds,
    deletes, edits AND renames (which preserve count + mtime, missed by an mtime>index check) all catch.
    An index.npy that is damaged or from another save is stale too, else recall would go quiet for good."""
    _, npy, metaf = _paths(mem_dir)
    if not npy.exists() or not metaf.exists():
        return True
    try:
        meta = json.loads(metaf.read_text())
    except (ValueError, OSError):
        return True
    if any(m.get("v") != INDEX_STAMP for m in meta):  # older layout or marker regex: rebuild once
        return True
    recorded = {m["path"]: [m.get("mtime_ns"), m.get("size")] for m in meta}
    return (recorded != _fingerprint(mem_dir) or not _load_matching(mem_dir)[2]
            or _other_model(meta))


def _other_model(meta) -> bool:
    """True when these rows, of notes unchanged on disk, were embedded by another model: a query must never be scored
    against them. One save holds one model's rows, so the first speaks for all. In a partial save that can be a
    rejection row, which carries its own embedded text."""
    if not meta:
        return False
    m = meta[0]
    return m.get("key") != _text_key(m.get("text") or _embed_text(parse_note(Path(m["path"]))))


class Hits(list):
    """recall's result: a plain list of Hit, plus the query's raw cosine with every index row, so the hook
    ranks the rejection rows without embedding the prompt twice. `building`: (done, total) notes when the index
    is not complete yet, else None. `skipped`: nothing was searched, the model had not loaded in time.
    `query`: the prompt's vector, for relevance.select."""

    def __init__(self, hits=(), cos=None, meta=(), building=None, skipped=False, query=None):
        super().__init__(hits)
        self.cos = np.zeros(0, dtype=np.float32) if cos is None else cos
        self.meta = list(meta)
        self.building = building
        self.skipped = skipped
        self.query = query

    def only(self, hits) -> Hits:
        """The same search with fewer hits."""
        return Hits(hits, self.cos, self.meta, self.building, self.skipped, self.query)

    def rejections(self) -> list[tuple[float, dict]]:
        """(raw cosine, row) for each rejection row."""
        return [(float(self.cos[i]), m) for i, m in enumerate(self.meta) if m.get("kind") == "rejection"]


def _encode_by(query: str, deadline: float):
    """The query's vector, or None when the model has not loaded by `deadline`: a cold load can take longer than
    Claude Code lets a prompt hook run. Loading releases the GIL, so this thread keeps the time."""
    box = []

    def work():
        try:
            box.append(Embedder().encode([query])[0])
        except BaseException as e:  # noqa: BLE001 — raised again below, in the caller's thread
            box.append(e)

    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(max(0.0, deadline - time.monotonic()))
    if not box:
        atexit.register(_leave, t)
        return None
    if isinstance(box[0], BaseException):
        raise box[0]
    return box[0]


def _leave(t: threading.Thread) -> None:
    """End the process without tearing down a model that is still loading in t (native code; a crash would turn the
    hook's exit 0 into a failure)."""
    if t.is_alive():
        sys.stdout.flush()
        os._exit(0)


def recall(mem_dir, query: str, k: int | None = 5, now: date | None = None, floor: float | None = None,
           deadline: float | None = None) -> Hits:
    """Return top-k L2 hits (id + description, NOT bodies; k=None: all) ranked by recency×importance×relevance.
    Auto-rebuilds the index first if the markdown source has drifted (added/edited/deleted notes).
    Abstains (drops hits below `floor` raw cosine) so an unrelated query returns [] not a wrong hit.
    Rejection rows never rank as hits; `Hits.rejections()` scores them against the query.
    With a `deadline` (time.monotonic; the prompt hook) an index not ready by then is searched as far as it is
    built, and `Hits.building` says how far; a detached process finishes it."""
    now = now or date.today()
    floor = _env_floor() if floor is None else floor
    mem_dir = Path(mem_dir)
    q, loaded = None, True
    if deadline is not None and _is_stale(mem_dir) and [parse_note(p) for p in _iter_notes(mem_dir)]:
        # The notes are parsed above, before the model loads: a bad one is named even when the model is missing or
        # slow. Then the query: the model load counts against the budget, not after it.
        q = _encode_by(query, deadline)
        loaded = q is not None
    if loaded:
        fresh = _ensure_fresh(mem_dir, deadline)  # raises FileNotFoundError on a nonexistent dir — no ghost store
    else:
        with _lock(mem_dir, 0.0) as held:
            fresh = False
        if held:  # nobody is building: hand it over
            _spawn_finish(mem_dir)
    mat, meta, whole = _load_matching(mem_dir)
    if fresh and not whole:  # damaged since the check above: say so, never answer "nothing relevant"
        raise RuntimeError(f"the index under {mem_dir} is unreadable or does not match itself")
    building = None
    if not fresh:  # rows of notes deleted or edited since (an invalidated one, say) are not served
        fp = _fingerprint(mem_dir)
        keep = [i for i, m in enumerate(meta) if fp.get(m["path"]) == [m["mtime_ns"], m["size"]]]
        mat, meta = mat[keep], [meta[i] for i in keep]
        if _other_model(meta):
            mat, meta = mat[:0], []
        building = (sum(1 for m in meta if m.get("kind") != "rejection"), len(fp))
    if not meta or not loaded:
        return Hits(building=building, skipped=not loaded)

    if q is None:
        q = Embedder().encode([query])[0]
    cos = mat @ q  # both L2-normalized → dot product is cosine
    notes = [i for i, m in enumerate(meta) if m.get("kind") != "rejection"]
    if not notes:
        return Hits([], cos, meta, building)

    # Generative Agents min-max normalize each component to [0,1] before the weighted sum. Raw cosine
    # for related text sits in a compressed band (~0.4–0.7), so without this the importance/recency
    # terms would dominate ranking (note-type would outrank query match). Normalizing gives relevance
    # its full dynamic range; importance/recency stay honest tiebreakers. `relevance` on the Hit keeps
    # the raw cosine (interpretable); scoring uses the normalized value.
    lo, hi = float(cos[notes].min()), float(cos[notes].max())
    rng = hi - lo

    hits = []
    for i in notes:
        m = meta[i]
        if m.get("invalidated"):  # superseded by a curator INVALIDATE — never surface it
            continue
        rel_norm = (float(cos[i]) - lo) / rng if rng > 1e-9 else 1.0
        rec = recency_decay(date.fromisoformat(m["updated"]), now)
        hits.append(
            Hit(
                name=m["name"],
                description=m["description"],
                type=m["type"],
                path=m["path"],
                relevance=float(cos[i]),
                score=score(rel_norm, m["importance"], rec),
            )
        )
    hits = [h for h in hits if h.relevance >= floor]  # abstention: drop weakly-related notes
    hits.sort(key=lambda h: h.score, reverse=True)
    return Hits(hits[:k], cos, meta, building, query=q)
