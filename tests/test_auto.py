"""engram curate auto: the Stop hook starts a detached headless curator over a store's idle queued sessions."""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from engram import auto, journal, pending
from engram.cli import main

NOTE = "---\nname: n\ndescription: d\ntype: project\n---\nbody\n"

# A stand-in for `claude` on PATH: records argv, cwd and ENGRAM_CURATOR, then acts by FAKE_CLAUDE_MODE.
FAKE = """#!{python}
import json, os, re, shlex, sys, time
prompt = sys.stdin.read()
with open(os.environ["FAKE_CLAUDE_LOG"], "a") as f:
    f.write(json.dumps({{"argv": sys.argv[1:], "prompt": prompt, "cwd": os.getcwd(), "env": sorted(os.environ),
                        "curator": os.environ.get("ENGRAM_CURATOR")}}) + "\\n")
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
    from engram.cli import main
    store = re.findall(r"--dir (\S+)`", prompt)[-1]
    open("cs.json", "w").write('{{"changes": [{{"op": "BOGUS"}}]}}')  # the cwd: the run's temp dir
    assert main(["curate", "apply", "cs.json", "--dir", store]) != 0
if mode == "requeue":  # the owner resumes s1 mid-run (a new Stop) before the curator clears it
    from engram import pending
    store = re.findall(r"--dir (\S+)`", prompt)[-1]
    pending.add(store, "s1", os.environ["FAKE_CLAUDE_LOG"])
    mode = "ok"
if mode == "firstnote":  # the curator writes its first note with bare `engram`, as its Bash calls do
    import subprocess
    store = re.findall(r"--dir (\\S+)`", prompt)[-1]
    open("cs.json", "w").write(json.dumps({{"changes": [{{"op": "ADD", "path": "first.md", "name": "first",
        "description": "d", "type": "project", "body": "b", "confidence": 0.9, "reason": "r"}}]}}))
    subprocess.run(["engram", "curate", "apply", "cs.json", "--dir", store], check=True)
    mode = "ok"
if mode == "ok":  # the run's own clear command: the last one in the prompt (the skill text names a generic one)
    from engram.cli import main
    main(shlex.split(re.findall(r"`(engram pending clear [^`]*)`", prompt)[-1])[1:])
print("a warning line before the JSON")
print(json.dumps({{"type": "result", "subtype": "error_max_turns" if mode == "is_error" else "success",
                  "is_error": mode == "is_error", "num_turns": 4, "result": "curator says done"}}))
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
    for k in [*auto.KNOBS, "ENGRAM_AUTO", "ENGRAM_CURATOR", "ENGRAM_DISABLE", "FAKE_CLAUDE_MODE"]:
        monkeypatch.delenv(k, raising=False)
    calls = lambda: [json.loads(ln) for ln in (tmp_path / "calls.jsonl").read_text().splitlines()] \
        if (tmp_path / "calls.jsonl").exists() else []
    return SimpleNamespace(mem=mem, tmp=tmp_path, calls=calls)


def queue(env, sid, idle_s=7200, size=10, queued_s=60, attempts=None):
    t = env.tmp / f"{sid}.jsonl"
    t.write_text("x" * size)
    os.utime(t, (time.time() - idle_s,) * 2)
    pending.add(env.mem, sid, str(t))
    q = pending.load(env.mem)
    q[sid]["ts"] = time.time() - queued_s
    if attempts:
        q[sid]["attempts"] = attempts
    pending._save(env.mem, q)
    return t


def err(env):
    f = env.mem / auto.ERROR_FILE
    return f.read_text() if f.exists() else None


def hook_out(monkeypatch, capsys, mem):
    capsys.readouterr()
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"prompt": "hi"})))  # a skipped prompt still shows it
    assert main(["hook", "--dir", str(mem)]) == 0
    return capsys.readouterr().out


# --- the run -------------------------------------------------------------------------------------------------------

def test_no_idle_session_makes_no_claude_call(env):
    queue(env, "fresh", idle_s=5)
    assert auto.run(env.mem) == 0
    assert env.calls() == [] and err(env) is None and "fresh" in pending.load(env.mem)


def test_idle_sessions_one_call_oldest_first_within_the_batch_cap(env, monkeypatch, capsys):
    monkeypatch.setenv("ENGRAM_AUTO_BATCH", "2")
    queue(env, "s-new", idle_s=4000)
    queue(env, "s-old", idle_s=9000)
    queue(env, "s-mid", idle_s=6000)
    queue(env, "s-live", idle_s=10)
    assert auto.run(env.mem) == 0
    [call] = env.calls()
    prompt = call["prompt"]
    assert prompt.startswith(auto.skill_text()) and prompt.startswith("---")  # on stdin: never parsed as an option
    assert call["argv"][0] == "-p" and not any(a.startswith("---") for a in call["argv"])
    assert f"--dir {env.mem}" in prompt
    assert "Bash runs only commands that start with `engram`" in prompt and "no `cd`, no variables" in prompt
    assert f"engram index-line --dir {env.mem} <note file> --line" in prompt and "--drop" in prompt
    assert "--add-dir" not in call["argv"]
    assert "MEMORY.md changes before clearing, whatever order the skill gives" in prompt
    assert "exited 0 for this batch (run it also when every op is NOOP) AND every `engram index-line` call" in prompt
    assert "If apply or an index-line call failed and you could not fix it" in prompt and "clear nothing" in prompt
    assert "write each apostrophe in it as `'\\''`" in prompt  # a shell-safe form Bash(engram:*) allows (probed)
    ids = re.findall(r"`engram pending clear [^`]*`", prompt)[-1]
    assert ids.split()[-2:] == ["s-old", "s-mid`"]
    assert call["curator"] == "1"
    cwd = Path(call["cwd"]).resolve()
    assert not cwd.is_relative_to(env.mem.resolve()) and not cwd.exists()  # a temp dir, removed afterwards
    for flag in ("--output-format", "--model", "--max-turns", "--tools", "--allowedTools", "--permission-mode"):
        assert flag in call["argv"]
    assert set(pending.load(env.mem)) == {"s-new", "s-live"}
    assert err(env) is None and (env.mem / auto.LAST_FILE).exists()
    log = (env.mem / auto.LOG_FILE).read_text()
    assert "selected 2: s-old s-mid" in log and "a warning line before the JSON" in log
    assert "curated 2 session(s)" in capsys.readouterr().out


def test_the_owner_session_identity_never_reaches_the_curator(env, monkeypatch):
    owner = ["AGENTDECK_INSTANCE_ID", "AGENTDECK_PROFILE", "CLAUDE_CODE_SESSION_ID", "CLAUDE_CODE_CHILD_SESSION",
             "CLAUDE_CODE_MESSAGING_SOCKET", "CLAUDE_CODE_MESSAGING_TOKEN", "CLAUDE_CODE_ENTRYPOINT",
             "CLAUDE_CODE_SESSIONS_OAUTH_TOKEN", "CLAUDECODE", "TMUX", "TMUX_PANE"]
    auth = ["CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY",
            "CLAUDE_CODE_SKIP_BEDROCK_AUTH", "CLAUDE_CODE_API_KEY_HELPER_TTL_MS", "CLAUDE_CODE_CLIENT_CERT",
            "CLAUDE_CODE_HTTPS_PROXY", "ANTHROPIC_BASE_URL"]
    for k in owner + auth:
        monkeypatch.setenv(k, "x")
    queue(env, "s1")
    assert auto.run(env.mem) == 0
    [call] = env.calls()
    assert not set(owner) & set(call["env"]) and call["curator"] == "1"
    assert {"PATH", "HOME", *auth} <= set(call["env"])  # auth and provider settings pass through


def test_an_empty_store_gets_its_first_committed_note_with_a_path_lacking_engram(env, monkeypatch):
    (env.mem / "a.md").unlink()  # as Claude Code creates it for a new project: an empty directory
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "firstnote")
    monkeypatch.setenv("PATH", os.pathsep.join([str(env.tmp / "bin"), "/usr/bin", "/bin"]))
    assert shutil.which("engram") is None
    queue(env, "s1")
    assert auto.run(env.mem) == 0, err(env)
    log = subprocess.run(["git", "log", "--format=%s", "--", "first.md"], cwd=env.mem, capture_output=True, text=True)
    assert log.stdout.startswith("engram: ") and pending.load(env.mem) == {}


def test_byte_cap_stops_the_batch_but_a_bigger_one_goes_alone(env, monkeypatch):
    monkeypatch.setenv("ENGRAM_AUTO_MAX_BYTES", "150")
    queue(env, "big", idle_s=9000, size=500)
    queue(env, "small", idle_s=8000, size=100)
    assert auto.run(env.mem) == 0
    assert set(pending.load(env.mem)) == {"small"}
    assert auto.run(env.mem) == 0
    assert pending.load(env.mem) == {} and len(env.calls()) == 2


@pytest.mark.parametrize("which", ["store", "machine"])
def test_a_held_lock_is_busy_exit_zero_and_no_error(env, which, capsys):
    queue(env, "s1")
    machine = Path(auto.MACHINE_LOCK).expanduser()
    machine.parent.mkdir(parents=True, exist_ok=True)
    lock = auto.STORE_LOCK if which == "store" else machine
    with journal.store_lock(env.mem, 0, lock) as held:
        assert held
        assert auto.run(env.mem) == 0
    assert capsys.readouterr().out == "busy\n"
    assert env.calls() == [] and err(env) is None and not (env.mem / auto.LAST_FILE).exists()


@pytest.mark.parametrize("mode,reason", [
    ("exit", "exit 3: boom; not cleared: s1"), ("is_error", "error_max_turns: "),
    ("noclear", "uncleared: curator says done; not cleared: s1"),
    ("sleep", "timeout: claude killed after 1 s; not cleared: s1"),
])
def test_a_failed_curator_run_is_recorded_and_shown_until_a_success(env, monkeypatch, capsys, mode, reason):
    monkeypatch.setenv("FAKE_CLAUDE_MODE", mode)
    monkeypatch.setenv("ENGRAM_AUTO_TIMEOUT_S", "1")
    queue(env, "s1")
    t0 = time.monotonic()
    assert auto.run(env.mem) == 1
    assert time.monotonic() - t0 < 30  # the timeout kills the child instead of waiting out its sleep
    e = err(env)
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ " + re.escape(reason) + r".*\n", e), e
    out = hook_out(monkeypatch, capsys, env.mem)
    assert out == f"engram: auto-curation is OFF - {' '.join(e.split())}\n"
    assert pending.load(env.mem)["s1"]["attempts"] == 1
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "ok")
    assert auto.run(env.mem) == 0
    assert err(env) is None and hook_out(monkeypatch, capsys, env.mem) == ""


def test_a_relative_dir_reaches_the_curator_absolute(env, monkeypatch, spawns):
    monkeypatch.chdir(env.tmp)
    queue(env, "s1")
    assert auto.run(Path("mem")) == 0  # the curator runs in a temp dir: a relative --dir would point nowhere
    assert pending.load(env.mem) == {} and f"--dir {env.mem.resolve()}" in env.calls()[0]["prompt"]
    queue(env, "s2")
    (env.mem / auto.LAST_FILE).unlink()
    stop(monkeypatch, Path("mem"))
    assert spawns[0][0][-1] == str(env.mem.resolve())


def test_timeout_does_not_hang_on_an_orphan_holding_the_pipes(env, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "orphan")
    monkeypatch.setenv("ENGRAM_AUTO_TIMEOUT_S", "1")
    queue(env, "s1")
    t0 = time.monotonic()
    try:
        assert auto.run(env.mem) == 1
        assert time.monotonic() - t0 < 30
        assert " timeout: " in err(env)
    finally:
        orphan = env.tmp / "calls.jsonl.orphan"
        if orphan.exists():
            os.kill(int(orphan.read_text()), 9)


@pytest.mark.parametrize("sig", ["SIGTERM", "SIGHUP"])
def test_a_signal_to_the_detached_run_is_recorded_and_kills_the_curator(env, monkeypatch, sig):
    import signal

    monkeypatch.setenv("FAKE_CLAUDE_MODE", "sleep")
    queue(env, "s1")
    p = subprocess.Popen([sys.executable, "-m", "engram.cli", "curate", "auto", "--dir", str(env.mem)],
                         start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pidf = env.tmp / "calls.jsonl.pid"
    for _ in range(200):
        if pidf.exists() and pidf.read_text():
            break
        time.sleep(0.05)
    fake = int(pidf.read_text())
    try:
        p.send_signal(getattr(signal, sig))
        assert p.wait(timeout=20) != 0
        assert f" Terminated: {sig}" in (err(env) or "")
        time.sleep(0.5)
        with pytest.raises(ProcessLookupError):
            os.kill(fake, 0)
    finally:
        for pid in (p.pid, fake):
            try:
                os.kill(pid, 9)
            except ProcessLookupError:
                pass


def test_engram_curator_0_is_not_curator_mode(env, monkeypatch, spawns):
    queue(env, "s1")
    monkeypatch.setenv("ENGRAM_CURATOR", "0")
    stop(monkeypatch, env.mem)
    assert len(spawns) == 1 and "current" in pending.load(env.mem)


def test_the_cause_survives_the_cut_with_five_uuid_ids(env, monkeypatch):
    import uuid

    monkeypatch.setenv("FAKE_CLAUDE_MODE", "exit")
    ids = [str(uuid.uuid4()) for _ in range(5)]
    for i, sid in enumerate(ids):
        queue(env, sid, idle_s=9000 - i)
    auto.run(env.mem)
    assert auto.run(env.mem) == 1
    e = err(env)
    assert len(e) <= 301 and " exit 3: boom; gave up on " in e and "(+2 more, see auto.log)" in e


def test_a_long_cause_never_cuts_the_id_counts_and_the_log_names_every_id(env, monkeypatch):
    import uuid

    monkeypatch.setenv("FAKE_CLAUDE_MODE", "exit")
    monkeypatch.setenv("FAKE_CLAUDE_ERR", "E" * 200)
    ids = [str(uuid.uuid4()) for _ in range(5)]
    for i, sid in enumerate(ids):
        queue(env, sid, idle_s=9000 - i)
    assert auto.run(env.mem) == 1
    first = err(env)
    assert len(first) <= 301 and first.rstrip().endswith("(+2 more, see auto.log)") and "; not cleared: " in first
    assert auto.run(env.mem) == 1
    e = err(env)
    assert len(e) <= 301 and e.rstrip().endswith("(+2 more, see auto.log)") and "; gave up on " in e
    log = (env.mem / auto.LOG_FILE).read_text()
    assert f"gave up on {' '.join(ids)}" in log and f"not cleared: {' '.join(ids)}" in log


def test_apply_failure_leaves_the_ids_queued_and_fails_the_run(env, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "applyfail")
    queue(env, "s1")
    assert auto.run(env.mem) == 1
    assert " uncleared: " in err(env) and pending.load(env.mem)["s1"]["attempts"] == 1
    prompt = env.calls()[0]["prompt"]
    assert "only after `engram curate apply` exited 0" in prompt


def test_nested_store_fails_before_claude(env):
    subprocess.run(["git", "init", "-q", str(env.tmp)], check=True)
    queue(env, "s1")
    assert auto.run(env.mem) == 1
    assert " CurateError: " in err(env) and "is inside repo" in err(env)
    assert env.calls() == [] and "s1" in pending.load(env.mem)


def test_nested_store_without_notes_fails_before_claude(env):
    (env.mem / "a.md").unlink()
    (env.mem / "MEMORY.md").write_text("# index\n")
    subprocess.run(["git", "init", "-q", str(env.tmp)], check=True)
    queue(env, "s1")
    assert auto.run(env.mem) == 1
    assert "is inside repo" in err(env) and env.calls() == []


def test_unreadable_git_state_fails_before_claude(env):
    (env.mem / ".git").write_text("gitdir: /nonexistent/elsewhere\n")
    queue(env, "s1")
    assert auto.run(env.mem) == 1
    assert " CurateError: cannot read the git state" in err(env) and env.calls() == []


def test_a_session_re_queued_mid_run_survives_the_curators_clear(env, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "requeue")
    queue(env, "s1")
    assert auto.run(env.mem) == 0 and err(env) is None
    assert "attempts" not in pending.load(env.mem)["s1"]  # still queued for its later turns, no failed attempt


@pytest.fixture
def unreadable(env):
    """Queue s-locked with a transcript inside a mode-000 dir (stat raises PermissionError)."""
    t = queue(env, "s-locked")
    locked = env.tmp / "locked"
    locked.mkdir()
    moved = locked / t.name
    t.rename(moved)
    q = pending.load(env.mem)
    q["s-locked"]["transcript_path"] = str(moved)
    pending._save(env.mem, q)
    locked.chmod(0)
    yield
    locked.chmod(0o755)


def test_an_unreadable_transcript_is_kept_named_and_the_rest_curated(env, unreadable, monkeypatch, spawns):
    queue(env, "s-ok")
    assert auto.run(env.mem) == 1
    assert "s-ok" not in pending.load(env.mem) and "s-locked" in pending.load(env.mem)
    assert " unreadable: s-locked: PermissionError" in err(env)
    assert len(env.calls()) == 1
    (env.mem / auto.LAST_FILE).unlink()
    queue(env, "s-ok2")
    assert stop(monkeypatch, env.mem) == 0 and len(spawns) == 1  # the trigger skips the entry, never fails on it


def test_only_an_unreadable_entry_still_spawns_and_the_run_names_it(env, unreadable, monkeypatch, spawns):
    assert stop(monkeypatch, env.mem) == 0 and len(spawns) == 1
    assert auto.run(env.mem) == 1
    assert " unreadable: s-locked: PermissionError" in err(env) and env.calls() == []
    assert "s-locked" in pending.load(env.mem)


def test_an_unreadable_transcript_over_age_is_dropped(env, unreadable, monkeypatch):
    q = pending.load(env.mem)
    q["s-locked"]["ts"] = time.time() - 3 * 86400
    pending._save(env.mem, q)
    assert auto.run(env.mem) == 0
    assert pending.load(env.mem) == {} and err(env) is None


def test_the_spawn_ignores_modules_in_the_hook_cwd(env, monkeypatch, spawns, tmp_path):
    queue(env, "s1")
    stop(monkeypatch, env.mem)
    argv = spawns[0][0]
    monkeypatch.setattr(subprocess, "Popen", subprocess.Popen.real)
    shadow = tmp_path / "project"
    (shadow / "engram").mkdir(parents=True)
    (shadow / "engram" / "__init__.py").write_text("raise SystemExit('shadowed engram imported')\n")
    (shadow / "shlex.py").write_text("raise SystemExit('shadowed shlex imported')\n")
    r = subprocess.run([*argv[:argv.index("engram.cli") + 1], "curate", "auto", "--help"], cwd=shadow,
                       capture_output=True, text=True)
    assert r.returncode == 0 and "ENGRAM_AUTO_IDLE_S" in r.stdout, r.stderr


def test_fix_links_failure_is_recorded_and_stops_before_claude(env, monkeypatch):
    from engram import curate

    def boom(*a, **k):
        raise curate.CurateError("store busy")

    monkeypatch.setattr(curate, "fix_links", boom)
    queue(env, "s1")
    assert auto.run(env.mem) == 1
    assert " CurateError: store busy" in err(env) and env.calls() == []


def test_fix_links_runs_before_claude(env):
    (env.mem / "b.md").write_text(NOTE.replace("name: n", "name: other").replace("body", "see [[A]]"))
    queue(env, "s1")
    assert auto.run(env.mem) == 0
    assert "[[a]]" in (env.mem / "b.md").read_text()
    assert "fix-links: fixed 1 link(s) in 1 note(s)" in (env.mem / auto.LOG_FILE).read_text()


def test_claude_missing_from_path_is_recorded(env, monkeypatch, capsys):
    monkeypatch.setenv("PATH", "/usr/bin:/bin")  # git stays reachable, claude does not
    queue(env, "s1")
    assert auto.run(env.mem) == 1
    assert " FileNotFoundError: " in err(env) and "claude" in err(env)
    assert hook_out(monkeypatch, capsys, env.mem).startswith("engram: auto-curation is OFF - ")


def test_bad_knob_is_recorded(env, monkeypatch):
    monkeypatch.setenv("ENGRAM_AUTO_BATCH", "many")
    queue(env, "s1")
    assert auto.run(env.mem) == 1
    assert "ValueError: ENGRAM_AUTO_BATCH='many' is not a valid int" in err(env)


def test_an_interrupt_is_recorded_and_re_raised(env, monkeypatch):
    def interrupt(*a):
        raise KeyboardInterrupt

    monkeypatch.setattr(auto, "_claude", interrupt)
    queue(env, "s1")
    with pytest.raises(KeyboardInterrupt):
        auto.run(env.mem)
    assert " KeyboardInterrupt: " in err(env)


def test_an_id_uncleared_twice_is_dropped_and_named(env, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "noclear")
    queue(env, "s1")
    assert auto.run(env.mem) == 1 and "gave up" not in err(env)
    assert auto.run(env.mem) == 1
    assert "uncleared: curator says done; gave up on s1" in err(env) and "not cleared" not in err(env)
    assert pending.load(env.mem) == {}


def test_a_new_stop_resets_attempts(env):
    queue(env, "s1", attempts=1)
    pending.add(env.mem, "s1", str(env.tmp / "s1.jsonl"))
    assert "attempts" not in pending.load(env.mem)["s1"]


def test_missing_transcript_and_over_age_entries_are_dropped(env):
    queue(env, "gone").unlink()
    queue(env, "stale", queued_s=3 * 86400)
    queue(env, "fresh", idle_s=5)
    assert auto.run(env.mem) == 0
    assert set(pending.load(env.mem)) == {"fresh"} and env.calls() == []
    log = (env.mem / auto.LOG_FILE).read_text()
    assert "dropped 1 queued session(s): a missing transcript" in log
    assert "dropped 1 queued session(s): queued over ENGRAM_AUTO_MAX_AGE_S ago" in log


def test_log_is_trimmed(env, monkeypatch):
    monkeypatch.setattr(auto, "LOG_MAX", 300)
    for _ in range(5):
        auto.run(env.mem)
    log = (env.mem / auto.LOG_FILE).read_text()
    assert len(log) <= 300 and log.startswith("== ")


# --- the CLI ---------------------------------------------------------------------------------------------------------

def test_cli_without_a_store_is_rc_2(env, monkeypatch):
    assert main(["curate", "auto", "--dir", str(env.tmp / "nope")]) == 2
    monkeypatch.setattr("engram.cli.default_memory_dir", lambda: None)
    assert main(["curate", "auto"]) == 2


def test_cli_help_lists_every_knob(capsys):
    with pytest.raises(SystemExit) as e:
        main(["curate", "auto", "--help"])
    out = capsys.readouterr().out
    assert e.value.code == 0 and all(f"{k}={d}" in out for k, (d, _) in auto.KNOBS.items())


# --- the Stop-hook trigger -------------------------------------------------------------------------------------------

@pytest.fixture
def spawns(monkeypatch):
    got, real = [], subprocess.Popen

    def popen(argv, **kw):  # git (the journal) runs for real; the curator spawn is recorded
        return got.append((argv, kw)) if argv[0] == sys.executable else real(argv, **kw)

    popen.real = real

    monkeypatch.setattr(subprocess, "Popen", popen)
    return got


def stop(monkeypatch, mem, sid="current"):
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({"session_id": sid, "transcript_path": "/nonexistent/t"})))
    return main(["pending", "add", "--dir", str(mem)])


def test_stop_spawns_one_detached_run_when_all_conditions_hold(env, monkeypatch, spawns):
    queue(env, "s1")
    assert stop(monkeypatch, env.mem) == 0
    [(argv, kw)] = spawns
    assert argv == [sys.executable, "-P", "-m", "engram.cli", "curate", "auto", "--dir", str(env.mem.resolve())]
    assert kw["start_new_session"] and kw["stdin"] == kw["stdout"] == kw["stderr"] == subprocess.DEVNULL


def test_python_dash_m_runs_the_cli():
    r = subprocess.run([sys.executable, "-m", "engram.cli", "curate", "auto", "--help"], capture_output=True, text=True)
    assert r.returncode == 0 and "ENGRAM_AUTO_IDLE_S" in r.stdout


def test_stop_does_not_spawn_for_its_own_session_or_a_busy_session(env, monkeypatch, spawns):
    queue(env, "current")
    queue(env, "live", idle_s=10)
    assert stop(monkeypatch, env.mem, "current") == 0
    assert spawns == []


def test_stop_does_not_spawn_for_dropped_or_given_up_entries(env, monkeypatch, spawns):
    queue(env, "stale", queued_s=3 * 86400)
    queue(env, "tried", attempts=2)
    assert stop(monkeypatch, env.mem) == 0
    assert spawns == []


def test_stop_respects_the_interval(env, monkeypatch, spawns):
    queue(env, "s1")
    last = env.mem / auto.LAST_FILE
    last.parent.mkdir(exist_ok=True)
    last.write_text("x")
    stop(monkeypatch, env.mem)
    assert spawns == []
    os.utime(last, (time.time() - 3700,) * 2)
    stop(monkeypatch, env.mem)
    assert len(spawns) == 1


def test_stop_does_not_spawn_while_a_run_holds_a_lock(env, monkeypatch, spawns):
    queue(env, "s1")
    with journal.store_lock(env.mem, 0, auto.STORE_LOCK):
        stop(monkeypatch, env.mem)
    assert spawns == []
    stop(monkeypatch, env.mem)
    assert len(spawns) == 1  # the try-lock released both


def test_curator_session_neither_enqueues_nor_spawns(env, monkeypatch, spawns):
    queue(env, "s1")
    monkeypatch.setenv("ENGRAM_CURATOR", "1")
    stop(monkeypatch, env.mem, "curator-session")
    assert spawns == [] and "curator-session" not in pending.load(env.mem)


def test_engram_auto_0_enqueues_but_never_spawns(env, monkeypatch, spawns):
    queue(env, "s1")
    monkeypatch.setenv("ENGRAM_AUTO", "0")
    stop(monkeypatch, env.mem)
    assert spawns == [] and "current" in pending.load(env.mem)


def test_engram_disable_never_spawns(env, monkeypatch, spawns):
    queue(env, "s1")
    monkeypatch.setenv("ENGRAM_DISABLE", "1")
    stop(monkeypatch, env.mem)
    assert spawns == []


def test_spawn_failure_writes_auto_error(env, monkeypatch, capsys):
    real = subprocess.Popen

    def boom(argv, **kw):
        if argv[0] == sys.executable:
            raise OSError("no fork today")
        return real(argv, **kw)

    monkeypatch.setattr(subprocess, "Popen", boom)
    queue(env, "s1")
    assert stop(monkeypatch, env.mem) == 0
    assert re.fullmatch(r"\S+ spawn: OSError: no fork today\n", err(env))
    assert "engram auto: " in capsys.readouterr().err
    assert hook_out(monkeypatch, capsys, env.mem).startswith("engram: auto-curation is OFF - ")


# --- the packaged skill --------------------------------------------------------------------------------------------

def test_repo_skill_is_the_packaged_one():
    repo = Path(__file__).parent.parent / ".claude" / "skills" / "engram-curate" / "SKILL.md"
    assert repo.is_symlink() and repo.read_text() == auto.skill_text()


def test_every_command_the_skill_gives_starts_with_engram():
    spans = re.findall(r"`([^`\n]+)`", auto.skill_text())
    commands = [s for s in spans if re.match(r"(uv|uvx|python3?|grep|rg|git|find|sed|cat|ls|engram)\b", s)]
    assert len(commands) > 10
    undo = [c for c in commands if not c.startswith("engram ")]
    assert undo == ["git -C <store> revert <sha>"]  # the person's undo text, never a step
