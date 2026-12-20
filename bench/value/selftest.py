"""Checks of the parts that decide what counts: `python bench/value/selftest.py` (no Docker, no model)."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True  # run.py's credential pattern would be joined in its cache file and trip the scan

import analyze  # noqa: E402
import metrics  # noqa: E402
import run  # noqa: E402


def hook(text):
    return {"type": "attachment", "attachment": {"type": "hook_success", "hookEvent": "UserPromptSubmit", "content": text}}


def turn(**result):
    return {"stderr": "", "wall_s": 1, "result": {"modelUsage": {}, **result}}


INDEX = {"type": "attachment", "attachment": {"type": "instructions", "files": [{"type": "AutoMem", "content": "- [A](a.md) - a"}]}}
HIT = hook("engram semantic recall (background context):\n- [project] a - x (/home/u/.claude/projects/-home-u-proj/memory/a.md)")
OFF = hook("engram: semantic recall is OFF - X: y")

assert metrics.admit("C0", [], [turn()], False) is None
assert "index" in metrics.admit("C0", [INDEX], [turn()], False)
assert metrics.admit("C1", [INDEX], [turn()], True) is None
assert "without a memory index" in metrics.admit("C1", [], [turn()], True)
assert "hook" in metrics.admit("C1", [INDEX, HIT], [turn()], True)
assert metrics.admit("C2", [INDEX, HIT], [turn()], True, True) is None
assert metrics.admit("C2", [INDEX], [turn()], True, True) is None  # the hook ran and found nothing
assert "without engram" in metrics.admit("C2", [INDEX, HIT], [turn()], True)
assert metrics.admit("C2", [INDEX, HIT, OFF], [turn()], True, True) == "recall is OFF"
with tempfile.TemporaryDirectory() as tmp:
    assert not metrics.queued(Path(tmp), "s1")
    (Path(tmp) / ".engram").mkdir()
    (Path(tmp) / ".engram" / "pending.json").write_text('{"s1": {"ts": 1}}')
    assert metrics.queued(Path(tmp), "s1") and not metrics.queued(Path(tmp), "s2") and not metrics.queued(Path(tmp), None)
void = metrics.admit("C1", [INDEX], [turn(is_error=True, result="Failed to authenticate. API Error: 401")], True)
assert void.startswith("api error") and metrics.LIMIT.search(void)

rows = [INDEX, HIT] + [{"type": "assistant", "message": {"content": [{"type": "tool_use", "id": i, "name": n, "input": {"p": p}}]}}
                       for i, n, p in (("1", "Bash", "ls"), ("2", "Read", "/memory/a.md"), ("2", "Read", "/memory/a.md"), ("3", "Edit", "x"))]
row = metrics.task_row(rows, turn(), ["a", "b"])
assert (row["calls"], row["calls_before_edit"], row["hook_notes"]) == (3, 2, ["a"])
assert row["needed"] == {"a": {"index": True, "hook": True, "read": True}, "b": {"index": False, "hook": False, "read": False}}

assert analyze.verdict((3, 30)) == "better [+3, +30]"
assert analyze.verdict((2, 9)) == "better [+2, +9], below the effect of interest"
assert analyze.verdict((-30, -2)).startswith("worse")
assert analyze.verdict((-10, 12)).startswith("no meaningful difference")
assert analyze.verdict((-5, 20)).startswith("cannot tell")
assert analyze.interval([5, 5, 5]) is None
assert analyze.verdict(analyze.interval([0] * 24, 99)) == "no meaningful difference [+0, +0]"
assert analyze.share(0, 4) == "0 of 4 (0% to 49%)" and analyze.share(12, 13) == "12 of 13 (67% to 99%)"
K = {"size": "empty", "saved": [], "own_notes": [], "kept": ["n.md"], "curator_notes": ["n.md", "x.md"], "pass": True, "verdict": "",
     "curation": [{"tokens": {"fresh": 1, "cache_read": 5, "cache_write": 2, "output": 3}}]}
text = "\n".join(analyze.kept_facts([{**K, "task": "a"}, {**K, "task": "b", "kept": [], "pass": False}, {"size": "empty", "task": "c", "saved": ["c.md"]}]))
assert "| empty store | 1 of 3 (6% to 79%) | 1 of 2 (9% to 91%) | 1 of 1 (21% to 100%) | 1.5 |" in text, text
assert metrics.used([{"turns": [turn()]}, {"curate": None}])[0] == 1
with tempfile.TemporaryDirectory() as tmp:
    old, new = Path(tmp) / "old", Path(tmp) / "new"
    for d in (old, new):
        d.mkdir()
        (d / "same.md").write_text("the fact")
        (d / "MEMORY.md").write_text(d.name)
    (new / "n.md").write_text("The Fact")
    assert [f.name for f in metrics.changed(new, old)] == ["n.md"] == metrics.stored(new, ["fact"], old)
    assert metrics.stored(new, ["fact"]) == ["n.md", "same.md"]
lo, hi = analyze.interval([0, 0, 100, 100] * 6)
assert 25 < lo < 35 and 65 < hi < 75
assert analyze.interval([0, 0, 100, 100] * 6, 99)[0] < lo

# a session killed by its timeout: a failure, its tokens unknown and not zero, its condition still to be proven
KILLED = {"stderr": "timeout", "wall_s": 900, "result": None}
row = metrics.task_row([], KILLED, [])
assert row["timeout"] and row["tokens"]["cache_read"] is None and row["api_s"] is None, row
rows = [{"task": t, **metrics.task_row([], k, [])} for t, k in (("a", KILLED), ("b", {**turn(duration_api_ms=500), "wall_s": 1}))]
assert analyze.by_task(rows, analyze.MEASURES["input tokens, cache read"]) == {"b": 0}
assert analyze.by_task(rows, analyze.MEASURES["wall time outside the model API, s"]) == {"b": 0.5}
assert "without engram" in (metrics.admit("C2", [INDEX], [KILLED], True) or "")
assert metrics.admit("C2", [INDEX, HIT], [KILLED], True) is None
assert metrics.admit("C1", [INDEX], [KILLED], True) is None


def cell_row(sh, entry=None, read=None):
    """run.one() with the container replaced by `sh`; `entry` is what the container had written."""
    def lay(cell, plan, inp, stores):
        (inp / "spec.json").write_text(json.dumps({"steps": [{}, {}]}))
        if entry is not None:
            (inp.parent / "out" / "entry.json").write_text(json.dumps(entry))
    kept = run.sh, run.lay_input, run.read
    net = type("Net", (), {"name": "n", "env": lambda self: []})()
    run.sh, run.lay_input, run.read = sh, lay, read or kept[2]
    try:
        with tempfile.TemporaryDirectory() as tmp:
            return run.one({"part": "A", "task": "t", "cond": "C1", "size": "L", "rep": 0}, {"cpus": 1, "timeout_s": 1}, Path(tmp), "i", net,
                           {"embedder": "none"})
    finally:
        run.sh, run.lay_input, run.read = kept


def slow(*cmd, **kw):
    if cmd[1] == "run":
        raise subprocess.TimeoutExpired(cmd, 1)


def broken(*a):
    raise RuntimeError("checker broke")


DONE = [{"kind": "task", "turns": [turn(modelUsage={"m": {"cacheReadInputTokens": 7}})]}]
row = cell_row(slow, DONE)
assert row["void"] == "container timeout" and run.charged(row) == run.READ_RESERVE and row["sessions"] == 2, row
row = cell_row(lambda *c, **k: subprocess.CompletedProcess(c, 0, "", ""), DONE, broken)
assert "checker broke" in row["void"] and run.charged(row) == 7 and row["sessions"] == 1, row
print("ok")
