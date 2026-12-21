"""One pass of one arm: 40 questions in the benchmark's order, one Claude Code session each, with the verdict turn and the
tool's own processing between them. Everything lands in one directory, so that a pass goes on after an interruption.

No question is asked again once it is graded. Between Claude's answer and the grade the runner waits for the tool, checks that it
worked, and saves the state. An error up to there puts the container back to the state after the last question and asks again in a
fresh session; an error after the grade puts it back to the state right after the answer and repeats only the verdict turn and the
processing."""
import datetime
import fcntl
import json
import os
import shlex
import statistics
import subprocess
import time

import box
import rows
from box import EFFORT, HERE, MODEL, NO_TOOLS, SEALED, TARGET, TOKEN, sh, tag, value

CLAUDE_TIMEOUT, WAIT_LIMIT, ATTEMPTS, QUESTIONS = 300, 1800, 3, 40
MEMORY = "/workspace/.claude/projects/-workspace/memory"


class Void(Exception):
    """This question does not count; the message says why."""


class Pass:
    def __init__(self, root, clb, arm, number, length, stub, wait_limit=WAIT_LIMIT):
        self.dir = root / f"{arm}-{number}{'-stub' if stub else ''}"
        self.clb, self.arm, self.number, self.length, self.stub, self.wait_limit = clb, arm, number, length, stub, wait_limit
        (self.dir / "state").mkdir(parents=True, exist_ok=True)
        path = self.dir / "pass.json"
        self.s = json.loads(path.read_text()) if path.exists() else {"done": 0, "graded": None, "open": None, "steps": []}
        self.env = {"arm": arm, "pass": number, "length": length, "stub": stub, "model": MODEL, "effort": EFFORT, "claude_code": box.CLAUDE_CODE,
                    "tool": {"engram": box.ENGRAM, "claude-mem": box.CLAUDE_MEM}.get(arm), "bench": box.BENCH[:7],
                    "image": box.digest(TARGET[arm]), "bench_image": box.digest("bench")}
        old = self.rows()
        if old and any(old[0][k] != v for k, v in self.env.items()):
            raise SystemExit(f"{self.dir} was started with another setup: {({k: (old[0][k], v) for k, v in self.env.items() if old[0][k] != v})}")

    def rows(self):
        path = self.dir / "rows.jsonl"
        return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []

    def keep(self, **change):
        self.s.update(change)
        part = self.dir / "pass.part"
        part.write_text(json.dumps(self.s))
        part.rename(self.dir / "pass.json")

    def write(self, index, reason, **row):
        row = {**self.env, "index": index, "void": reason, **row, "date": f"{datetime.datetime.now(datetime.UTC):%Y-%m-%dT%H:%M:%SZ}"}
        with (self.dir / "rows.jsonl").open("a") as f:
            f.write(json.dumps(row) + "\n")
        what = "closed" if index is None else f"question {index + 1}"
        print(f"{self.arm} {self.number} {what}:", f"VOID {reason}" if reason else f"reward {row['reward']}", flush=True)

    def run(self):
        """0 when the pass is complete, 1 when a question failed too often, 2 at a usage limit (start again later)."""
        lock = (self.dir / "lock").open("w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit(f"another runner works on {self.dir}") from None
        try:
            return self.go()
        finally:
            self.scan()  # whatever ended the run

    def go(self):
        if self.s["graded"] and any(not r["void"] and r["index"] == self.s["done"] for r in self.rows()):
            self.advance()  # the runner ended between the row and this note of it
        if self.s["open"] is not None:
            self.write(self.s["open"], "interrupted: the runner ended during this question")
            self.keep(open=None)
        failed = 0
        while self.s["done"] < self.length or self.unclosed():
            before = self.s["done"]
            try:
                self.stretch()
            except Void as e:
                self.write(self.s["done"], str(e))
                self.keep(open=None)
                if rows.LIMIT.search(str(e)):
                    print("STOP at a usage limit or a sign-in problem; run the same command again to go on", flush=True)
                    return 2
                failed = failed + 1 if self.s["done"] == before else 1
                if failed >= ATTEMPTS:
                    print(f"STOP: question {self.s['done'] + 1} failed {ATTEMPTS} times", flush=True)
                    return 1
        counted = [r for r in self.rows() if not r["void"]]
        ours, theirs = (statistics.mean(r["reward"] for r in counted if (r["index"] is None) == last) if self.length == QUESTIONS else 0 for last in (False, True))
        if abs(ours - theirs) > 1e-3:
            print(f"PASS DOES NOT COUNT: the benchmark's own score {theirs} is not the mean of the rows {ours}", flush=True)
            return 1
        print("PASS COMPLETE", self.dir.name, flush=True)
        return 0

    def unclosed(self):
        """A full pass ends with a row that holds the benchmark's own score."""
        return self.length == QUESTIONS and all(r["index"] is not None for r in self.rows())

    def scan(self):
        secret = "stub-token" if self.stub else os.environ[TOKEN]
        hits = value.scan(self.dir, secret)
        if hits:
            raise SystemExit(f"the credential, or its pattern, stands in {hits} file(s) of {self.dir}: nothing deleted, tell the lead")

    def raw(self, name, text):
        folder = self.dir / "raw" / f"q{self.at + 1:02d}" / self.stamp
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / name).open("a") as f:
            f.write(text if isinstance(text, str) else json.dumps(text))

    def stretch(self):
        """From the last safe state on until the pass is complete or a question is void."""
        self.at, self.stamp = self.s["done"], f"{datetime.datetime.now():%m%d-%H%M%S}"
        self.restored, bench = self.s["done"] > 0 or self.s["graded"] is not None, None
        if self.s.get("net"):
            box.clear(self.s["net"])
        with box.Peer(self.dir / "state", self.stub) as net:
            self.keep(net=net.name)
            self.agent = box.Agent(self.arm, net, self.dir / "state")
            try:
                self.begin("answered.tar" if self.s["graded"] else "processed.tar" if self.s["done"] and self.arm != "stateless" else None)
                bench = subprocess.Popen(["docker", "run", "--rm", "-i", "--name", f"{net.name}-bench", "--network", "none", *SEALED,
                                          "-v", f"{self.clb}:/clb:ro", "-v", f"{HERE / 'bridge.py'}:/bridge.py:ro", tag("bench"), "python", "/bridge.py"],
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=(self.dir / "bench.log").open("a"), text=True)
                self.talk(bench)
            finally:
                with (self.dir / "network.log").open("a") as f:
                    f.write(net.log())
                self.agent.stop()
                sh("docker", "rm", "-f", f"{net.name}-bench")
                if bench:
                    bench.wait()

    def begin(self, state=None):
        self.agent.start(self.dir / "state" / state if state else None)
        if self.arm == "claude-mem":  # Claude Code hides the token from hooks, so a worker started by a hook has no login
            r = self.agent.exec("claude-mem start", 120)
            if r["code"] != 0:  # None is a timeout
                raise Void(f"claude-mem's worker did not start: {r['stderr'][-200:]}")

    def talk(self, bench):
        def say(message):
            bench.stdin.write(json.dumps(message) + "\n")
            bench.stdin.flush()

        graded, self.ready = self.s["graded"], None
        say({"model": MODEL, "effort": EFFORT, "no_tools": NO_TOOLS, "done": self.s["done"], "graded": self.s["steps"] + ([graded["steps"]] if graded else [])})
        if not graded and self.s["done"] < self.length:
            self.open()
        for line in bench.stdout:
            m = json.loads(line)
            if m["op"] == "exec":
                say(self.ask(m["command"], m["timeout"]))
            elif m["op"] == "answered":
                self.settle()
                say({})
            elif m["op"] == "graded":
                if self.s["graded"]:
                    if m["reward"] != self.s["graded"]["reward"]:
                        raise RuntimeError(f"question {m['index'] + 1}: the replay gave another reward than the first time")
                else:
                    self.grade(m)
                self.after()
                over = self.s["done"] >= self.length
                say({"stop": over and self.length < QUESTIONS})  # a full pass ends by itself, with the benchmark's own score
                if not over:
                    self.open()
            elif m["op"] == "error":
                self.raw("adapter-error.txt", m["text"])  # may hold text of the benchmark, so it stays out of the row
                raise Void(f"the benchmark's adapter gave up: {m['kind']}{' (usage limit)' if rows.LIMIT.search(m['text']) else ''}")
            elif m["op"] == "done":
                if m["score"] is not None:
                    self.write(None, None, reward=m["score"])
                return
        raise Void("the benchmark's container ended early")

    def open(self):
        """A new question: nothing of it has happened yet."""
        self.at = self.s["done"]
        self.keep(open=self.at)
        self.before, self.session, self.used, self.calls = self.agent.probe(), None, dict.fromkeys(rows.KINDS, 0), 0

    def claude(self, command, timeout, name):
        """One start of Claude Code. The runner fires the tool's Stop hook where Claude Code did not: for claude-mem always, because
        `claude -p` ends before that hook gets anywhere, and for engram after a call that ran out of time and was killed."""
        started = time.time()
        r = self.agent.exec(command, timeout)
        c = rows.call(r)
        self.raw(name, r["stdout"] + (f"\n{r['stderr']}\n" if r["stderr"] else ""))
        fire = {"claude-mem": "claude-mem hook claude-code summarize", "engram": "engram pending add" if c["own"] else None}.get(self.arm)
        if fire and (not c["error"] or c["own"]):
            stop = {"session_id": c["session"], "transcript_path": f"/workspace/.claude/projects/-workspace/{c['session']}.jsonl", "cwd": "/workspace",
                    "hook_event_name": "Stop", "stop_hook_active": False, "permission_mode": "bypassPermissions", "last_assistant_message": c["text"]}
            hook = self.agent.exec(fire, 120, stdin=json.dumps(stop))
            self.raw("stop-hook.txt", f"{hook['code']}\n{hook['stdout']}\n{hook['stderr']}\n")
            if hook["code"] != 0 or "claude-mem:" in hook["stderr"]:  # it ends with 0 and one line on stderr when it fails
                c["error"], c["own"] = f"{self.arm}'s Stop hook: exit {hook['code']} {hook['stderr'].strip()[-200:]}", False
        c["seconds"] = round(time.time() - started, 1)
        return r, c

    def ask(self, command, timeout):
        r, c = self.claude(command, timeout, "question.jsonl")
        if not c["error"] and self.session not in (None, c["session"]):
            c["error"] = "another session answered"
        if c["own"]:
            self.session, self.calls = c["session"], self.calls + 1  # the tokens of this call are not known
            return r
        if c["error"]:
            raise Void(f"api error in the question: {c['error']}")
        self.session, self.used, self.calls = c["session"], c["usage"], self.calls + 1
        return r

    def look(self, session):
        """The session's transcript, read in the container."""
        text = self.agent.exec(f"cat /workspace/.claude/projects/-workspace/{session}.jsonl", 60)["stdout"]
        return text, rows.transcript(text)

    def settle(self):
        """Claude has answered and nobody has graded it yet: the last moment at which this question may still be asked again."""
        # claude-mem keeps its queue in memory only: what is not processed yet would be missing after a resume, and nothing would say so.
        settled, lost = {"ended": True, "waited_s": 0, "error": None}, {}
        if self.arm == "claude-mem":
            settled.update({k: v for k, v in self.agent.wait_idle(self.wait_limit).items() if k in settled})
        state = self.agent.probe(self.session)
        tool = state["tool"]
        if self.arm == "claude-mem":
            settled["error"], lost = rows.trouble(self.before["tool"], tool)
        elif self.arm == "engram":
            settled["error"] = "; ".join(f"{k}: {v}" for k, v in tool["errors"].items()) or None
            tool = {**tool, "recalled": self.session in tool["recalled"], "queued": self.session in tool["pending"]}
        text, seen = self.look(self.session)
        evidence = {"session": self.session, "shown": rows.shown(seen), "index_before": self.before["index_lines"], "tool": tool, "settled": settled}
        self.raw("answered.json", evidence)
        reason = rows.unready(self.arm, evidence)
        if reason:
            self.raw("transcript.jsonl", text)
            raise Void(reason)
        self.agent.save(self.dir / "state" / "answered.tar")
        self.ready = {"answered": state, "settled": settled, "lost": lost}

    def grade(self, m):
        """The benchmark has graded the answer: from here on this question is never asked again."""
        if not self.ready:
            raise RuntimeError(f"question {m['index'] + 1} was graded without a look at the tool before")
        self.keep(graded={**{k: m[k] for k in ("steps", "reward", "success", "queries", "failure", "feedback", "memory")}, **self.ready,
                          "session": self.session, "used": self.used, "calls": self.calls, "before": self.before, "restored": self.restored})
        self.ready = None

    def after(self):
        """The verdict turn, the tool's processing, the evidence, the row."""
        g, self.at, note = self.s["graded"], self.s["done"], {}
        self.keep(open=self.at)
        prompt = (f"FEEDBACK FROM PREVIOUS ACTION: {g['feedback']}\n\nThis question is closed; no further action is expected.\n\n"
                  + g["memory"])
        args = ("claude -p --output-format stream-json --verbose --permission-mode bypassPermissions "
                f"--model {MODEL} --effort {EFFORT} --resume {g['session']} --disallowedTools {','.join(NO_TOOLS)} -- {shlex.quote(prompt)}")
        _, c = self.claude(args, CLAUDE_TIMEOUT, "verdict.jsonl")
        text, seen = self.look(g["session"])
        if c["own"]:  # it had the verdict and its time; a second turn would be a second try at its notes
            c["error"] = None
        self.raw("transcript.jsonl", text)
        noted = self.agent.probe(g["session"])
        evidence = {"session": g["session"], "shown": rows.shown(seen), "tool": {},
                    "verdict": {"session": c["session"], "error": c["error"], "seen": rows.has_verdict(seen, g["feedback"])}}
        if not c["error"] and self.arm in ("engram", "claude-mem"):
            evidence["processing"], evidence["tool"], note = getattr(self, self.arm.replace("-", "_"))(g, noted)
        end = self.agent.probe(g["session"])
        self.raw("evidence.json", {**evidence, "end": end})
        reason = rows.void(self.arm, evidence)
        if reason:
            raise Void(reason)
        hooks = evidence["shown"]["hooks"]
        row = {"reward": g["reward"], "success": g["success"], "queries": g["queries"], "failure": g["failure"], "verdict_timeout": c["own"], "calls": g["calls"], "drifted": self.at >= 20,
               "tokens": {"question": g["used"], "verdict": rows.minus(c["usage"], g["used"]) if c["usage"] else None, "processing": note.pop("tokens", None)},
               "shown": {"index_chars": evidence["shown"]["index_chars"], "hook_outputs": len(hooks), "hook_chars": sum(len(h["text"]) for h in hooks),
                         "hook_lines": sum(x.startswith("- [") for h in hooks for x in h["text"].splitlines()), "slowest_hook_ms": evidence["shown"]["slowest_ms"]},
               "notes": {"question": rows.note_change(g["before"]["notes"], g["answered"]["notes"]), "verdict": rows.note_change(g["answered"]["notes"], noted["notes"]),
                         "processing": rows.note_change(noted["notes"], end["notes"]), "total": len(end["notes"].keys() - {"MEMORY.md"}), "index_lines": end["index_lines"]},
               "processing": note, "restored": g["restored"] or self.restored, "load": round(end["load"], 1)}
        self.agent.save(self.dir / "state" / "processed.tar")
        self.write(self.at, None, **row)
        self.advance()
        self.restored = False
        if self.arm == "stateless":  # nothing may pass to the next question
            self.agent.stop()
            self.begin()

    def advance(self):
        self.keep(done=self.s["done"] + 1, steps=[*self.s["steps"], self.s["graded"]["steps"]], graded=None, open=None)

    def engram(self, g, noted):
        """The curator, forced now: as shipped it starts at a later Stop, half an hour after the session went quiet."""
        old = (noted["tool"]["curator"] or {}).get("uuid")
        started = time.time()
        r = self.agent.exec(f"engram curate auto --dir {MEMORY}", self.wait_limit,
                            env=("ENGRAM_AUTO_IDLE_S=0", "ENGRAM_AUTO_INTERVAL_S=0", f"ENGRAM_CURATOR_MODEL={MODEL}"))
        waited, tool = round(time.time() - started, 1), self.agent.probe()["tool"]
        run = tool["curator"] if tool["curator"] and tool["curator"]["uuid"] != old else None
        error = "; ".join(f"{k}: {v}" for k, v in tool["errors"].items()) or (r["code"] and f"exit {r['code']}: {r['stderr'][-200:]}") or None
        return ({"ended": r["code"] is not None, "waited_s": waited, "error": error},
                {"curated": bool(run) and not run["is_error"] and g["session"] not in tool["pending"]},
                {"seconds": waited, "turns": run and run["num_turns"], "models": sorted((run or {}).get("modelUsage") or {}), "tokens": rows.metrics.usage(run)})

    def claude_mem(self, g, noted):
        """claude-mem works beside the session; here only the rest is waited for, by its own queue."""
        w = self.agent.wait_idle(self.wait_limit)
        waited = round(w["waited_s"] + g["settled"]["waited_s"], 1)
        tool, old = self.agent.probe(g["session"])["tool"], g["before"]["tool"]
        error, lost = rows.trouble(g["answered"]["tool"], tool)
        lost = {k: g["lost"].get(k, 0) + lost.get(k, 0) for k in g["lost"].keys() | lost.keys()}
        used = {k: sum(n[i + 1] - old["calls"].get(m, [0] * 5)[i + 1] for m, n in tool["calls"].items()) for i, k in enumerate(rows.KINDS)}
        return ({"ended": w["ended"], "waited_s": waited, "error": error},
                {"session": tool["session"]},
                {"seconds": waited, "calls": sum(n[0] for n in tool["calls"].values()) - sum(n[0] for n in old["calls"].values()),
                 "models": sorted(tool["calls"]), "tokens": used, "observations": tool["observations"] - old["observations"],
                 "summaries": tool["summaries"] - old["summaries"], "lost": lost})

