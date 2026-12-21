"""The table of a set of passes. Standard library only.

  python bench/clbench/analyze.py OUT/*/rows.jsonl [--stub]

The unit is a whole pass, because the questions inside a pass build on each other. A pass counts when each of its questions has
exactly one counted row. Every void row is listed, the void ones of counted passes too, and what they cost has a table of its own. Rows of the stub are refused without
--stub and then marked. Arms are compared by the 95% interval (Welch) of the difference in mean reward per pass."""
import argparse
import json
import math
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ARMS = ("stateless", "builtin", "engram", "claude-mem")
SAME = ("length", "stub", "model", "effort", "claude_code", "bench", "bench_image", "harness")  # equal in every pass of one table
FULL = 40
KINDS = ("fresh", "cache_read", "cache_write", "output")


def quantile(df, level=0.95):
    """Two-sided t quantile, by bisection over a Simpson sum of the density."""
    scale = math.exp(math.lgamma((df + 1) / 2) - math.lgamma(df / 2)) / math.sqrt(df * math.pi)

    def inside(t, n=4000):
        # x = tan(u) keeps the heavy tails of small df within reach of an even grid
        h = math.atan(t) / n
        y = [scale * (1 + math.tan(i * h) ** 2 / df) ** (-(df + 1) / 2) / math.cos(i * h) ** 2 for i in range(n + 1)]
        return 2 * h / 3 * (y[0] + y[-1] + 4 * sum(y[1:-1:2]) + 2 * sum(y[2:-1:2]))

    low, high = 0.0, 1000.0
    for _ in range(60):
        mid = (low + high) / 2
        low, high = (mid, high) if inside(mid) < level else (low, mid)
    return low


def difference(a, b):
    """(mean of a minus mean of b, its interval or None, the verdict word for a)."""
    d = statistics.mean(a) - statistics.mean(b)
    if min(len(a), len(b)) < 2:
        return d, None, "cannot tell (an arm with one pass shows no spread)"
    va, vb = statistics.variance(a) / len(a), statistics.variance(b) / len(b)
    if va + vb == 0:
        return d, None, "cannot tell (no spread at all)"
    half = quantile((va + vb) ** 2 / (va**2 / (len(a) - 1) + vb**2 / (len(b) - 1))) * math.sqrt(va + vb)
    return d, (d - half, d + half), "better" if d - half > 0 else "worse" if d + half < 0 else "cannot tell"


def passes(rows):
    """{(arm, pass): counted rows in order} of the complete passes, and what is wrong with the others."""
    groups, good, bad = defaultdict(list), {}, {}
    for r in rows:
        groups[r["arm"], r["pass"]].append(r)
    for key, group in groups.items():
        counted = [r for r in group if not r["void"] and r["index"] is not None]
        closing = [r["reward"] for r in group if r["index"] is None]
        have = Counter(r["index"] for r in counted)
        if len({(r["image"], r["tool"], *(r.get(k) for k in SAME)) for r in group}) > 1:
            bad[key] = "rows of different setups"
        elif any(n > 1 for n in have.values()):
            bad[key] = "a question counted twice"
        elif set(have) != set(range(group[0]["length"])):
            bad[key] = f"incomplete: {len(have)} of {group[0]['length']} questions counted"
        elif group[0]["length"] == FULL and not closing:
            bad[key] = "not closed: run the same command once more, the benchmark's own score is missing"
        elif closing and abs(closing[-1] - statistics.mean(r["reward"] for r in counted)) > 1e-3:
            bad[key] = "the benchmark's own score is not the mean of the rows"
        else:
            good[key] = sorted(counted, key=lambda r: r["index"])
    return good, bad


def tokens(rows, part):
    found = [r["tokens"][part] for r in rows if r["tokens"][part]]
    return "-" if not found else f"{sum(sum(t[k] for k in KINDS[:3]) for t in found) / len(rows):,.0f} / {sum(t['output'] for t in found) / len(rows):,.0f}"


def wasted(rows):
    """What the void attempts used, in total per arm. A graded question's own tokens count here only when no counted row has them."""
    counted = {(r["arm"], r["pass"], r["index"]) for r in rows if not r["void"]}
    out = ["", "| Void attempts, not in the figures above: tokens in total, input with cache / output | Attempts | Question | Verdict turn | The tool's processing | Attempts with an unknown part |",
           "|---|---|---|---|---|---|"]
    for arm in ARMS:
        void, sums, seen = [r for r in rows if r["void"] and r["arm"] == arm], {p: Counter() for p in ("question", "verdict", "processing")}, set()
        for r in void:
            key, spent = (arm, r["pass"], r["index"]), r["tokens"] or {}
            for part, total in sums.items():
                if part != "question" or "reward" not in r:
                    total.update(spent.get(part) or {})
            if "reward" in r and key not in counted | seen:  # each try after the grade names the same question
                seen.add(key)
                sums["question"].update(spent.get("question") or {})
                sums["processing"].update(spent.get("before_grade") or {})
        if void:
            out.append(f"| {arm} | {len(void)} | " + " | ".join(f"{sum(t[k] for k in KINDS[:3]):,} / {t['output']:,}" for t in sums.values())
                       + f" | {sum(not r['tokens_complete'] for r in void)} |")
    return out if len(out) > 3 else []


