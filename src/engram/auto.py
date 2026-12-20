"""Automatic curation: `engram curate auto` drains a store's idle queued sessions with a headless Claude curator.

The Stop hook (`engram pending add`) calls maybe_spawn(), which starts one detached run when a queued session other
than the current one has gone idle or is unreadable (the run records it), the store's last run is older than ENGRAM_AUTO_INTERVAL_S and no run holds a lock.
A run (run()): per-store and machine-wide locks (one curator at a time; the Max quota is shared with interactive
sessions) -> queue hygiene (missing transcripts and entries older than ENGRAM_AUTO_MAX_AGE_S are dropped) -> select
idle entries -> fix-links -> one `claude -p` with the packaged engram-curate skill in a temp cwd outside any repo ->
check that every selected id was cleared. Every failure lands in ERROR_FILE, which `engram hook` shows as
"engram: auto-curation is OFF - ..." on every prompt in that store; a later successful run removes it. The curator's own
sessions carry ENGRAM_CURATOR=1, which makes their Stop hook skip the enqueue and the trigger (no recursion).
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from engram import journal, pending

# The knobs (env, read at use): name -> (default, meaning). The one place the defaults live; --help lists them.
KNOBS = {
    "ENGRAM_AUTO_IDLE_S": (1800, "a queued session counts as finished once its transcript is unchanged this long"),
    "ENGRAM_AUTO_MAX_AGE_S": (172800, "queued entries older than this are dropped, never curated"),
    "ENGRAM_AUTO_BATCH": (5, "sessions per run at most"),
    "ENGRAM_AUTO_MAX_BYTES": (4000000, "transcript bytes per run at most (a single bigger transcript goes alone)"),
    "ENGRAM_AUTO_INTERVAL_S": (3600, "the Stop hook starts a run in a store at most this often"),
    "ENGRAM_AUTO_TIMEOUT_S": (1800, "a curator run is killed after this long"),
    "ENGRAM_AUTO_MAX_TURNS": (80, "claude --max-turns of the curator"),
    "ENGRAM_CURATOR_MODEL": ("sonnet", "claude --model of the curator"),
}
GIVE_UP = 2  # a session the curator failed to clear this many times is dropped from the queue
ERROR_FILE = ".engram/auto-error"  # the last run's failure; removed by a later successful run
LAST_FILE = ".engram/auto-last"  # UTC start time of the last run; its mtime paces the trigger
LOG_FILE = ".engram/auto.log"
LOG_TAIL = 20_000  # bytes of Claude's output kept per run
LOG_MAX = 200_000  # the log is trimmed to its last this many bytes
STORE_LOCK = ".engram/auto.lock"
MACHINE_LOCK = "~/.cache/engram/auto.lock"
DRAIN_S = 10  # after a kill, read the curator's pipes this long at most (an orphan in its own session keeps them open)
# the owner's session identity must not reach the curator: agent-deck's hook-handler would report the curator's
# SessionStart/Stop as the owner's session, and Claude Code's session/messaging variables belong to that session too
SCRUB_PREFIXES = ("AGENTDECK_", "CLAUDE_CODE_")
SCRUB = {"CLAUDECODE", "TMUX", "TMUX_PANE"}
# ...but the owner's auth and provider settings stay (names as the claude binary reads them)
KEEP = re.compile(r"CLAUDE_CODE_(USE_|SKIP_\w*AUTH|OAUTH_|API_KEY_|CLIENT_(CERT|KEY)|PROVIDER_MANAGED_BY_HOST|HTTPS?_PROXY$"
                  r"|PROXY_|CUSTOM_HEADERS_HELPER|GATEWAY_TOKEN|HOST_AUTH|HOST_CREDS|HOST_GATEWAY|AWS_)")
ERR_MAX = 300  # chars of the auto-error line
CAUSE_MIN = 60  # the cause keeps at least this much; the id lists fall back to counts before it shrinks further
IDS_SHOWN = 3  # ids named per list in auto-error (auto.log names them all)
TOOLS = "Read,Grep,Glob,Edit,Write,Bash"
ALLOWED = ["Read", "Grep", "Glob", "Edit", "Write", "Bash(engram:*)"]


def knob(name: str):
    default = KNOBS[name][0]
    v = os.environ.get(name, "").strip()
    try:
        return type(default)(v) if v else default
    except ValueError:
        raise ValueError(f"{name}={v!r} is not a valid {type(default).__name__}") from None


def knobs_help() -> str:
    return "environment knobs:\n" + "\n".join(f"  {k}={d}  {m}" for k, (d, m) in KNOBS.items())


def triage(q: dict, now: float, exclude=()) -> tuple[list[str], list[str], list[str], list[str]]:
    """(missing, over-age, selected, unreadable) of a queue by the run's rules: an entry queued more than
    ENGRAM_AUTO_MAX_AGE_S ago is over-age (no stat); one whose transcript is gone is missing; one whose stat fails
    otherwise (permission, I/O) is unreadable ("<id>: <error>"), kept and skipped; of the rest, idle ones (transcript
    unchanged for ENGRAM_AUTO_IDLE_S, fewer than GIVE_UP attempts) are selected oldest first, at most
    ENGRAM_AUTO_BATCH of them and ENGRAM_AUTO_MAX_BYTES of transcript in total, but always the first one."""
    max_age, idle_s = knob("ENGRAM_AUTO_MAX_AGE_S"), knob("ENGRAM_AUTO_IDLE_S")
    missing, old, idle, unreadable = [], [], [], []
    for sid, e in q.items():
        if sid in exclude:
            continue
        if not isinstance(e, dict) or not e.get("transcript_path"):
            missing.append(sid)
            continue
        if now - float(e.get("ts") or 0) > max_age:
            old.append(sid)
            continue
        try:
            st = Path(e["transcript_path"]).stat()
        except (FileNotFoundError, NotADirectoryError):
            missing.append(sid)
            continue
        except OSError as x:
            unreadable.append(f"{sid}: {type(x).__name__}: {x.strerror or x}")
            continue
        if now - st.st_mtime >= idle_s and int(e.get("attempts") or 0) < GIVE_UP:
            idle.append((st.st_mtime, sid, st.st_size))
    sel, total = [], 0
    for _, sid, size in sorted(idle)[:knob("ENGRAM_AUTO_BATCH")]:
        if sel and total + size > knob("ENGRAM_AUTO_MAX_BYTES"):
            break
        sel.append(sid)
        total += size
    return missing, old, sel, unreadable


def child_env() -> dict:
    """The curator's environment: this one minus the owner's session identity, plus ENGRAM_CURATOR=1. The directory
    of this interpreter leads PATH (symlinks not resolved: the tool environment's bin holds `engram` too), since a
    hook that calls engram by absolute path may run with a PATH that lacks it and the curator calls it bare."""
    env = {k: v for k, v in os.environ.items()
           if KEEP.match(k) or (k not in SCRUB and not k.startswith(SCRUB_PREFIXES))}
    path = os.pathsep.join(p for p in (os.path.dirname(sys.executable), env.get("PATH")) if p)
    return {**env, "PATH": path, "ENGRAM_CURATOR": "1"}


class Terminated(SystemExit):
    """SIGTERM/SIGHUP to a run, raised where it runs so the failure is recorded and the curator killed."""

    def __init__(self, signum: int):
        super().__init__(128 + signum)
        self.name = signal.Signals(signum).name

    def __str__(self):
        return self.name


def _terminate(signum, frame):
    raise Terminated(signum)


def _machine_lock() -> Path:
    p = Path(MACHINE_LOCK).expanduser()
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _locks_free(d: Path) -> bool:
    """True when neither run lock is held right now (try-lock and release)."""
    with journal.store_lock(d, 0, STORE_LOCK) as mine, journal.store_lock(d, 0, _machine_lock()) as machine:
        return mine and machine


def maybe_spawn(mem_dir, session_id) -> str:
    """The Stop hook's trigger: start one detached `engram curate auto` when a queued session other than the
    current one would be selected or is unreadable (the run records it), the last run is older than
    ENGRAM_AUTO_INTERVAL_S and no run holds a lock.
    Returns what it did. Never raises; a failure is recorded in ERROR_FILE (and stderr)."""
    if os.environ.get("ENGRAM_AUTO", "") == "0":
        return "off"
    d = Path(mem_dir)
    try:
        d = d.resolve()  # the run's cwd is this one, but keep the command self-contained
        try:
            if time.time() - (d / LAST_FILE).stat().st_mtime < knob("ENGRAM_AUTO_INTERVAL_S"):
                return "recent"
        except FileNotFoundError:
            pass
        _, _, sel, unreadable = triage(pending.load(d), time.time(), exclude={str(session_id)})
        if not sel and not unreadable:  # an unreadable one alone still spawns: the run records it, auto-last paces it
            return "nothing"
        if not _locks_free(d):
            return "busy"
        # -P: no hook-cwd (the session's project) on sys.path, so a project's json.py or engram/ is never imported
        subprocess.Popen([sys.executable, "-P", "-m", "engram.cli", "curate", "auto", "--dir", str(d)],
                         start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, close_fds=True)
        return "spawned"
    except Exception as e:  # noqa: BLE001 — a Stop hook never raises; the failure shows on the next prompt
        journal.record_error(d / ERROR_FILE, f"{journal.utc_now()} spawn: {_one_line(e)}"[:300], "auto")
        return "error"


def _one_line(e: BaseException) -> str:
    return f"{type(e).__name__}: {' '.join(str(e).split())}"


def skill_text() -> str:
    return (Path(__file__).parent / "skills" / "engram-curate" / "SKILL.md").read_text(encoding="utf-8")


def prompt(store: Path, q: dict, ids: list[str], before: float) -> str:
    s = shlex.quote(str(store))
    sessions = "\n".join(f"  - {sid}: {q[sid]['transcript_path']}" for sid in ids)
    return (f"{skill_text()}\n\n---\n\n# This run\n\n"
            "An automatic run (`engram curate auto`): nobody watches this session and nobody answers questions.\n"
            f"- The store is {store}. Pass `--dir {s}` to every engram command.\n"
            "- Curate only these queued sessions (session id: transcript path); the live-session part of the skill "
            f"does not apply:\n{sessions}\n"
            "- fix-links already ran for this store in this run.\n"
            "- Write the change-set JSON in the current directory (a temp dir), not in the store.\n"
            "- Bash runs only commands that start with `engram`: run each engram command as its own Bash call, "
            "starting with `engram`, with the store's absolute path written out (no `cd`, no variables, no `;`, "
            "`&&` or pipes); read and search files with the Read, Grep and Glob tools.\n"
            "- In this run Edit and Write cannot touch the store: make every MEMORY.md change of the skill's step 7 "
            f"with `engram index-line --dir {s} <note file> --line '<line>'` (replaces that note's line, else appends "
            f"it) or `engram index-line --dir {s} <note file> --drop`, one call per line; <note file> is relative to "
            "the store. Quote the line in single quotes and write each apostrophe in it as `'\\''` (backticks stay as they "
            "are).\n"
            "- In this run make the MEMORY.md changes before clearing, whatever order the skill gives. Clear the sessions "
            "only after `engram curate apply` exited 0 for this batch (run it also when every op is NOOP) AND every "
            f"`engram index-line` call of the batch exited 0: then run `engram pending clear --dir {s} --before {before:.6f} {' '.join(map(shlex.quote, ids))}` "
            "for EVERY selected session you read, including those that yielded only NOOP. If apply or an index-line "
            "call failed and you could not fix it (its message names the fix), clear nothing: the sessions stay queued, "
            "and say why in your final message.\n")


def _claude(store: Path, q: dict, ids: list[str], before: float) -> tuple[int | None, str, str, dict | None]:
    """One headless curator: (exit code, None on timeout; stdout; stderr; the parsed JSON result or None)."""
    # the prompt goes on stdin: as an argument, its leading "---" (the skill's frontmatter) reads as an option
    cmd = ["claude", "-p", "--output-format", "json",
           "--model", knob("ENGRAM_CURATOR_MODEL"), "--max-turns", str(knob("ENGRAM_AUTO_MAX_TURNS")),
           "--tools", TOOLS, "--allowedTools", *ALLOWED, "--permission-mode", "dontAsk"]
    # a cwd outside any repository: inside the store (its own repo) the owner's session hooks could write notes
    cwd = tempfile.mkdtemp(prefix="engram-curate-")
    try:
        proc = subprocess.Popen(cmd, cwd=cwd, env=child_env(), stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        try:
            out, err = proc.communicate(prompt(store, q, ids, before), timeout=knob("ENGRAM_AUTO_TIMEOUT_S"))
            rc = proc.returncode
        except subprocess.TimeoutExpired:
            out, err = _kill(proc)
            rc = None
        except BaseException:  # interrupted (Ctrl-C, SIGTERM): the curator in its own session would outlive the run
            _kill(proc)
            raise
    finally:
        shutil.rmtree(cwd, ignore_errors=True)
    return rc, out or "", err or "", _result(out or "")


def _kill(proc) -> tuple[str, str]:
    """Kill the curator's process group (claude's tool subprocesses too) and read what is left of its pipes, for
    DRAIN_S at most: a tool child that started its own session survives the kill and holds them open."""
    with contextlib.suppress(ProcessLookupError):
        os.killpg(proc.pid, signal.SIGKILL)
    try:
        return proc.communicate(timeout=DRAIN_S)
    except subprocess.TimeoutExpired:
        for f in (proc.stdout, proc.stderr):
            with contextlib.suppress(OSError):
                f.close()
        proc.wait()
        return "", f"(output not read: a curator subprocess held its pipes past the kill for {DRAIN_S} s)"


def _result(out: str) -> dict | None:
    for chunk in (out, *reversed(out.splitlines())):  # the whole stdout, else its last JSON line
        try:
            r = json.loads(chunk)
        except ValueError:
            continue
        if isinstance(r, dict) and r.get("type") == "result":
            return r
    return None


class RunFailed(Exception):
    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


def run(mem_dir) -> int:
    """`engram curate auto`: one locked run (busy: exit 0). Every failure, of any kind, is recorded in ERROR_FILE;
    returns 1 then."""
    d = Path(mem_dir).resolve()  # the curator runs in a temp dir: its --dir must be absolute
    log: list[str] = []
    started = journal.utc_now()
    old = {s: signal.signal(s, _terminate) for s in (signal.SIGTERM, signal.SIGHUP)}
    try:
        with journal.store_lock(d, 0, STORE_LOCK) as mine, journal.store_lock(d, 0, _machine_lock()) as machine:
            if not (mine and machine):
                print("busy")
                return 0
            (d / LAST_FILE).write_text(started + "\n", encoding="utf-8")
            try:
                ok = _run_locked(d, log)
            finally:
                _log(d, started, log)
    except BaseException as e:
        reason, msg = (e.reason, str(e)) if isinstance(e, RunFailed) else (type(e).__name__, str(e))
        line = f"{journal.utc_now()} {reason}: {' '.join(msg.split())}"[:300]
        journal.record_error(d / ERROR_FILE, line, "curate auto")
        if isinstance(e, (KeyboardInterrupt, SystemExit)):
            raise
        return 1
    finally:
        for s, h in old.items():
            signal.signal(s, h)
    if ok:
        (d / ERROR_FILE).unlink(missing_ok=True)
    return 0


def _run_locked(d: Path, log: list[str]) -> bool:
    """The run body: True when it curated, False when nothing was idle; raises on any failure."""
    from engram.curate import fix_links

    before = time.time()  # entries queued after this were re-queued by a new Stop: the curator's clear keeps them
    q = pending.load(d)
    missing, old, ids, unreadable = triage(q, before)
    for what, gone in (("a missing transcript", missing), ("queued over ENGRAM_AUTO_MAX_AGE_S ago", old)):
        if gone:
            pending.clear(d, gone)
            log.append(f"dropped {len(gone)} queued session(s): {what}")
    if unreadable:  # kept in the queue (it ages out); the run curates the rest, then fails naming them
        log.append(f"skipped {len(unreadable)} unreadable transcript(s): {'; '.join(unreadable)}")
    if not ids:
        log.append("nothing idle to curate")
        print(log[-1])
        _unreadable_fails(unreadable)
        return False
    log.append(f"selected {len(ids)}: {' '.join(ids)}")
    _refuse_nested(d)  # apply's own check (CurateError): never let Claude read, and clear, for a store it refuses
    c = fix_links(d, show=lambda s: None)  # CurateError: a run failure, and no Claude call
    log.append(f"fix-links: fixed {c['fixed']} link(s) in {c['notes']} note(s)"
               + "".join(f"; skipped, not parsed: {s}" for s in c["skipped"]))
    rc, out, err, res = _claude(d, q, ids, before)
    log.append(f"claude: exit {rc}, " + (f"{res.get('subtype')}, {res.get('num_turns')} turns" if res else "no result")
               + f"\n{(out + err)[-LOG_TAIL:]}")
    after = pending.load(d)
    # a session a new Stop re-queued during the run (new ts) was cleared and is queued again: not a failure
    left = [i for i in ids if isinstance(after.get(i), dict) and after[i].get("ts") == q[i].get("ts")]
    gave_up = pending.bump(d, left, GIVE_UP) if left else []
    if rc is None:
        reason = "timeout"
    elif rc != 0:
        reason = f"exit {rc}"
    elif res is None:
        reason = "no-result"
    elif res.get("is_error"):
        reason = str(res.get("subtype") or "is_error")
    else:
        reason = "uncleared" if left else ""
    rest = [i for i in left if i not in gave_up]
    lists = [(label, x) for label, x in (("gave up on", gave_up), ("not cleared:", rest)) if x]
    log.extend(f"{label} {' '.join(x)}" for label, x in lists)  # every id; auto-error names at most IDS_SHOWN
    if reason:
        cause = (f"claude killed after {knob('ENGRAM_AUTO_TIMEOUT_S')} s" if rc is None
                 else (res or {}).get("result") or err.strip() or out.strip())  # the head: CLI errors lead
        raise RunFailed(reason, _message(reason, " ".join(str(cause).split()), lists))
    print(f"curated {len(ids)} session(s): {' '.join(ids)}")
    _unreadable_fails(unreadable)
    return True


def _refuse_nested(d: Path) -> None:
    from engram.curate import _refuse_nested

    _refuse_nested(d)


def _unreadable_fails(unreadable: list[str]) -> None:
    if unreadable:
        raise RunFailed("unreadable", "; ".join(unreadable))


def _message(reason: str, cause: str, lists) -> str:
    """The auto-error message within ERR_MAX: the cause, then each id list (3 ids, then '(+N more, see auto.log)');
    when the lists would leave the cause under CAUSE_MIN, they shrink to counts; the cause takes what is left."""
    room = ERR_MAX - len(f"{journal.utc_now()} {reason}: ")
    for named in (True, False):
        tail = "".join(f"; {label} {_ids(x) if named else f'{len(x)} session(s) (see auto.log)'}" for label, x in lists)
        if room - len(tail) >= CAUSE_MIN:
            break
    return cause[:max(room - len(tail), 0)] + tail


def _ids(ids: list[str]) -> str:
    more = len(ids) - IDS_SHOWN
    return " ".join(ids[:IDS_SHOWN]) + (f" (+{more} more, see auto.log)" if more > 0 else "")


def _log(d: Path, started: str, lines: list[str]) -> None:
    f = d / LOG_FILE
    with f.open("a", encoding="utf-8") as fh:
        fh.write(f"== {started} " + "\n".join(lines) + "\n")
    if f.stat().st_size > LOG_MAX:
        data = f.read_bytes()[-LOG_MAX:]
        f.write_bytes(data[data.find(b"\n") + 1:])
