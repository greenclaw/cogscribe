"""Checks of the rules that decide what counts, without Docker: python bench/clbench/selftest.py"""
import copy
import json
import tempfile
from pathlib import Path

import analyze
import passes
import probe
import rows

SESSION, VERDICT = "s-1", "Question 1: CORRECT!"


def stream(session=SESSION, **final):
    result = {"type": "result", "subtype": "success", "is_error": False, "result": "ok",
              "modelUsage": {"m": {"inputTokens": 1, "outputTokens": 2, "cacheReadInputTokens": 3, "cacheCreationInputTokens": 4}}, **final}
    return "\n".join(json.dumps(x) for x in ({"type": "system", "subtype": "init", "session_id": session}, result))


HOOK = {"engram": "engram semantic recall ...", "claude-mem": "# claude-mem status"}
EVENT = {"engram": "UserPromptSubmit", "claude-mem": "SessionStart"}
ANSWER = "The answer is 4711: SELECT count(*) FROM orders; the quota of the usage limit table"  # text of a reply, with words of a limit


def answered(arm):
    """A question at which nothing went wrong, as settle() sees it before the grade."""
    tool = {"engram": {"recalled": True, "queued": True}, "claude-mem": {"session": {"prompts": 2, "calls": 3}}}.get(arm, {})
    return {"session": SESSION, "index_before": 3, "tool": tool, "settled": {"ended": True, "waited_s": 5, "error": None},
            "shown": {"index_chars": 0 if arm == "stateless" else 50, "hooks": [{"event": EVENT[arm], "text": HOOK[arm]}] if arm in HOOK else []}}


def finished(arm):
    """The same after the verdict turn and the processing."""
    return {**answered(arm), "tool": {"curated": True}, "verdict": {"session": SESSION, "error": None, "seen": True},
            "processing": {"ended": True, "waited_s": 5, "error": None} if arm in HOOK else None}


def changed(rule, e, arm, *path_and_value):
    e = copy.deepcopy(e(arm))
    *path, last, value = path_and_value
    at = e
    for p in path:
        at = at[p]
    at[last] = value
    return rule(arm, e) or ""


def test_rules():
    for arm in analyze.ARMS:
        assert rows.unready(arm, answered(arm)) is None and rows.void(arm, finished(arm)) is None, arm
        assert "no verdict turn" in changed(rows.void, finished, arm, "verdict", None)
        assert "api error" in changed(rows.void, finished, arm, "verdict", "error", "overloaded")
        assert "did not reach" in changed(rows.void, finished, arm, "verdict", "session", "s-2")
        assert "did not reach" in changed(rows.void, finished, arm, "verdict", "seen", False)
    for arm in HOOK:
        for rule, e, part in ((rows.unready, answered, "settled"), (rows.void, finished, "processing")):
            ran_out = changed(rule, e, arm, part, "ended", False)
            assert "ran out" in ran_out and not rows.LIMIT.search(ran_out)  # no usage limit: the runner tries again
            assert "failed" in changed(rule, e, arm, part, "error", "exit 1")
        assert "did not run" in changed(rows.void, finished, arm, "processing", None)
        stuck = answered(arm)
        stuck["settled"].update(ended=False, error="observer paused: rate_limit")  # the limit is the reason, not the clock: the runner stops at once
        assert rows.LIMIT.search(rows.unready(arm, stuck))
    for key in ("recalled", "queued"):
        assert "engram inactive" in changed(rows.unready, answered, "engram", "tool", key, False)
    assert "engram inactive" in changed(rows.void, finished, "engram", "tool", "curated", False)
    for words in ("engram: semantic recall is OFF - x", "engram: index build failed - x"):
        for rule, e in ((rows.unready, answered), (rows.void, finished)):
            assert "failure of its own" in changed(rule, e, "engram", "shown", "hooks", [{"event": "x", "text": words}])
    assert not changed(rows.unready, answered, "engram", "shown", "hooks", [])  # a silent hook is engram's own behaviour
    assert "claude-mem inactive" in changed(rows.unready, answered, "claude-mem", "tool", "session", None)
    assert "claude-mem inactive" in changed(rows.unready, answered, "claude-mem", "tool", "session", "calls", 0)
    assert "claude-mem inactive" in changed(rows.unready, answered, "claude-mem", "shown", "hooks", [])
    later = [{"event": "PreToolUse", "text": "claude-mem Smart search index for the pending memory lookup"}]  # says nothing about the session's start
    assert "session start" in changed(rows.unready, answered, "claude-mem", "shown", "hooks", later)
    assert "without a tool" in changed(rows.unready, answered, "builtin", "shown", "hooks", [{"event": "x", "text": "y"}])
    assert "index" in changed(rows.unready, answered, "builtin", "shown", "index_chars", 0)
    assert "stateless" in changed(rows.unready, answered, "stateless", "shown", "index_chars", 9)


