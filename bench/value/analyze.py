"""Builds the result tables from per-run rows. Standard library only.

  python bench/value/analyze.py [--level 99] results.jsonl [more.jsonl ...] > TABLE.md

Every figure is a mean of task means, so each task weighs the same. Intervals: percentile bootstrap over tasks (10,000
draws, fixed seed) of the paired difference, 95% unless --level says otherwise (99 is for the early look after the first
block). The verdict rule was fixed before the first scored run."""
import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

INTEREST = 15.0  # points of success, the smallest effect of interest
DRAWS, SEED = 10_000, 20261220
FACTS = json.loads((Path(__file__).resolve().parent / "facts.json").read_text())
PAIRS = [("C2", "C1"), ("C1", "C0"), ("C2", "C0")]
TOKENS = ("fresh", "cache_read", "cache_write", "output")
MEASURES = {
    "success, points": lambda r: 100.0 * r["pass"],
    "tool calls before the first edit": lambda r: r["calls_before_edit"],
    "tool calls": lambda r: r["calls"],
    "input tokens, uncached": lambda r: r["tokens"]["fresh"],
    "input tokens, cache read": lambda r: r["tokens"]["cache_read"],
    "input tokens, cache write": lambda r: r["tokens"]["cache_write"],
    "output tokens": lambda r: r["tokens"]["output"],
    "wall time, s": lambda r: r["wall_s"],
    "wall time outside the model API, s": lambda r: r["wall_s"] - r["api_s"],
    "engram's prompt hook, s": lambda r: r.get("hook_s"),
}
SCOPE = ("*engram can gain where a needed note is beyond the loaded part of the index or was never saved. A small store with a "
         "short index may gain nothing.*")


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else None


def interval(diffs, level=95):
    """None when it cannot be had: under two tasks, or under ten that all have the same difference."""
    if len(diffs) < 2 or (len(diffs) < 10 and len(set(diffs)) == 1):
        return None
    rng = random.Random(SEED)
    draws = sorted(mean(rng.choices(diffs, k=len(diffs))) for _ in range(DRAWS))
    tail = round((100 - level) / 200 * DRAWS)
    return draws[tail], draws[-tail - 1]


def verdict(ci):
    """The rule for success, in points. The word never stands without its interval."""
    if ci is None:
        return "cannot tell (no interval)"
    lo, hi = ci
    shown = f" [{lo:+.0f}, {hi:+.0f}]"
    if lo > 0:
        return "better" + shown + (", below the effect of interest" if hi < INTEREST else "")
    if hi < 0:
        return "worse" + shown
    if lo >= -INTEREST and hi <= INTEREST:
        return "no meaningful difference" + shown
    return "cannot tell" + shown


def by_task(rows, measure):
    groups = defaultdict(list)
    for r in rows:
        if measure(r) is not None:
            groups[r["task"]].append(measure(r))
    return {t: mean(v) for t, v in groups.items()}


def num(x):
    return "-" if x is None else f"{x:,.0f}" if abs(x) >= 100 else f"{x:.1f}"


def table(title, sides, level, judge=True):
    """sides: condition -> rows. judge=False: a description only, no verdict."""
    sides = {c: r for c, r in sides.items() if r}
    if not sides:
        return []
    pairs = [p for p in PAIRS if p[0] in sides and p[1] in sides]
    runs = ", ".join(f"{c} {len(r)} runs on {len({x['task'] for x in r})} tasks" for c, r in sides.items())
    out = [f"### {title}", "", runs, "", "| measure | " + " | ".join([*sides, *(f"{a} - {b}" for a, b in pairs)]) + " |",
           "|---" * (1 + len(sides) + len(pairs)) + "|"]
    notes = []
    for name, measure in MEASURES.items():
        values = {c: by_task(r, measure) for c, r in sides.items()}
        line = [name, *(num(mean(v.values())) for v in values.values())]
        for a, b in pairs:
            diffs = [values[a][t] - values[b][t] for t in sorted(values[a].keys() & values[b].keys())]
            ci = interval(diffs, level)
            d = mean(diffs)
            line.append("-" if d is None else f"{num(d)} " + (f"[{num(ci[0])}, {num(ci[1])}]" if ci else "(no interval)"))
            if name.startswith("success") and judge:
                notes.append(f"- {a} against {b}: **{verdict(ci)}** at {level}%, {len(diffs)} tasks")
        out.append("| " + " | ".join(line) + " |")
    return [*out, "", *notes, "", SCOPE, ""]


def listed(rows):
    """Tasks of the long index whose needed notes all stand in the part of the index that was loaded."""
    tasks = {r["task"]: [n["index"] for n in r["needed"].values()] for r in rows if r["size"] == "L" and r.get("needed")}
    return {t for t, v in tasks.items() if all(v)}, {t for t, v in tasks.items() if not all(v)}


