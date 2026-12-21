"""Shared kit of the automatic-curation tests: a scripted `claude` on PATH, transcript writers, the Stop hook."""
import io
import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from cogscribe import auto, pending
from cogscribe.cli import main
from cogscribe.state import state_dir

NOTE = "---\nname: n\ndescription: d\ntype: project\n---\nbody\n"

# A stand-in for `claude` on PATH: records argv, cwd and COGSCRIBE_CURATOR, then acts by FAKE_CLAUDE_MODE.
FAKE = """#!{python}
import json, os, re, shlex, sys, time
prompt = sys.stdin.read()
with open(os.environ["FAKE_CLAUDE_LOG"], "a") as f:
    f.write(json.dumps({{"argv": sys.argv[1:], "prompt": prompt, "cwd": os.getcwd(), "env": sorted(os.environ),
                        "extracts": [open(x).read() for x in sorted(os.listdir(".")) if x.endswith(".txt")],
                        "curator": os.environ.get("COGSCRIBE_CURATOR")}}) + "\\n")
mode = os.environ.get("FAKE_CLAUDE_MODE", "ok")
if mode in ("sleep", "orphan"):
    import subprocess
    if mode == "orphan":  # a tool child in its own session: survives killpg and keeps our stdout/stderr open
        kid = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
        open(os.environ["FAKE_CLAUDE_LOG"] + ".orphan", "w").write(str(kid.pid))
    open(os.environ["FAKE_CLAUDE_LOG"] + ".pid", "w").write(str(os.getpid()))
    time.sleep(60)
if mode == "exit":
    print(os.environ.get("FAKE_CLAUDE_ERR", "boom"), file=sys.stderr)
    sys.exit(3)
if mode == "applyfail":  # an apply the curator cannot fix: per the prompt, nothing is cleared
    from cogscribe.cli import main
    store = re.findall(r"--dir (\\S+)`", prompt)[-1]
    open("cs.json", "w").write('{{"changes": [{{"op": "BOGUS"}}]}}')  # the cwd: the run's temp dir
    assert main(["curate", "apply", "cs.json", "--dir", store]) != 0
if mode.startswith("requeue"):  # the owner resumes s1 mid-run (a new Stop) before the curator clears it, or fails
    from cogscribe import pending
    store = re.findall(r"--dir (\\S+)`", prompt)[-1]
    pending.add(store, "s1", pending.load(store)["s1"]["transcript_path"])
    mode = "ok" if mode == "requeue" else "noclear"
if mode == "firstnote":  # the curator writes its first note with bare `cogscribe`, as its Bash calls do
    import subprocess
    store = re.findall(r"--dir (\\S+)`", prompt)[-1]
    open("cs.json", "w").write(json.dumps({{"changes": [{{"op": "ADD", "path": "first.md", "name": "first",
        "description": "d", "type": "project", "body": "b", "confidence": 0.9, "reason": "r"}}]}}))
    subprocess.run(["cogscribe", "curate", "apply", "cs.json", "--dir", store], check=True)
    mode = "ok"
if mode == "ok":  # the run's own clear command: the last one in the prompt (the skill text names a generic one)
    from cogscribe.cli import main
    main(shlex.split(re.findall(r"`(cogscribe pending clear [^`]*)`", prompt)[-1])[1:])
# the failure shapes of claude 2.1.353 (probed): an outage, and parts that do not fit the context
reasons = {{"api_error": "api_error", "too_long": "prompt_too_long", "is_error": "max_turns"}}
print("a warning line before the JSON")
print(json.dumps({{"type": "result", "subtype": "error_max_turns" if mode == "is_error" else "success",
                  "is_error": mode in reasons, "terminal_reason": reasons.get(mode, "completed"), "num_turns": 4,
                  "result": os.environ.get("FAKE_CLAUDE_RESULT", "curator says done")}}))
sys.exit(1 if mode in reasons else 0)
"""


@pytest.fixture
def env(tmp_path, monkeypatch):
    mem = tmp_path / "mem"
    mem.mkdir()
    (mem / "a.md").write_text(NOTE)
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "claude").write_text(FAKE.format(python=sys.executable))
    (bin_ / "claude").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))  # the machine-wide lock lives under ~/.cache
    monkeypatch.setenv("FAKE_CLAUDE_LOG", str(tmp_path / "calls.jsonl"))
    for k in [*auto.KNOBS, "COGSCRIBE_AUTO", "COGSCRIBE_CURATOR", "COGSCRIBE_DISABLE", "FAKE_CLAUDE_MODE"]:
        monkeypatch.delenv(k, raising=False)
    calls = lambda: [json.loads(ln) for ln in (tmp_path / "calls.jsonl").read_text().splitlines()] \
        if (tmp_path / "calls.jsonl").exists() else []
    return SimpleNamespace(mem=mem, tmp=tmp_path, calls=calls)


def rec(text, age_s=7200.0, role="user", **kw):
    """One transcript record as Claude Code writes it, `age_s` seconds old."""
    ts = datetime.fromtimestamp(time.time() - age_s, UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    content = text if role == "user" and isinstance(text, str) else \
        [{"type": "text", "text": text}] if isinstance(text, str) else text
    return {"type": role, "timestamp": ts, "message": {"role": role, "content": content}, **kw}


def write(path, records, idle_s=None, mode="w"):
    """Write (or append) records; `idle_s` sets how long ago the transcript last changed."""
    with open(path, mode) as f:
        f.writelines(json.dumps(r) + "\n" for r in records)
    if idle_s is not None:
        os.utime(path, (time.time() - idle_s,) * 2)
    return path


def queue(env, sid, idle_s=7200, queued_s=60, text=None, records=None):
    """A queued session: `records`, else one user record of `text`, last changed `idle_s` seconds ago."""
    t = write(env.tmp / f"{sid}.jsonl", records or [rec(text or f"said in {sid}", idle_s)], idle_s)
    pending.add(env.mem, sid, str(t))
    q = pending.load(env.mem)
    q[sid]["ts"] = time.time() - queued_s
    pending._save(env.mem, q)
    return t


def err(env):
    f = state_dir(env.mem) / auto.ERROR_FILE
    return f.read_text() if f.exists() else None


def hook_out(monkeypatch, capsys, mem):
    capsys.readouterr()
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"prompt": "hi"})))  # a skipped prompt still shows it
    assert main(["hook", "--dir", str(mem)]) == 0
    return capsys.readouterr().out


@pytest.fixture
def spawns(monkeypatch):
    got, real = [], subprocess.Popen

    def popen(argv, **kw):  # git (the journal) runs for real; the curator spawn is recorded
        return got.append((argv, kw)) if argv[0] == sys.executable else real(argv, **kw)

    popen.real = real

    monkeypatch.setattr(subprocess, "Popen", popen)
    return got


def stop(monkeypatch, mem, sid="current", transcript="/nonexistent/t"):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"session_id": sid, "transcript_path": str(transcript)})))
    return main(["pending", "add", "--dir", str(mem)])