def test_trouble():
    def look(log="", **status):
        faults, drops = probe.said(log)
        return {"faults": faults, "drops": drops, "status": status}

    def line(text):
        return f"[2026-12-21 15:24:32.247] [WARN ] [SESSION] [session-1] {text}\n"
    quota = line("Observer stopped; skipped pending inputs, awaiting fresh activity {reason=quota}")
    busy = line("Generator paused for transport; preserving buffered work {pendingCount=3, released=0}")
    assert rows.trouble(look(quota + busy, aTotal=2), look(quota + busy, aTotal=2)) == (None, {})  # all of it is old
    for log, part in ((quota, "observer stopped: quota"), (busy, "observer paused: transport"), (quota + busy, "transport"),
                      (line("Observer failed {provider=claude, kind=auth_invalid} x"), "observer failed: auth_invalid"),
                      (line("SDK returned non-XML prose response and the queued batch has no try left — dropping it {outputClass=prose, preview=API Error: 400 x}"), "a batch met an API error"),
                      (line("Generator failed {provider=claude, error=x} x"), "observer failed: error"),
                      (line("Oversized field compression failed; falling back to truncation {field=tool_input, originalChars=20000} API Error: 529"), "shorten an input"),
                      (line("Conversation observation request failed; this turn is not observed {promptNumber=2} Claude standalone prompt failed (success): API Error: 529"), "API error")):
        error, lost = rows.trouble(look(), look(log))
        assert part in error and not lost, (log, error, lost)
    assert all(rows.LIMIT.search(rows.trouble(look(), look(x))[0]) for x in (quota, line("Observer failed {kind=auth_invalid}")))
    for reason in ("output_retry", "overflow", "drift", "provider_switch"):  # the inputs are kept: neither trouble nor a loss
        assert rows.trouble(look(), look(line(f"Generator paused for {reason}; preserving buffered work {{pendingCount=1}}"))) == (None, {})
    given_up = line("Batch parked: its paid-send budget is spent, so it is not resent {parkedMessageIds=[1]}") + line("Dropping the buffered summarize after its one rescue pass") \
        + line("Conversation observation request failed; this turn is not observed {promptNumber=2} aborted")
    given_up += line("SDK returned non-XML prose response and the queued batch has no try left — dropping it {outputClass=prose, preview=Nothing to note}")
    given_up += line("Oversized field compression unusable; falling back to truncation {reason=empty-or-timeout}") \
        + line("Oversized field too large to condense; falling back to truncation {maxTokens=1}") + line("Conversation observations could not be stored {promptNumber=2} x")
    assert rows.trouble(look(aTotal=2), look(given_up, aTotal=5, evictedParkedObserverInputsTotal=1)) \
        == (None, {"aTotal": 3, "batch given up": 2, "summary given up": 1, "observation failed": 1, "input cut": 2, "observation not stored": 1})


def test_call():
    good = rows.call({"code": 0, "stdout": stream(), "stderr": ""})
    assert good["error"] is None and good["session"] == SESSION and good["usage"] == {"fresh": 1, "cache_read": 3, "cache_write": 4, "output": 2}
    for r in ({"code": None, "stdout": "", "stderr": "timeout"}, {"code": 1, "stdout": "", "stderr": "x"},
              {"code": 0, "stdout": stream(is_error=True, result="API Error: 529"), "stderr": ""},
              {"code": 1, "stdout": stream(), "stderr": ""}, {"code": 0, "stdout": stream(subtype="error_during_execution"), "stderr": ""}):
        assert rows.call(r)["error"], r
    work, retry = {"type": "assistant", "message": {"content": []}}, {"type": "system", "subtype": "api_retry"}
    for seen, own in (([work], True), ([work, retry], False), ([], False)):  # out of time: at work, waiting for the API, nothing at all
        assert rows.call({"code": None, "stdout": "\n".join(map(json.dumps, seen)), "stderr": "timeout"})["own"] is own
    assert not good["own"]
    assert rows.LIMIT.search("You've hit your limit") and rows.LIMIT.search("You've hit your 5-hour limit · resets 7pm") and rows.LIMIT.search("api error: 429 rate_limit_error") and not rows.LIMIT.search("no verdict turn")