def context(rows):
    """How often all notes a task needs were in front of the model, and by which way."""
    out = ["### Was the needed note in context? (share of runs, all needed notes)", "",
           "| condition, store | index | engram's hook | read by the model | any | recall printed nothing |", "|---|---|---|---|---|---|"]
    groups, silent = defaultdict(list), defaultdict(list)
    for r in rows:
        if r.get("needed"):
            groups[r["cond"], r["size"]].append(list(r["needed"].values()))
            silent[r["cond"], r["size"]].append(not r.get("hook_recall", r.get("hook_notes")))
    for (cond, size), runs in sorted(groups.items()):
        cells = [100 * mean(all(n[w] for n in needed) for needed in runs) for w in ("index", "hook", "read")]
        cells.append(100 * mean(all(any(n.values()) for n in needed) for needed in runs))
        out.append(f"| {cond}, {size} | " + " | ".join(f"{c:.0f}%" for c in cells)
                   + (f" | {sum(silent[cond, size])} of {len(runs)} |" if cond == "C2" else " | - |"))
    return [*out, ""] if groups else []


def whole_loop(rows):
    out = ["### Part B: was the fact stored, and what did curation use?", "",
           "| condition | runs | stored by the last earlier session or curation | curation tokens per run (uncached, cache read, cache write, output) | curation time, s |",
           "|---|---|---|---|---|"]
    for cond in ("C1", "C2"):
        mine = [r for r in rows if r["cond"] == cond]
        if mine:
            spent = [mean(sum(c["tokens"][k] for c in r["curation"]) for r in mine) for k in TOKENS]
            time = mean(sum(c["wall_s"] for c in r["curation"]) for r in mine)
            out.append(f"| {cond} | {len(mine)} | {100 * mean(bool(r['stored'] and r['stored'][-1]) for r in mine):.0f}% | "
                       f"{', '.join(num(s) for s in spent)} | {num(time)} |")
    return [*out, ""]


def report(rows, level=95):
    good = [r for r in rows if not r["void"]]
    voids = Counter(r["void"].split(":")[0] for r in rows if r["void"])
    first = good[0] if good else {}
    out = ["# Results", "", f"engram {first.get('engram')}, Claude Code {first.get('claude_code')}, model {first.get('model')}, "
           f"embedder {first.get('embedder')}, {min((r['date'][:10] for r in good), default='-')} to "
           f"{max((r['date'][:10] for r in good), default='-')}. Counted runs: {len(good)}. Void runs: {sum(voids.values())}"
           + (f" ({', '.join(f'{k}: {n}' for k, n in voids.most_common())})" if voids else "") + ".", ""]
    for field in ("engram", "claude_code", "model", "image", "stub"):
        if len({str(r.get(field)) for r in good}) > 1:
            out += [f"**Mixed runs: {field} differs between rows. Do not read the tables as one experiment.**", ""]
    harm = {t for t, f in FACTS.items() if f["kind"] == "no memory needed"}
    part_a = [r for r in good if r["part"] == "A"]
    for title, tasks in (("tasks that need an earlier decision", lambda t: t not in harm), ("tasks that need no memory", lambda t: t in harm)):
        for size, name in (("S", "short index"), ("L", "long index, cut")):
            mine = [r for r in part_a if tasks(r["task"])]
            if any(r["size"] == size for r in mine):
                sides = {c: [r for r in mine if r["cond"] == c and r["size"] in (size, "-")] for c in ("C0", "C1", "C2")}
                out += table(f"Part A, {title}, {name}", sides, level)
                for part, group in zip(("in the loaded part of the index", "beyond it"), listed(mine) if size == "L" else (), strict=False):
                    if group and len({r["task"] for r in mine}) > len(group):
                        out += table(f"Description, no verdict: {name}, needed notes {part}",
                                     {c: [r for r in rs if r["task"] in group] for c, rs in sides.items()}, level, judge=False)
    out += context(part_a)
    part_b = [r for r in good if r["part"] == "B"]
    if part_b:
        out += table("Part B, the whole loop (C0 from part A)", {
            "C0": [r for r in part_a if r["cond"] == "C0" and r["task"] in {x["task"] for x in part_b}],
            "C1": [r for r in part_b if r["cond"] == "C1"], "C2": [r for r in part_b if r["cond"] == "C2"]}, level)
        out += whole_loop(part_b)
    failed = [r for r in good if r["cond"] == "C2" and not r["pass"]]
    if failed:
        out += ["### Failed runs with engram", "", *(
            f"- {r['part']} {r['task']} {r['size']} run {r['rep']}: {r['verdict'][:200]}; needed notes: "
            + (", ".join(f"{s} ({'/'.join(w for w, v in n.items() if v) or 'not in context'})" for s, n in r["needed"].items())
               or f"stored: {r.get('stored')}") for r in failed), ""]
    return "\n".join(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("results", nargs="+", type=Path)
    ap.add_argument("--level", type=float, default=95)
    args = ap.parse_args()
    print(report([json.loads(x) for f in args.results for x in f.read_text().splitlines() if x.strip()], args.level))
