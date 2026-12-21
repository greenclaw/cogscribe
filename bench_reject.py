"""REJECT-2 bench: does `cogscribe hook` print the recorded rejection a prompt is about, and how often does it
print one for an unrelated prompt? Measures through the shipped entrypoint (`main(["hook", ...])`, stdin
JSON, parsing the printed `[rejected]` lines). Data is passed in; nothing real is committed.

  uv run python bench_reject.py --lines real-lines.json --stores-root DIR --prompts prompts.json \
      [--negatives neg.json --labels labels.json --unlabeled-out todo.json] [-v]

lines:     [{"store", "note", "line", "id", "label"}]   (the recorded lines; label rejection|noise|either)
prompts:   [{"store", "line_id", "prompt"}]             (positives: the prompt is about that line's topic)
negatives: [{"project", "prompt"}]                      (real prompts, run against every store in --lines)
labels:    [{"store", "prompt_sha", "line", "label": "on"|"off"}]  (a negative's surfaced line: on-topic or not)
DIR/<store> is a memory dir; the hook writes its index under DIR/<store>/.cogscribe — point it at copies.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import sys
from pathlib import Path

from cogscribe.cli import main
from cogscribe.rejections import is_rejection, one_line

PREFIX = "- [rejected] "
TAIL = re.compile(r" \(([^()]*)\)$")


def hook(store: Path, prompt: str) -> tuple[list[tuple[str, str]], list[tuple[str, str]], str]:
    """(text, path) of each printed [rejected] line, the same for the normal hit lines, and stderr."""
    out, err = io.StringIO(), io.StringIO()
    old_stdin = sys.stdin
    sys.stdin = io.StringIO(json.dumps({"prompt": prompt}))
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            main(["hook", "--dir", str(store)])
    finally:
        sys.stdin = old_stdin
    got, hits = [], []
    for ln in out.getvalue().splitlines():
        if ln.startswith("- ["):
            body = ln[len(PREFIX):] if ln.startswith(PREFIX) else ln.split("] ", 1)[-1]
            m = TAIL.search(body)
            (got if ln.startswith(PREFIX) else hits).append((body[:m.start()], m.group(1)) if m else (body, ""))
    return got, hits, err.getvalue()


def scores(store: Path, prompt: str) -> dict[str, float]:
    """Raw cosine of the prompt with each rejection row, keyed by its printed text (annotation only)."""
    from cogscribe.store import recall

    return {one_line(m["text"])[:300]: c for c, m in recall(store, prompt).rejections()}


def target_key(line: str) -> str:
    t = one_line(line)
    if t.startswith("description:"):
        t = t[len("description:"):].strip().strip("\"'")
    return t[:60]


def caught(target: dict, got, hits=()) -> int | str | None:
    """1-based rank of the target line among the printed [rejected] lines; "hit" when the hook skipped it
    because its note's normal hit line already carries it (a description that is the rejection); else None."""
    key = target_key(target["line"])
    for i, (text, path) in enumerate(got, 1):
        if Path(path).name == target["note"] and key in text:
            return i
    if any(Path(path).name == target["note"] and key in text for text, path in hits):
        return "hit"
    return None


def index_coverage(store: Path, target: dict) -> str:
    """Does the store's MEMORY.md index line for the target's note state the rejection already?"""
    idx = store / "MEMORY.md"
    if not idx.exists():
        return "no MEMORY.md"
    stem = target["note"][:-3]
    hits = [ln for ln in idx.read_text().splitlines() if target["note"] in ln or f"[[{stem}]]" in ln]
    if not hits:
        return "absent"
    return "stated" if any(is_rejection(ln) for ln in hits) else "linked, not stated"


def sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def run(args) -> int:
    lines = {ln["id"]: ln for ln in json.loads(Path(args.lines).read_text())}
    root = Path(args.stores_root)
    stores = sorted({ln["store"] for ln in lines.values()})
    errors = 0

    if args.prompts:
        prompts = json.loads(Path(args.prompts).read_text())
        n_hit = 0
        print(f"floor {os.environ.get('COGSCRIBE_REJECT_SURFACE_FLOOR', '(default)')}")
        print("== positives")
        for p in prompts:
            target, store = lines[p["line_id"]], root / p["store"]
            got, hits, err = hook(store, p["prompt"])
            errors += bool(err.strip())
            rank = caught(target, got, hits)
            n_hit += rank is not None
            sc = scores(store, p["prompt"]) if args.verbose or not rank else {}
            print(f"[{'HIT ' if rank else 'MISS'}] {p['store']}#{p['line_id']} rank={rank} "
                  f"index={index_coverage(store, target)} :: {one_line(p['prompt'])[:120]}")
            if args.verbose or not rank:
                for text, _ in got:
                    print(f"      printed {sc.get(text, float('nan')):.3f}: {text[:140]}")
        print(f"catch {n_hit} of {len(prompts)}")

    if args.negatives:
        negs = json.loads(Path(args.negatives).read_text())
        labels = {}
        if args.labels and Path(args.labels).exists():
            labels = {(lb["store"], lb["prompt_sha"], lb["line"]): lb["label"] for lb in json.loads(Path(args.labels).read_text())}
        todo, off_rows, total_off, total, missing = [], [], 0, 0, 0
        print("== negatives (share of prompts that print an off-topic line)")
        for s in stores:
            n_off = n_any = 0
            for ng in negs:
                got, _, err = hook(root / s, ng["prompt"])
                errors += bool(err.strip())
                if not got:
                    continue
                n_any += 1
                h = sha(ng["prompt"])
                labs = [labels.get((s, h, text)) for text, _ in got]
                for (text, _), lab in zip(got, labs):
                    if lab is None:
                        todo.append({"store": s, "prompt_sha": h, "project": ng["project"], "prompt": ng["prompt"][:600],
                                     "line": text, "label": None})
                if None in labs:
                    missing += 1
                if "off" in labs:
                    n_off += 1
                    sc = scores(root / s, ng["prompt"])
                    for (text, _), lab in zip(got, labs):
                        if lab == "off":
                            off_rows.append((sc.get(text, float("nan")), s, ng["prompt"], text))
            total_off += n_off
            total += len(negs)
            print(f"  {s:28s} off-topic {n_off}/{len(negs)} = {n_off / len(negs):.1%}  (any line printed: {n_any})")
        print(f"  {'overall':28s} off-topic {total_off}/{total} = {total_off / max(total, 1):.1%}")
        if missing:
            print(f"  INCOMPLETE: {missing} prompt/store pairs carry unlabelled lines ({len(todo)} lines)")
        if args.unlabeled_out:
            Path(args.unlabeled_out).write_text(json.dumps(todo, ensure_ascii=False, indent=1))
        print("== top-scoring off-topic negatives")
        for c, s, prompt, text in sorted(off_rows, key=lambda r: -r[0])[:args.top]:
            print(f"  {c:.3f} {s}: {one_line(prompt)[:110]}\n        -> {text[:130]}")
    if errors:
        print(f"hook stderr output on {errors} calls")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--lines", required=True)
    ap.add_argument("--stores-root", required=True)
    ap.add_argument("--prompts")
    ap.add_argument("--negatives")
    ap.add_argument("--labels")
    ap.add_argument("--unlabeled-out")
    ap.add_argument("--top", type=int, default=15)
    ap.add_argument("-v", "--verbose", action="store_true")
    raise SystemExit(run(ap.parse_args()))