def test_transcript():
    seen = rows.transcript("\n".join(json.dumps(x) for x in (
        {"attachment": {"type": "instructions", "files": [{"type": "AutoMem", "content": "12345"}, {"type": "Project", "content": "no"}]}},
        {"attachment": {"type": "hook_success", "hookEvent": "SessionStart", "stdout": '{"hookSpecificOutput": {}}', "durationMs": 7}},
        {"attachment": {"type": "hook_additional_context", "hookEvent": "SessionStart", "content": ["a", "b"]}},
        {"attachment": {"type": "hook_system_message", "hookEvent": "SessionStart", "content": "for the user only"}},
        {"attachment": {"type": "hook_success", "hookEvent": "UserPromptSubmit", "stdout": "plain"}},
        {"type": "assistant", "message": {"content": [{"type": "text", "text": VERDICT}]}}, {"type": "queue-operation"})) + "\n{half a line")
    s = rows.shown(seen)
    assert s["index_chars"] == 5 and [h["text"] for h in s["hooks"]] == ["a\nb", "plain"] and s["slowest_ms"] == 7
    late, building = "engram: no recall for this prompt - the embedding model did not load in time", "engram: index is still building (3/9 notes)"
    hits = "engram semantic recall (x):\n- [project] n - d (/p)\n"
    s = rows.shown([{"attachment": {"type": "hook_success", "hookEvent": "UserPromptSubmit", "stdout": t}} for t in (f"{building}\n{late}\n", hits + building, hits, f"{building}\n")])
    assert s["no_recall"] == 2 and "".join(h["text"] for h in s["hooks"]) == hits * 2  # two prompts got notes, and only the notes are context
    assert not rows.has_verdict(seen, VERDICT)  # said by the model, not to it
    assert rows.has_verdict([{"type": "user", "message": {"content": f"FEEDBACK: {VERDICT}\n"}}], VERDICT)
    assert rows.has_verdict([{"type": "user", "message": {"content": [{"type": "text", "text": VERDICT}]}}], VERDICT)
    assert rows.note_change({"a.md": "1", "b.md": "1", "MEMORY.md": "1"}, {"b.md": "2", "c.md": "1", "MEMORY.md": "2"}) \
        == {"added": 1, "changed": 1, "removed": 1, "index": True}


def row(arm, number, index, reward=None, void=None, **change):
    zero = dict.fromkeys(rows.KINDS, 0)
    setup = {"length": 3, "stub": False, "model": "m", "effort": "low", "claude_code": "1", "bench": "b", "bench_image": "i", "image": "i", "tool": None, "harness": "h"}
    counted = {"reward": 0.5 if reward is None else reward, "queries": 1, "failure": None, "verdict_timeout": False, "processing": {}, "drifted": False, "shown": {"hook_chars": 0, "no_recall": 0}, "tokens": {"question": zero, "verdict": zero, "processing": None}}
    return {"arm": arm, "pass": number, "index": index, "void": void, **setup, **({"tokens": None, "tokens_complete": False, **({} if reward is None else {"reward": reward})} if void else counted), **change}