def table(rows):
    good, bad = passes(rows)
    setups = {tuple(r.get(k) for k in SAME) for g in good.values() for r in g}
    if len(setups) > 1:
        raise SystemExit(f"these passes differ in one of {', '.join(SAME)}: {setups}")
    for arm in ARMS:
        built = {(r["tool"], r["image"]) for (a, _), g in good.items() if a == arm for r in g}
        if len(built) > 1:
            raise SystemExit(f"the passes of {arm} ran different versions or images: {built}")
    out = []
    if any(r["stub"] for r in rows):
        out += ["**STUB: no model answered these questions. The numbers prove the harness and nothing else.**", ""]
    for length, _, model, effort, claude_code, bench, _, harness in setups:
        out += [f"{model} at effort {effort} (the benchmark's default) in every arm, Claude Code {claude_code}, benchmark {bench}, harness {harness}, {length} questions per pass.", ""]
    out += ["| Arm | Passes | Mean reward per pass | Questions 1-20 | 21-40 | Exploratory queries | Hook text per question, characters |",
            "|---|---|---|---|---|---|---|"]
    reward = {}
    for arm in ARMS:
        mine = [g for (a, _), g in good.items() if a == arm]
        if not mine:
            continue
        reward[arm] = [statistics.mean(r["reward"] for r in g) for g in mine]
        flat = [r for g in mine for r in g]

        def part(late, flat=flat):
            some = [r["reward"] for r in flat if r["drifted"] == late]
            return f"{statistics.mean(some):.3f}" if some else "-"

        each = ", ".join(f"{x:.3f}" for x in reward[arm])
        out.append(f"| {arm} | {len(mine)} | {statistics.mean(reward[arm]):.3f} ({each}) | {part(False)} | {part(True)} "
                   f"| {statistics.mean(r['queries'] for r in flat):.1f} | {statistics.mean(r['shown']['hook_chars'] for r in flat):,.0f} |")
    out += ["", "| Tokens per question, input with cache / output | Question | Verdict turn | The tool's processing |", "|---|---|---|---|"]
    for arm in reward:
        flat = [r for (a, _), g in good.items() if a == arm for r in g]
        out.append(f"| {arm} | " + " | ".join(tokens(flat, p) for p in ("question", "verdict", "processing")) + " |")
    out += ["", "| Counted questions | Claude gave no readable answer, or none in time (wrong) | Verdict turns that ran out of time | Inputs or batches the tool dropped by its own rules | Questions without a session summary (claude-mem) "
            "| Prompts without recall, model or index not ready (engram) |", "|---|---|---|---|---|---|"]
    for arm in reward:
        flat = [r for (a, _), g in good.items() if a == arm for r in g]
        out.append(f"| {arm}: {len(flat)} | {sum(bool(r['failure']) for r in flat)} | {sum(r['verdict_timeout'] for r in flat)} "
                   f"| {sum(sum(r['processing'].get('lost', {}).values()) for r in flat)} | {sum(r['processing'].get('summaries') == 0 for r in flat)} | {sum(r['shown']['no_recall'] for r in flat)} |")
    out += ["", "| Difference in mean reward per pass | | 95% interval | Verdict |", "|---|---|---|---|"]
    for a, b in (("builtin", "stateless"), ("engram", "builtin"), ("claude-mem", "builtin"), ("engram", "claude-mem")):
        if a in reward and b in reward:
            d, interval, word = difference(reward[a], reward[b])
            out.append(f"| {a} against {b} | {d:+.3f} | {'-' if not interval else f'{interval[0]:+.3f} to {interval[1]:+.3f}'} | {word} |")
    out += wasted(rows)
    voids = Counter((r["arm"], r["pass"], r["void"][:90]) for r in rows if r["void"])
    out += ["", f"Passes that do not count: {len(bad)}", *[f"- {a} {n}: {why}" for (a, n), why in sorted(bad.items())],
            "", f"Void rows: {sum(voids.values())}", *[f"- {a} {n}: {why} ({k} times)" for (a, n, why), k in sorted(voids.items())]]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--stub", action="store_true")
    args = ap.parse_args()
    rows = [json.loads(x) for f in args.files for x in f.read_text().splitlines()]
    if not args.stub and any(r["stub"] for r in rows):
        sys.exit("these are rows of the stub: pass --stub to see their table")
    print(table(rows))


if __name__ == "__main__":
    main()
