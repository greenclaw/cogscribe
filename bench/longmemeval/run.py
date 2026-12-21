"""LongMemEval-S session retrieval with the embedding model Cogscribe uses, next to a plain BM25.

    uv run python bench/longmemeval/run.py selftest
    uv run python bench/longmemeval/run.py tables                                    # README tables from results/
    uv run python bench/longmemeval/run.py speed int8-user-one --data D.json --cache C.sqlite   # projected hours
    uv run python bench/longmemeval/run.py run bm25 int8-user-one --data D.json --cache C.sqlite

bge-m3 on raw sessions, not Cogscribe's shipped path. No language model is called.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
RESULTS = HERE / "results"
DATA_SHA256 = "d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442"
CHUNK_TOKENS = 500  # fixed before the first scored run; below the embedder's 512 window, no overlap
THREADS = 8

# name -> (row label, model or None for BM25, turns, chunked)
CONFIGS = {
    "bm25": ("BM25, all turns, one document per session", None, "all", False),
    "int8-user-one": ("bge-m3 int8, user turns, one vector", "int8", "user", False),
    "int8-user-chunks": ("bge-m3 int8, user turns, best chunk", "int8", "user", True),
    "int8-all-one": ("bge-m3 int8, all turns, one vector", "int8", "all", False),
    "int8-all-chunks": ("bge-m3 int8, all turns, best chunk", "int8", "all", True),
    "fp32-user-one": ("bge-m3 fp32, user turns, one vector", "fp32", "user", False),
    "fp32-user-chunks": ("bge-m3 fp32, user turns, best chunk", "fp32", "user", True),
    "fp32-all-one": ("bge-m3 fp32, all turns, one vector", "fp32", "all", False),
    "fp32-all-chunks": ("bge-m3 fp32, all turns, best chunk", "fp32", "all", True),
}


# --- ranking and metrics (stdlib only, so `tables` needs neither the data nor a model) ---

def gold_ranks(session_ids: list[str], scores: list[float], gold: list[str]) -> list[int | None]:
    """1-based rank of each gold session among the distinct session ids, best score first (ties: haystack order).
    A session with several documents (chunks, or an id listed twice) counts at its best one."""
    order = sorted(range(len(scores)), key=lambda i: -scores[i])
    ranked = list(dict.fromkeys(session_ids[i] for i in order))
    pos = {s: n for n, s in enumerate(ranked, 1)}
    return [pos.get(g) for g in dict.fromkeys(gold)]


def hit(ranks: list[int | None], k: int, strict: bool) -> bool:
    found = [r is not None and r <= k for r in ranks]
    return bool(found) and (all(found) if strict else any(found))


def wilson(x: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    p = x / n
    mid = p + z * z / (2 * n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (mid - half) / (1 + z * z / n), (mid + half) / (1 + z * z / n)


def cell(rows: list[dict], k: int, strict: bool) -> str:
    x, n = sum(hit(r["gold_ranks"], k, strict) for r in rows), len(rows)
    lo, hi = wilson(x, n)
    return f"{x / n:.1%} ({x}/{n}; {lo * 100:.1f}-{hi * 100:.1f})"


def table(results: list[dict], head: list[str], cols: list[tuple[int, bool]], answerable_only: bool) -> str:
    out = ["| " + " | ".join(["Configuration", *head]) + " |", "|---" * (len(head) + 1) + "|"]
    for res in results:
        rows = [q for q in res["questions"] if not (answerable_only and q["abstention"])]
        out.append("| " + " | ".join([CONFIGS[res["config"]][0], *(cell(rows, k, s) for k, s in cols)]) + " |")
    return "\n".join(out)


def tables() -> str:
    res = [json.loads(p.read_text()) for name in CONFIGS if (p := RESULTS / f"{name}.json").exists()]
    main = table(res, ["any-hit@5", "any-hit@10", "strict@5", "strict@10"],
                 [(5, False), (10, False), (5, True), (10, True)], True)
    all500 = table(res, ["any-hit@5", "any-hit@10"], [(5, False), (10, False)], False)
    return (f"**470 answerable questions** (share, count, 95% Wilson interval in percent)\n\n{main}\n\n"
            f"**All 500 questions** (the 30 `_abs` ones scored against their listed sessions, as MemPalace does)"
            f"\n\n{all500}")


def write_tables() -> None:
    readme = HERE / "README.md"
    begin, end = "<!-- tables -->", "<!-- /tables -->"
    text = readme.read_text()
    head, rest = text.split(begin, 1)
    readme.write_text(f"{head}{begin}\n{tables()}\n{end}{rest.split(end, 1)[1]}")


def selftest() -> None:
    ids = [f"s{i}" for i in range(20)]
    scores = [float(20 - i) for i in range(20)]  # s0 ranks first
    one = gold_ranks(ids, scores, ["s2"])
    half = gold_ranks(ids, scores, ["s1", "s11"])
    none = gold_ranks(ids, scores, ["s15"])
    assert (one, half, none) == ([3], [2, 12], [16])
    assert [hit(one, 5, False), hit(one, 5, True)] == [True, True]
    assert [hit(half, 5, False), hit(half, 5, True), hit(half, 10, True), hit(half, 12, True)] == [1, 0, 0, 1]
    assert not any(hit(none, k, s) for k in (5, 10) for s in (False, True))
    # a gold session with no document (absent from what was searched) has no rank and is never found
    absent = gold_ranks(ids, scores, ["s0", "gone"])
    assert absent == [1, None] and hit(absent, 5, False) and not hit(absent, 20, True)
    # chunks: a session scores as its best one and counts once
    assert gold_ranks(["a", "a", "b", "b"], [0.1, 0.9, 0.5, 0.4], ["b", "a"]) == [2, 1]
    assert bm25("red fox", ["a dog", "the red fox", "a fox"])[1] > bm25("red fox", ["a dog", "the red fox", "a fox"])[2]
    lo, hi = wilson(452, 470)
    assert 0.940 < lo < 0.941 and 0.975 < hi < 0.976, (lo, hi)
    print("selftest ok")


# --- retrieval ---

def tokens(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.lower())


def bm25(query: str, docs: list[str], k1: float = 1.2, b: float = 0.75, tok=tokens) -> list[float]:
    """Okapi BM25: lowercased runs of letters and digits, no stemming, no stop words."""
    tfs = [Counter(tok(d)) for d in docs]
    lens = [sum(t.values()) for t in tfs]
    avg = sum(lens) / len(lens) or 1.0
    scores = [0.0] * len(docs)
    for term in set(tok(query)):
        df = sum(term in t for t in tfs)
        idf = math.log(1 + (len(docs) - df + 0.5) / (df + 0.5))
        for i, t in enumerate(tfs):
            if f := t[term]:
                scores[i] += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * lens[i] / avg))
    return scores


def load(path: Path) -> list[dict]:
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != DATA_SHA256:
        sys.exit(f"{path.name}: not the pinned data set (sha256 differs)")
    return json.loads(raw)


def documents(q: dict, turns: str) -> tuple[list[str], list[str]]:
    """(session ids, texts). No dates, no role tags. A session without a turn of the wanted role is left out."""
    ids, texts = [], []
    for sid, session in zip(q["haystack_session_ids"], q["haystack_sessions"], strict=True):
        text = "\n".join(t["content"] for t in session if turns == "all" or t["role"] == "user")
        if text.strip():
            ids.append(sid)
            texts.append(text)
    return ids, texts


class Vectors:
    """One model per process, read-only use of cogscribe.embed; every distinct text is embedded once and kept in SQLite."""

    def __init__(self, model: str, cache: Path):
        from cogscribe import embed  # first: it sets the telemetry opt-outs

        chosen = next(m for m in embed.MODELS if m.name == model)
        import onnxruntime as ort
        from tokenizers import Tokenizer

        # ponytail: private hook - active() prefers a cached fp32 and has no public switch to int8
        embed._chosen[""] = chosen
        if embed.active() != chosen or not embed._cached(chosen):
            sys.exit(f"{model} is not the active, cached model (is COGSCRIBE_EMBED_REPO set?)")
        session = ort.InferenceSession

        def capped(path, **kw):
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = THREADS
            opts.inter_op_num_threads = 1
            return session(path, sess_options=opts, **kw)

        ort.InferenceSession = capped
        self.embedder = embed.Embedder()
        ort.InferenceSession = session
        self.key = chosen.key
        self.batch = chosen.batch
        tok = Tokenizer.from_file(embed._resolve()[1])
        tok.truncation = None
        tok.padding = None
        self.tok = tok.compile()
        self.db = sqlite3.connect(cache, timeout=60)
        self.db.execute("CREATE TABLE IF NOT EXISTS v (k BLOB PRIMARY KEY, v BLOB)")
        self._chunks: dict[str, list[str]] = {}
        self._lens: dict[str, int] = {}

    def chunks(self, text: str) -> list[str]:
        if text not in self._chunks:
            # tokenizers 1.x gives no offsets: pack whole words (with the space before them) by their token counts
            words = [w[i:i + CHUNK_TOKENS] for w in re.findall(r"\s*\S+", text)
                     for i in range(0, len(w), CHUNK_TOKENS)]
            parts, size = [""], 0
            for word in words:
                n = self._len(word)
                if parts[-1] and size + n > CHUNK_TOKENS:
                    parts.append("")
                    size = 0
                parts[-1] += word
                size += n
            self._chunks[text] = [text] if len(parts) < 2 else parts
        return self._chunks[text]

    def _len(self, word: str) -> int:
        if word not in self._lens:
            self._lens[word] = len(self.tok.encode(word, add_special_tokens=False))
        return self._lens[word]

    def _k(self, text: str) -> bytes:
        return hashlib.sha256(f"{self.key}\0{text}".encode()).digest()

    def missing(self, texts) -> list[str]:
        have = {k for (k,) in self.db.execute("SELECT k FROM v")}
        return [t for t in dict.fromkeys(texts) if self._k(t) not in have]

    def embed(self, texts, label: str = "") -> float:
        """Cache the vectors of texts; saved batch by batch, so a stopped run continues. Returns seconds spent."""
        todo = sorted(self.missing(texts), key=len)  # fp32 pads a batch to its longest text
        start = last = time.monotonic()
        chars, done = sum(map(len, todo)), 0  # shortest first, so the share of texts overstates progress
        step = max(self.batch, 1)
        for i in range(0, len(todo), step):
            part = todo[i:i + step]
            vecs = self.embedder.encode(part)
            with self.db:
                self.db.executemany("INSERT OR REPLACE INTO v VALUES (?, ?)",
                                    [(self._k(t), v.tobytes()) for t, v in zip(part, vecs)])
            done += sum(map(len, part))
            if label and time.monotonic() - last > 60:
                last = time.monotonic()
                print(f"  {label}: {i + len(part)}/{len(todo)} texts, {done}/{chars} chars, "
                      f"{(last - start) / 60:.0f} min", flush=True)
        return time.monotonic() - start

    def get(self, texts: list[str]):
        import numpy as np

        return np.stack([np.frombuffer(
            self.db.execute("SELECT v FROM v WHERE k = ?", (self._k(t),)).fetchone()[0], dtype=np.float32)
            for t in texts])


def units(v: Vectors, q: dict, turns: str, chunked: bool) -> tuple[list[str], list[str]]:
    ids, texts = documents(q, turns)
    if not chunked:
        return ids, texts
    pairs = [(sid, c) for sid, t in zip(ids, texts) for c in v.chunks(t)]
    return [p[0] for p in pairs], [p[1] for p in pairs]


def run(name: str, data: list[dict], cache: Path) -> None:
    _, model, turns, chunked = CONFIGS[name]
    start = time.monotonic()
    v = Vectors(model, cache) if model else None
    if v:
        texts = [t for q in data for t in (q["question"], *units(v, q, turns, chunked)[1])]
        print(f"{name}: {len(v.missing(texts))} texts not in the cache", flush=True)
        v.embed(texts, name)
    rows = []
    for q in data:
        if v:
            ids, texts = units(v, q, turns, chunked)
            scores = (v.get(texts) @ v.get([q["question"]])[0]).tolist()
        else:
            ids, texts = documents(q, turns)
            scores = bm25(q["question"], texts)
        rows.append({"id": q["question_id"], "type": q["question_type"],
                     "abstention": q["question_id"].endswith("_abs"),
                     "gold_ranks": gold_ranks(ids, scores, q["answer_session_ids"])})
    RESULTS.mkdir(exist_ok=True)
    meta = {"config": name, "data_sha256": DATA_SHA256, "model": v.key if v else None,
            "chunk_tokens": CHUNK_TOKENS if chunked else None, "questions": None}
    body = ",\n".join("  " + json.dumps(r) for r in rows)
    text = json.dumps(meta, indent=1).replace('"questions": null', f'"questions": [\n{body}\n ]')
    (RESULTS / f"{name}.json").write_text(text + "\n")
    print(f"{name}: {len(rows)} questions in {(time.monotonic() - start) / 60:.1f} min", flush=True)


def speed(data: list[dict], cache: Path, model: str, names: list[str]) -> None:
    """Embed the texts of the first 10 questions of each configuration (kept in the cache) and project its full time
    from the seconds per token. Run it on an empty cache for those texts, or the sample is too small to mean much."""
    v = Vectors(model, cache)

    def size(texts) -> int:
        return sum(min(len(v.tok.encode(t).ids), 512) for t in texts)

    for name in names:
        _, _, turns, chunked = CONFIGS[name]
        sample = v.missing([t for q in data[:10] for t in units(v, q, turns, chunked)[1]])
        seconds = v.embed(sample)
        full = list(dict.fromkeys(t for q in data for t in units(v, q, turns, chunked)[1]))
        done, total = size(sample), size(full)
        print(f"{name}: sample {len(sample)} texts, {done} tokens, {seconds:.0f} s; all {len(full)} texts, "
              f"{total} tokens -> {seconds / done * total / 3600:.1f} h", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["selftest", "tables", "speed", "run"])
    ap.add_argument("configs", nargs="*", choices=[[], *CONFIGS], help="configurations, in the order to run")
    ap.add_argument("--data", type=Path, help="longmemeval_s_cleaned.json")
    ap.add_argument("--cache", type=Path, help="SQLite file for the vectors")
    a = ap.parse_args()
    if a.command == "selftest":
        return selftest()
    if a.command == "tables":
        write_tables()
        return print(tables())
    if not (a.data and a.cache and a.configs):
        ap.error("speed and run need configurations, --data and --cache")
    data = load(a.data)
    if a.command == "speed":
        models = {CONFIGS[c][1] for c in a.configs}
        if len(models) != 1 or None in models:
            ap.error("speed measures the configurations of one embedding model per process")
        return speed(data, a.cache, models.pop(), a.configs)
    if len({CONFIGS[c][1] for c in a.configs} - {None}) > 1:
        ap.error("one embedding model per process")
    for name in a.configs:
        run(name, data, a.cache)


if __name__ == "__main__":
    main()