def test_analysis():
    whole = [row("builtin", 1, i) for i in range(3)]
    assert list(analyze.passes(whole)[0]) == [("builtin", 1)]
    for reason in ("no verdict turn", "engram inactive: x", "the wait for the tool's processing ran out after 9 s", "api error in the question: 529"):
        good, bad = analyze.passes([*whole[:2], row("builtin", 1, 2, void=reason)])
        assert not good and "incomplete" in bad["builtin", 1], reason
        assert "Passes that do not count: 1" in analyze.table([*whole[:2], row("builtin", 1, 2, void=reason)])
    assert analyze.passes([*whole, row("builtin", 1, 1, void="interrupted")])[0]  # asked again and answered: counts, the void row stays listed
    assert "interrupted" in analyze.table([*whole, row("builtin", 1, 1, void="interrupted")])
    full = [row("builtin", 1, i, length=40) for i in range(40)]
    assert "not closed" in analyze.passes(full)[1]["builtin", 1]
    assert analyze.passes([*full, row("builtin", 1, None, length=40)])[0]
    assert "own score" in analyze.passes([*full, row("builtin", 1, None, reward=0.4, length=40)])[1]["builtin", 1]
    assert "twice" in analyze.passes([*whole, row("builtin", 1, 1)])[1]["builtin", 1]
    assert "setups" in analyze.passes([*whole[:2], row("builtin", 1, 2, image="other")])[1]["builtin", 1]
    assert analyze.table([{**r, "stub": True} for r in whole]).startswith("**STUB")
    assert "at effort low" in analyze.table(whole)
    lossy = [row("claude-mem", 1, i, failure="timeout" if i else None, processing={"lost": {"xTotal": 2}}) for i in range(3)]
    assert "| claude-mem: 3 | 2 | 0 | 6 | 0 | 0 |" in analyze.table(lossy)
    five, nothing = {k: 5 for k in rows.KINDS}, {"verdict": None, "processing": None}
    void = [row("builtin", 1, 0, void="api error", tokens={"question": five, **nothing}, tokens_complete=True),  # before the grade: its own tokens
            row("builtin", 1, 1, void="x", reward=0.5, tokens={"question": five, "verdict": five, "processing": None}, tokens_complete=True),  # the counted row has the question's
            *[row("builtin", 2, 0, void="x", reward=0.5, tokens={"question": five, "verdict": five, "processing": None}, tokens_complete=True)] * 2,  # no counted row
            row("builtin", 1, 2, void="interrupted")]
    assert "| builtin | 5 | 30 / 10 | 45 / 15 | 0 / 0 | 1 |" in analyze.table([*whole, *void]) and "Void attempts" not in analyze.table(whole)
    for other in ([row("engram", 1, i, model="other") for i in range(3)], [row("builtin", 2, i, image="rebuilt") for i in range(3)],
                  [row("builtin", 2, i, tool="another commit") for i in range(3)], [row("builtin", 2, i, harness="edited") for i in range(3)]):
        try:
            analyze.table([*whole, *other])
        except SystemExit:
            continue
        raise AssertionError(f"passes of different setups in one table: {other[0]}")


def test_row_written_but_not_noted():
    with tempfile.TemporaryDirectory() as d:
        p = passes.Pass.__new__(passes.Pass)
        p.dir, p.arm, p.number, p.length, p.stub, p.env = Path(d), "builtin", 1, 0, True, {}
        p.s = {"done": 0, "graded": {"reward": 1.0, "success": True, "queries": 1, "failure": None, "used": {"output": 7}, "before": {"tool": {}}, "answered": {"tool": {}}}, "open": 0, "steps": []}
        assert p.run() == 0 and p.rows()[0]["reward"] == 1.0 and p.rows()[0]["tokens"]["question"] == {"output": 7}  # killed after the grade
        p.length = 1
        p.s = {"done": 0, "graded": {"steps": [["ANSWER", "x"]]}, "open": 0, "steps": []}
        (p.dir / "rows.jsonl").write_text(json.dumps(row("builtin", 1, 0)) + "\n")
        assert p.run() == 0 and p.s["done"] == 1 and p.s["steps"] == [[["ANSWER", "x"]]] and len(p.rows()) == 1


class Fake:
    """An agent's container in which everything goes well, except for what a test changes."""

    def __init__(self, arm, **change):
        self.arm, self.probes, self.saved = arm, 0, []
        self.verdict, self.feedback, self.stop_hook, self.idle = stream(), VERDICT, (0, ""), True
        self.tool = {"engram": {"errors": {}, "recalled": [SESSION], "pending": [SESSION], "curator": None},
                     "claude-mem": {"status": {}, "faults": [], "drops": [], "calls": {"haiku": [3, 1, 1, 1, 1]}, "observations": 1, "summaries": 1,
                                    "idle": True, "session": {"prompts": 2, "calls": 3}}}.get(arm, {})
        self.curate_code = self.code = 0
        self.log, self.unread = (0, "its log", ""), None
        self.curator = {"uuid": "u", "is_error": False, "num_turns": 3, "modelUsage": {}}
        self.__dict__.update(change)

    def exec(self, command, timeout, env=(), stdin=None):
        code, out, err = 0, "", ""
        if command.startswith("claude -p"):
            out = self.verdict
            code = self.code if '"result"' in out else None
        elif command.startswith("claude-mem"):
            code, err = self.stop_hook
        elif command.startswith("engram pending"):
            self.tool["pending"] = [json.loads(stdin)["session_id"]]
        elif command.startswith("engram curate"):
            self.tool, code = {**self.tool, "curator": self.curator, "pending": []}, self.curate_code
        elif command.startswith("cat ~/.claude-mem"):
            code, out, err = self.log
        elif command.startswith("cat"):
            hook = [{"attachment": {"type": "hook_additional_context", "hookEvent": EVENT[self.arm], "content": HOOK[self.arm]}}] if self.arm in HOOK else []
            out = "\n".join(json.dumps(x) for x in [*hook, {"type": "user", "message": {"content": self.feedback}}])
            if self.unread:
                code, out, err = self.unread
        return {"code": code, "stdout": out, "stderr": err}

    def probe(self, session=None):
        return {"notes": {}, "index_lines": 0, "tool": copy.deepcopy(self.tool), "load": 1.0}

    def wait_idle(self, limit):
        return {"ended": self.idle, "waited_s": 1, "state": {}}

    def save(self, dest):
        self.saved.append(dest.name)


AT_WORK = "\n".join(json.dumps(x) for x in ({"subtype": "init", "session_id": SESSION}, {"type": "assistant", "message": {"content": []}}))  # killed there


def question(d, arm, after=None, call=None, kind=Fake, **change):
    """Drive a question through the real settle(), grade() and after(). `after` changes the container once the grade is known,
    `call` is what Claude's one call of the question gives."""
    p = passes.Pass.__new__(passes.Pass)
    p.dir, p.arm, p.number, p.at, p.stamp, p.wait_limit, p.env, p.stub = Path(d), arm, 1, 0, "x", 9, {}, True
    p.s, p.ready, p.restored, p.agent = {"done": 0, "graded": None, "open": None, "steps": []}, None, False, kind(arm)
    p.open()
    p.agent.__dict__.update(change)
    p.session = SESSION
    if call:
        good, p.agent.verdict = p.agent.verdict, call
        p.ask("claude -p", 9)
        p.agent.verdict = good
    p.begin = lambda: None
    p.agent.stop = lambda: None
    try:
        p.settle()
        p.grade({"index": 0, "steps": [], "reward": 1.0, "success": True, "queries": 0, "failure": None, "feedback": VERDICT, "memory": ""})
        p.agent.__dict__.update(after or {})
        p.used = None  # what a runner started anew knows of the question is in `graded`
        p.after()
    except passes.Void as e:  # as stretch() and go() do it
        p.stopped = e.limit
        p.failed(e)
        p.write(0, str(e), **e.cost)
        return p, str(e)
    return p, None


def test_cost_of_a_void_attempt():
    used, tool = {k: 9 for k in rows.KINDS}, Fake("claude-mem").tool
    with tempfile.TemporaryDirectory() as d:  # the benchmark fails at its closing step, after the last question got its row
        p, _ = question(d, "claude-mem")
        e = passes.Void("the benchmark's container ended early")
        p.failed(e)
        assert e.cost["tokens"] == {"question": None, "verdict": None, "processing": None} and "reward" not in e.cost and e.cost["tokens_complete"], e.cost
    with tempfile.TemporaryDirectory() as d:  # graded, but no counted row: what the observer used before the grade is in the void table
        busy = {"tool": {**tool, "calls": {"haiku": [5, 3, 3, 3, 3]}}}
        p, _ = question(d, "claude-mem", after={"feedback": "something else"}, **busy)
        old = {**row("claude-mem", 1, 0), **p.rows()[0]}
        assert old["tokens"]["before_grade"] == {k: 2 for k in rows.KINDS} and not any(old["tokens"]["processing"].values()), old["tokens"]
        assert analyze.wasted([old, old])[-1].endswith("| 6 / 2 | 0 |"), analyze.wasted([old, old])  # two tries after the grade, one question
        assert analyze.wasted([old, row("claude-mem", 1, 0)])[-1].endswith("| 0 / 0 | 0 |")  # a counted row has it
        assert (Path(d) / "raw" / "q01" / "x" / "claude-mem.log").read_text() == "its log"
    with tempfile.TemporaryDirectory() as d:  # void before the grade
        p, _ = question(d, "claude-mem", tool={**tool, "faults": ["an observation met an API error"]})
        assert (Path(d) / "raw" / "q01" / "x" / "claude-mem.log").exists()
    with tempfile.TemporaryDirectory() as d:  # what could not be read says so, instead of looking like a tool or a session that said nothing
        p, reason = question(d, "claude-mem", log=(None, "half", "timeout"), unread=(1, "", "No such container"))
        kept = {f: (Path(d) / "raw" / "q01" / "x" / f).read_text() for f in ("claude-mem.log", "transcript.jsonl")}
        assert reason and kept["claude-mem.log"].startswith("half\n") and "None: timeout" in kept["claude-mem.log"] and "1: No such container" in kept["transcript.jsonl"], kept
    for late, turn in (({}, {"fresh": -8, "cache_read": -6, "cache_write": -5, "output": -7}), ({"verdict": stream(is_error=True)}, dict.fromkeys(rows.KINDS, 0))):
        with tempfile.TemporaryDirectory() as d:  # a good turn that reports less than the question did must be seen, a refused one is no surprise
            big = stream(modelUsage={"m": {"inputTokens": 9, "outputTokens": 9, "cacheReadInputTokens": 9, "cacheCreationInputTokens": 9}})
            p, _ = question(d, "builtin", after=late, call=big)
            assert p.rows()[0]["tokens"]["question"] == used and p.rows()[0]["tokens"]["verdict"] == turn, p.rows()[0]["tokens"]


def test_a_faulty_question_writes_no_row():
    old = Fake("claude-mem").tool
    before_grade = [("engram", {"tool": {**Fake("engram").tool, "recalled": []}}), ("engram", {"tool": {**Fake("engram").tool, "pending": []}}),
                    ("engram", {"tool": {**Fake("engram").tool, "errors": {"index-error": "x"}}}), ("claude-mem", {"idle": False}),
                    ("claude-mem", {"tool": {**old, "faults": ["observer stopped: quota"]}}), ("claude-mem", {"tool": {**old, "session": None}})]
    after_grade = [(arm, {"verdict": stream(is_error=True, result="API Error: 529")}) for arm in analyze.ARMS] \
        + [(arm, {"feedback": "something else"}) for arm in analyze.ARMS] + [("builtin", {"verdict": ""})] \
        + [("engram", {"curator": None}), ("engram", {"curate_code": None}), ("claude-mem", {"idle": False}), ("claude-mem", {"tool": {**old, "faults": ["observer paused: rate_limit"]}}),
           ("claude-mem", {"stop_hook": (None, "timeout")}), ("claude-mem", {"stop_hook": (0, "claude-mem: no plugin, continuing without memory")})]
    for arm in analyze.ARMS:
        with tempfile.TemporaryDirectory() as d:
            p, reason = question(d, arm)
            assert reason is None and [r["reward"] for r in p.rows()] == [1.0] and p.s["done"] == 1 and p.agent.saved == ["answered.tar", "processed.tar"], (arm, reason)
    for arm in analyze.ARMS:  # Claude ran out of time in the question, and in the verdict turn too: counted in every arm, no second try
        for late in ({}, {"verdict": AT_WORK}):
            with tempfile.TemporaryDirectory() as d:
                tool = {"tool": {**Fake(arm).tool, "pending": []}} if arm == "engram" else {}  # the killed call queued nothing
                p, reason = question(d, arm, after=late, call=AT_WORK, **tool)
                assert reason is None and len(p.rows()) == 1 and p.rows()[0]["verdict_timeout"] is bool(late), (arm, late, reason)
    for arm, change in before_grade:
        with tempfile.TemporaryDirectory() as d:
            p, reason = question(d, arm, **change)
            assert reason and all(r["void"] and "reward" not in r and r["tokens_complete"] is not None for r in p.rows()) and not p.s["graded"] and not p.agent.saved, (arm, change)  # no grade yet: may be asked again
    for arm, change in after_grade:
        with tempfile.TemporaryDirectory() as d:
            p, reason = question(d, arm, after=change)
            assert reason and all(r["void"] and r["reward"] == 1.0 and r["tokens"]["question"] for r in p.rows()) and p.s["graded"] and p.agent.saved == ["answered.tar"], (arm, change)  # graded: never asked again


def test_no_answer_text_in_a_row():
    """What a reply says never reaches rows.jsonl and never looks like a usage limit; what the API says does stop the runner."""
    done = {"uuid": "u", "is_error": False, "num_turns": 3, "modelUsage": {"m": {"outputTokens": 7}}}
    said = {"errors": {"auto-error": f"2026-12-21T10:00:00Z uncleared: {ANSWER}"}, "recalled": [SESSION], "pending": [SESSION], "curator": done}
    refused = {**said, "errors": {"auto-error": "2026-12-21T10:00:00Z exit 1: You've hit your 5-hour limit · resets 7:05pm (UTC); not cleared: x"}, "curator": {**done, "is_error": True}}

    class Curates(Fake):
        def exec(self, command, timeout, env=(), stdin=None):
            r = super().exec(command, timeout, env, stdin)
            if command.startswith("engram curate"):
                self.tool = self.left
                return {"code": 1, "stdout": "", "stderr": f"engram curate auto: {self.left['errors']['auto-error']}"}
            return r

    cases = [("engram", {"left": said, "__class__": Curates}, False, "auto-error"), ("engram", {"left": refused, "__class__": Curates}, True, "auto-error"),
             ("builtin", {"verdict": stream(result=ANSWER), "code": 1}, False, "bad exit"),
             ("builtin", {"verdict": stream(is_error=True, result=f"You've hit your limit {ANSWER}")}, True, "an error result"),
             ("claude-mem", {"stop_hook": (0, f"claude-mem: {ANSWER}")}, True, "Stop hook failed")]
    for arm, change, stops, part in cases:
        with tempfile.TemporaryDirectory() as d:
            p, reason = question(d, arm, after={k: v for k, v in change.items() if k != "__class__"}, kind=change.get("__class__", Fake))
            text = (Path(d) / "rows.jsonl").read_text()
            assert part in reason and p.stopped is stops, (arm, reason, p.stopped)
            assert not any(x in text for x in ("4711", "SELECT", "limit")) and p.rows()[0]["reward"] == 1.0, text
            assert arm != "engram" or p.rows()[0]["tokens"]["processing"]["output"] == 7


def test_harness_changed():
    with tempfile.TemporaryDirectory() as d:
        p = passes.Pass.__new__(passes.Pass)
        p.dir, p.arm, p.number, p.stub, p.env = Path(d), "builtin", 1, True, {"harness": "another"}
        try:
            p.write(0, None, reward=1.0)
        except SystemExit:
            assert not p.rows()
        else:
            raise AssertionError("a row of a changed harness was written")


def test_scan_after_a_crash():
    with tempfile.TemporaryDirectory() as d:
        p = passes.Pass.__new__(passes.Pass)
        p.dir, p.arm = Path(d), "claude-mem"
        p.stub, p.length, p.number, p.env, p.s = True, 1, 1, {}, {"done": 0, "graded": None, "open": None, "steps": []}

        def crash():
            (p.dir / "raw.txt").write_text("stub-token")
            raise RuntimeError("probe")
        p.stretch = crash
        try:
            p.run()
        except SystemExit as e:  # the scan's own exit, although the run died of something else
            assert "credential" in str(e)
        else:
            raise AssertionError("no scan after a crash")


def test_interval():
    for df, t in ((1, 12.706), (2, 4.303), (4, 2.776), (30, 2.042)):
        assert abs(analyze.quantile(df) - t) < 0.002, (df, analyze.quantile(df))
    d, (low, high), word = analyze.difference([0.8, 0.82, 0.81], [0.6, 0.62, 0.61])
    assert word == "better" and abs(d - 0.2) < 1e-9 and abs(high - 0.2 - 2.776 * 0.01 * (2 / 3) ** 0.5) < 1e-4 and low > 0
    assert analyze.difference([0.6, 0.62, 0.61], [0.8, 0.82, 0.81])[2] == "worse"
    assert analyze.difference([0.6, 0.9], [0.5, 0.8])[2] == "cannot tell"
    assert analyze.difference([0.9], [0.1, 0.2])[2].startswith("cannot tell")


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok", name)
