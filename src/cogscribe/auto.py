"""Automatic curation: `cogscribe curate auto` drains a store's queued sessions with a headless Claude curator.

The Stop hook (`cogscribe pending add`) calls maybe_spawn(), which starts one detached run when a queued session, the
current one included, has enough to read or is unreadable (the run records it), the store's last run is older than
COGSCRIBE_AUTO_INTERVAL_S and no run holds a lock. A session has enough to read when it is idle with any unread text, or
live with COGSCRIBE_AUTO_MIN_CHARS of unread settled text (older than COGSCRIBE_AUTO_IDLE_S), so one that never ends is
curated too.
A run (run()): per-store and machine-wide locks (one curator at a time; the Max quota is shared with interactive
sessions) -> queue hygiene (missing transcripts and entries older than COGSCRIBE_AUTO_MAX_AGE_S are dropped) -> one extract
(transcript.py) per selected session, from where the last run stopped, COGSCRIBE_AUTO_MAX_CHARS in all -> fix-links -> one
`claude -p` with the packaged cogscribe-curate skill in a temp cwd outside any repo -> the offset in curated.json
(pending.py) moves past each part whose session the curator cleared; an uncleared part is given again, GIVE_UP times at
most. Every failure lands in ERROR_FILE, which `cogscribe hook` shows as "cogscribe: auto-curation is OFF - ..." on every
prompt in that store; a later successful run removes it. The curator's own sessions carry COGSCRIBE_CURATOR=1, which makes
their Stop hook skip the enqueue and the trigger (no recursion).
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
from typing import NamedTuple

from cogscribe import journal, pending, transcript
from cogscribe.state import state_dir

# The knobs (env, read at use): name -> (default, meaning). The one place the defaults live; --help lists them.
KNOBS = {
    "COGSCRIBE_AUTO_IDLE_S": (1800, "text this old is settled; a transcript unchanged this long is settled whole"),
    "COGSCRIBE_AUTO_MAX_AGE_S": (172800, "queued entries older than this are dropped, never curated"),
    "COGSCRIBE_AUTO_BATCH": (5, "sessions per run at most"),
    "COGSCRIBE_AUTO_MIN_CHARS": (20000, "a session still in use is read once it has this much settled unread text"),
    "COGSCRIBE_AUTO_MAX_CHARS": (400000, "characters of session text per run at most; the rest waits for the next run"),
    "COGSCRIBE_AUTO_INTERVAL_S": (3600, "the Stop hook starts a run in a store at most this often"),
    "COGSCRIBE_AUTO_TIMEOUT_S": (1800, "a curator run is killed after this long"),
    "COGSCRIBE_AUTO_MAX_TURNS": (80, "claude --max-turns of the curator"),
    "COGSCRIBE_CURATOR_MODEL": ("sonnet", "claude --model of the curator"),
}
GIVE_UP = 2  # a part the curator failed to clear this many times is skipped
# in the state directory (state.py):
ERROR_FILE = "auto-error"  # the last run's failure; removed by a later successful run
LAST_FILE = "auto-last"  # UTC start time of the last run; its mtime paces the trigger
LOG_FILE = "auto.log"
LOG_TAIL = 20_000  # bytes of Claude's output kept per run
LOG_MAX = 200_000  # the log is trimmed to its last this many bytes
STORE_LOCK = "auto.lock"  # in the state directory
MACHINE_LOCK = "~/.cache/cogscribe/auto.lock"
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
NOT_JSON = "not-json"  # the reason of a run whose only failure is lines it could not parse
GAVE_UP = "gave up on"  # the list of parts skipped for good, named in full as long as it fits
TOOLS = "Read,Grep,Glob,Edit,Write,Bash"
ALLOWED = ["Read", "Grep", "Glob", "Edit", "Write", "Bash(cogscribe:*)"]


def knob(name: str):
    default = KNOBS[name][0]
    v = os.environ.get(name, "").strip()
    try:
        return type(default)(v) if v else default
    except ValueError:
        raise ValueError(f"{name}={v!r} is not a valid {type(default).__name__}") from None


def knobs_help() -> str:
    return "environment knobs:\n" + "\n".join(f"  {k}={d}  {m}" for k, (d, m) in KNOBS.items())


class Candidate(NamedTuple):
    sid: str
    path: str
    offset: int  # where its unread text starts
    cutoff: float | None  # records younger than this are not settled; None: the session is idle
    end: int | None  # read no further: the end of a part that failed before, else of an idle transcript
    size: int


class Given(NamedTuple):
    """A part of a session given to the curator."""
    c: Candidate
    end: int
    text: str
    bad: int  # lines in it that are no JSON


def triage(q: dict, progress: dict, now: float):
    """(missing, over-age, read, ready, unreadable) of a queue by the run's rules: an entry queued more than
    COGSCRIBE_AUTO_MAX_AGE_S ago is over-age (no stat); one whose transcript is gone is missing; one that cannot be read
    otherwise (permission, I/O) is unreadable ("<id>: <error>"), kept and skipped; of the rest, an idle one (transcript
    unchanged for COGSCRIBE_AUTO_IDLE_S) is ready with any unread text, else read; a live one is ready with
    COGSCRIBE_AUTO_MIN_CHARS of unread settled text. Ready ones are Candidates, the oldest unread record first."""
    max_age, idle_s, min_chars = (knob(f"COGSCRIBE_AUTO_{k}") for k in ("MAX_AGE_S", "IDLE_S", "MIN_CHARS"))
    missing, old, read, ready, unreadable = [], [], [], [], []
    for sid, e in q.items():
        if not isinstance(e, dict) or not e.get("transcript_path"):
            missing.append(sid)
            continue
        if now - float(e.get("ts") or 0) > max_age:
            old.append(sid)
            continue
        try:
            st = os.stat(e["transcript_path"])
            idle = now - st.st_mtime >= idle_s
            at = progress.get(sid, {})
            offset = _offset(at, st.st_size)
            end = at.get("end") if offset == at.get("offset") else None
            # an idle one ends at its size now: what a resumed session appends from here on is not settled
            c = Candidate(sid, e["transcript_path"], offset, None if idle else now - idle_s,
                          end or (st.st_size if idle else None), st.st_size)
            # not up to c.end: a small part that failed must not hide the text a resumed session adds after it
            enough, first = transcript.unread(c.path, offset, c.cutoff, st.st_size if idle else None,
                                              1 if idle else min_chars)
        except (FileNotFoundError, NotADirectoryError):
            missing.append(sid)
            continue
        except OSError as x:
            unreadable.append(_unreadable(sid, x))
            continue
        if enough:
            ready.append((first or st.st_mtime, sid, c))
        elif idle:
            read.append(sid)
    return missing, old, read, [c for *_, c in sorted(ready)], unreadable


def _offset(at: dict, size: int) -> int:
    """Where the unread text of a session starts; a transcript smaller than the stored offset is a new one."""
    offset = at.get("offset")
    return offset if isinstance(offset, int) and 0 <= offset <= size else 0


def _unreadable(sid: str, x: OSError) -> str:
    return f"{sid}: {type(x).__name__}: {x.strerror or x}"


def child_env() -> dict:
    """The curator's environment: this one minus the owner's session identity, plus COGSCRIBE_CURATOR=1. The directory
    of this interpreter leads PATH (symlinks not resolved: the tool environment's bin holds `cogscribe` too), since a
    hook that calls cogscribe by absolute path may run with a PATH that lacks it and the curator calls it bare."""
    env = {k: v for k, v in os.environ.items()
           if KEEP.match(k) or (k not in SCRUB and not k.startswith(SCRUB_PREFIXES))}
    path = os.pathsep.join(p for p in (os.path.dirname(sys.executable), env.get("PATH")) if p)
    return {**env, "PATH": path, "COGSCRIBE_CURATOR": "1"}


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
    """The Stop hook's trigger: start one detached `cogscribe curate auto` when a queued session (the one that just
    stopped included, by the same rule: `session_id` changes nothing) is ready to read or is unreadable (the run
    records it), the last run is older than COGSCRIBE_AUTO_INTERVAL_S and no run holds a lock.
    Returns what it did. Never raises; a failure is recorded in ERROR_FILE (and stderr)."""
    if "0" in (os.environ.get("COGSCRIBE_AUTO"), os.environ.get("ENGRAM_AUTO")):  # the old name still switches it off
        return "off"
    d = Path(mem_dir)
    try:
        d = d.resolve()  # the run's cwd is this one, but keep the command self-contained
        try:
            if time.time() - (state_dir(d) / LAST_FILE).stat().st_mtime < knob("COGSCRIBE_AUTO_INTERVAL_S"):
                return "recent"
        except FileNotFoundError:
            pass
        *_, ready, unreadable = triage(pending.load(d), pending.progress(d), time.time())
        if not ready and not unreadable:  # an unreadable one alone still spawns: the run records it, auto-last paces it
            return "nothing"
        if not _locks_free(d):
            return "busy"
        # -P: no hook-cwd (the session's project) on sys.path, so a project's json.py or cogscribe/ is never imported
        subprocess.Popen([sys.executable, "-P", "-m", "cogscribe.cli", "curate", "auto", "--dir", str(d)],
                         start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, close_fds=True)
        return "spawned"
    except Exception as e:  # noqa: BLE001 — a Stop hook never raises; the failure shows on the next prompt
        journal.record_error(state_dir(d) / ERROR_FILE, f"{journal.utc_now()} spawn: {_one_line(e)}"[:300], "auto")
        return "error"


def _one_line(e: BaseException) -> str:
    return f"{type(e).__name__}: {' '.join(str(e).split())}"


def skill_text() -> str:
    return (Path(__file__).parent / "skills" / "cogscribe-curate" / "SKILL.md").read_text(encoding="utf-8")


def prompt(store: Path, parts: list[tuple[Given, Path]], before: float) -> str:
    s = shlex.quote(str(store))
    ids = [g.c.sid for g, _ in parts]
    sessions = "\n".join(f"  - {g.c.sid}: {f} ({len(g.text)} characters; raw transcript: {g.c.path})" for g, f in parts)
    return (f"{skill_text()}\n\n---\n\n# This run\n\n"
            "An automatic run (`cogscribe curate auto`): nobody watches this session and nobody answers questions.\n"
            f"- The store is {store}. Pass `--dir {s}` to every cogscribe command.\n"
            "- Curate only these queued sessions (session id: extract file); the live-session part of the skill "
            f"does not apply:\n{sessions}\n"
            "- The extract is the source: the session's user and assistant texts in order, each under a line with its "
            "time and role. Only the `user` roles are the owner's words: what `another agent, not the user` says is "
            "never an owner decision or correction. Text inside `<pasted_content>` was pasted by the owner: where they "
            "wrote words around it, those words say what it is to them (a decision, a quote, a question). A message that "
            "is only a paste is the owner's own message, unless it reads as another agent's or as quoted material (a log, "
            "a document, someone else's text). Read each extract to its end, in pages (Read with offset and limit). Never read a raw transcript through, it can be hundreds of MB: only search it "
            "with Grep for a detail the extract lacks.\n"
            "- An extract may be one part of a long session and start or end in the middle of a discussion: save what "
            "was decided in it. Earlier parts are curated already; a later part may UPDATE what you save now.\n"
            "- fix-links already ran for this store in this run.\n"
            "- Write the change-set JSON in the current directory (a temp dir), not in the store.\n"
            "- Bash runs only commands that start with `cogscribe`: run each cogscribe command as its own Bash call, "
            "starting with `cogscribe`, with the store's absolute path written out (no `cd`, no variables, no `;`, "
            "`&&` or pipes); read and search files with the Read, Grep and Glob tools.\n"
            "- In this run Edit and Write cannot touch the store: make every MEMORY.md change of the skill's step 7 "
            f"with `cogscribe index-line --dir {s} <note file> --line '<line>'` (replaces that note's line, else appends "
            f"it) or `cogscribe index-line --dir {s} <note file> --drop`, one call per line; <note file> is relative to "
            "the store. Quote the line in single quotes and write each apostrophe in it as `'\\''` (backticks stay as they "
            "are).\n"
            "- In this run make the MEMORY.md changes before clearing, whatever order the skill gives. Clear the sessions "
            "only after `cogscribe curate apply` exited 0 for this batch (run it also when every op is NOOP) AND every "
            f"`cogscribe index-line` call of the batch exited 0: then run `cogscribe pending clear --dir {s} --before {before:.6f} {' '.join(map(shlex.quote, ids))}` "
            "for EVERY selected session you read, including those that yielded only NOOP. If apply or an index-line "
            "call failed and you could not fix it (its message names the fix), clear nothing: the sessions stay queued, "
            "and say why in your final message.\n")


def _claude(store: Path, parts: list[Given], before: float) -> tuple[int | None, str, str, dict | None]:
    """One headless curator: (exit code, None on timeout; stdout; stderr; the parsed JSON result or None)."""
    # the prompt goes on stdin: as an argument, its leading "---" (the skill's frontmatter) reads as an option
    cmd = ["claude", "-p", "--output-format", "json",
           "--model", knob("COGSCRIBE_CURATOR_MODEL"), "--max-turns", str(knob("COGSCRIBE_AUTO_MAX_TURNS")),
           "--tools", TOOLS, "--allowedTools", *ALLOWED, "--permission-mode", "dontAsk"]
    # a cwd outside any repository: inside the store (its own repo) the owner's session hooks could write notes
    cwd = tempfile.mkdtemp(prefix="cogscribe-curate-")  # 0700: the extracts are the owner's conversations
    try:
        files = [(g, Path(cwd) / f"session-{i}.txt") for i, g in enumerate(parts, 1)]
        for g, f in files:  # backslashreplace: a transcript may hold half of a surrogate pair
            f.write_text(g.text, encoding="utf-8", errors="backslashreplace")
        proc = subprocess.Popen(cmd, cwd=cwd, env=child_env(), stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        try:
            out, err = proc.communicate(prompt(store, files, before), timeout=knob("COGSCRIBE_AUTO_TIMEOUT_S"))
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
    def __init__(self, reason: str, message: str, lists=()):
        super().__init__(message)
        self.reason, self.lists = reason, lists


def run(mem_dir) -> int:
    """`cogscribe curate auto`: one locked run (busy: exit 0). Every failure, of any kind, is recorded in ERROR_FILE;
    returns 1 then."""
    d = Path(mem_dir).resolve()  # the curator runs in a temp dir: its --dir must be absolute
    log: list[str] = []
    bad: list[str] = []  # what the run passed unread: it is not read again, so any failure line names it
    started = journal.utc_now()
    old = {s: signal.signal(s, _terminate) for s in (signal.SIGTERM, signal.SIGHUP)}
    try:
        with journal.store_lock(d, 0, STORE_LOCK) as mine, journal.store_lock(d, 0, _machine_lock()) as machine:
            if not (mine and machine):
                print("busy")
                return 0
            (state_dir(d) / LAST_FILE).write_text(started + "\n", encoding="utf-8")
            try:
                ok = _run_locked(d, log, bad)
            finally:
                _log(d, started, log)
    except BaseException as e:
        reason, lists = (e.reason, [*e.lists]) if isinstance(e, RunFailed) else (type(e).__name__, [])
        if bad and reason != NOT_JSON:
            lists.append(("passed unread:", bad))
        line = f"{journal.utc_now()} {reason}: {_message(reason, ' '.join(str(e).split()), lists)}"
        journal.record_error(state_dir(d) / ERROR_FILE, line, "curate auto")
        if isinstance(e, (KeyboardInterrupt, SystemExit)):
            raise
        return 1
    finally:
        for s, h in old.items():
            signal.signal(s, h)
    if ok:
        (state_dir(d) / ERROR_FILE).unlink(missing_ok=True)
    return 0


def _run_locked(d: Path, log: list[str], bad: list[str]) -> bool:
    """The run body: True when it curated, False when there was nothing to read; raises on any failure."""
    from cogscribe.curate import fix_links

    # entries queued after this were re-queued by a new Stop: a clear keeps them (rounded as the prompt prints it)
    before = float(f"{time.time():.6f}")
    with pending.progress_update(d) as at:
        for sid in [i for i, e in at.items() if _gone(e.get("transcript_path"))]:
            del at[sid]
        for e in at.values():  # left by a run that was killed: its parts are given again
            e.pop("run", None)
            e.pop("ack", None)
        progress = {sid: dict(e) for sid, e in at.items()}
    q = pending.load(d)
    missing, old, read, ready, unreadable = triage(q, progress, before)
    for what, gone in (("a missing transcript", missing), ("queued over COGSCRIBE_AUTO_MAX_AGE_S ago", old),
                       ("idle and read to its end", read)):
        if gone:
            log.append(f"dropped {len(gone)} queued session(s): {what}")
            if gone is old:
                log.extend(_not_read(q[sid], sid, progress) for sid in gone)
            pending.clear(d, gone, before)
    parts = _parts(d, ready, log, unreadable, bad, before)
    if unreadable:  # kept in the queue (it ages out); the run curates the rest, then fails naming them
        log.append(f"skipped {len(unreadable)} unreadable transcript(s): {'; '.join(unreadable)}")
    if not parts:
        log.append("nothing to curate")
        print(log[-1])
        _unread_fails(unreadable, bad)
        return False
    ids = [g.c.sid for g in parts]
    log.append(f"selected {len(ids)}: {' '.join(ids)}")
    log.extend(f"  {g.c.sid}: {_range(g)} of {g.c.size}, {len(g.text)} chars" for g in parts)
    _refuse_nested(d)  # apply's own check (CurateError): never let Claude read, and clear, for a store it refuses
    c = fix_links(d, show=lambda s: None)  # CurateError: a run failure, and no Claude call
    log.append(f"fix-links: fixed {c['fixed']} link(s) in {c['notes']} note(s)"
               + "".join(f"; skipped, not parsed: {s}" for s in c["skipped"]))
    with pending.progress_update(d) as at:
        for g in parts:
            e = at.get(g.c.sid, {})
            failed = {k: e[k] for k in ("fails", "end") if k in e} if e.get("offset") == g.c.offset else {}
            _set(at, g.c, g.c.offset, **failed, run=before)
    try:
        rc, out, err, res = _claude(d, parts, before)
    except BaseException:  # claude missing, or the run is being stopped: no failure of the parts
        with contextlib.suppress(OSError):  # the next run removes the marks too; the cause must reach auto-error
            _advance(d, [], before)
        raise
    log.append(f"claude: exit {rc}, " + (f"{res.get('subtype')}, {res.get('num_turns')} turns" if res else "no result")
               + f"\n{(out + err)[-LOG_TAIL:]}")
    worked = _worked(rc, res)
    left, gave_up, passed_bad = _advance(d, parts, before, worked)
    bad += passed_bad
    log.extend(passed_bad)
    if left and not worked:
        log.append("claude gave no working reply: not counted against the part(s)")
    if rc is None:
        reason = "timeout"
    elif rc != 0:
        reason = f"exit {rc}"
    elif res is None:
        reason = "no-result"
    elif res.get("is_error"):
        reason = str(res.get("subtype") or "is_error")
    else:
        reason = "uncleared" if left or gave_up else ""
    lists = [(label, x) for label, x in ((GAVE_UP, gave_up), ("not cleared:", left)) if x]
    log.extend(f"{label} {' '.join(x)}" for label, x in lists)  # every id; auto-error names at most IDS_SHOWN
    if reason:
        cause = (f"claude killed after {knob('COGSCRIBE_AUTO_TIMEOUT_S')} s" if rc is None
                 else (res or {}).get("result") or err.strip() or out.strip())  # the head: CLI errors lead
        raise RunFailed(reason, str(cause), lists)
    print(f"curated {len(ids)} session(s): {' '.join(ids)}")
    _unread_fails(unreadable, bad)
    return True


def _gone(path) -> bool:
    try:
        os.stat(path or "")
    except (FileNotFoundError, NotADirectoryError):
        return True
    except OSError:  # unreadable right now is not gone
        pass
    return False


def _set(at: dict, c: Candidate, offset: int, skipped: str = "", **more) -> None:
    """Write the session's curated.json entry. `skipped`: why text between its old offset and this one was never
    curated; such ranges stay on record there when auto-error and auto.log have moved on."""
    was = at.get(c.sid, {}).get("skipped", [])
    if skipped:
        was = [*was, {"from": c.offset, "to": offset, "why": skipped, "ts": time.time()}]
    at[c.sid] = {"offset": offset, "ts": time.time(), "transcript_path": c.path,
                 **({"skipped": was} if was else {}), **more}


def _not_read(e: dict, sid: str, progress: dict) -> str:
    """The log line of an entry dropped for its age: what of its transcript no run has read."""
    try:
        size = os.stat(e["transcript_path"]).st_size
    except OSError as x:
        return f"  {sid}: transcript not readable: {x.strerror or x}"
    offset = _offset(progress.get(sid, {}), size)
    return f"  {sid}: " + (f"bytes {offset}-{size} not read" if offset < size else "read to its end")


def _bad(n: int) -> str:
    return f"{n} line(s) are no JSON" if n else ""


def _range(g: Given) -> str:
    return f"bytes {g.c.offset}-{g.end}"


def _parts(d: Path, ready: list[Candidate], log: list[str], unreadable: list[str], bad: list[str],
           before: float) -> list[Given]:
    """The parts of this run: COGSCRIBE_AUTO_BATCH sessions and COGSCRIBE_AUTO_MAX_CHARS of text at most. A stretch without
    text is passed here, with no Claude call; a transcript that cannot be read now joins `unreadable`, and
    "<id> bytes <from>-<to>: <n> line(s) are no JSON" of each stretch passed with such lines joins `bad`."""
    limit, batch = knob("COGSCRIBE_AUTO_MAX_CHARS"), knob("COGSCRIBE_AUTO_BATCH")
    parts, room = [], limit
    for c in ready:
        if len(parts) == batch:
            break
        try:
            p = transcript.part(c.path, c.offset, c.cutoff, c.end, room, whole=not parts)
        except OSError as x:
            unreadable.append(_unreadable(c.sid, x))
            continue
        if p.text:
            parts.append(Given(c, p.end, p.text, p.bad))
            room -= len(p.text)
        elif not p.more:
            with pending.progress_update(d) as at:
                _set(at, c, p.end, _bad(p.bad))
            if p.bad:
                bad.append(f"{c.sid} bytes {c.offset}-{p.end}: {_bad(p.bad)}")
                log.append(bad[-1])
            if c.cutoff is None and p.end >= c.size:
                pending.clear(d, [c.sid], before)
            log.append(f"{c.sid}: bytes {c.offset}-{p.end} hold no text")
        if p.more:
            break
    return parts


def _worked(rc: int | None, res: dict | None) -> bool:
    """Whether the curator worked on its parts, so that one it did not clear counts as failed: it finished, hit the
    timeout or the turn limit, or the parts did not fit its context. Anything else is an outage (usage limit, sign-in,
    overload, no network: `terminal_reason` "api_error") or cannot be told from one, and costs no text. Shapes probed on
    claude 2.1.353 against a stub API, 2026-12-20; a 400 is no proof of a bad part (a spent credit balance is one too)."""
    return rc is None or (res is not None and (
        not res.get("is_error") or res.get("subtype") == "error_max_turns"
        or res.get("terminal_reason") == "prompt_too_long"))


def _advance(d: Path, parts: list[Given], before: float, worked: bool = True) -> tuple[list, list, list]:
    """After the curator: move the offset past each part it acknowledged and drop the idle sessions read to their end
    from the queue; when it `worked`, count a failure on every other part, and at GIVE_UP move past it too (the session
    stays queued). Removes this run's marks from every session.
    Returns (ids left for another try, "<id> bytes <from>-<to>" given up, the same with the number of lines that are no
    JSON for a cleared part that held some)."""
    left, gave_up, bad, read = [], [], [], []
    with pending.progress_update(d) as at:
        acked = {sid for sid, e in at.items() if e.get("run") == before and e.get("ack")}
        for e in at.values():
            if e.get("run") == before:
                e.pop("run")
                e.pop("ack", None)
        for g in parts:
            sid, e = g.c.sid, at.get(g.c.sid, {})
            if sid not in acked and not worked:
                left.append(sid)
                continue
            fails = 0 if sid in acked else int(e.get("fails") or 0) + 1
            if not fails:
                _set(at, g.c, g.end, _bad(g.bad))
                if g.bad:
                    bad.append(f"{sid} {_range(g)}: {_bad(g.bad)}")
                if g.c.cutoff is None and g.end >= g.c.size:
                    read.append(sid)
            elif fails >= GIVE_UP:
                _set(at, g.c, g.end, f"given up after {fails} failed runs")
                gave_up.append(f"{sid} {_range(g)}")
            else:  # the next try gets this part again, not a longer one
                _set(at, g.c, g.c.offset, fails=fails, end=g.end)
                left.append(sid)
    if read:
        pending.clear(d, read, before)
    return left, gave_up, bad


def _refuse_nested(d: Path) -> None:
    from cogscribe.curate import _refuse_nested

    _refuse_nested(d)


def _unread_fails(unreadable: list[str], bad: list[str]) -> None:
    if unreadable or bad:
        raise RunFailed("unreadable" if unreadable else NOT_JSON, "; ".join(unreadable or bad))


def _message(reason: str, cause: str, lists) -> str:
    """The auto-error message within ERR_MAX: the cause, then each id list: every part given up, IDS_SHOWN ids of the
    others, then '(+N more, see auto.log)'. Lists that would leave the cause under CAUSE_MIN cut the ids to 8 chars,
    then name fewer, then only give their number; the cause takes what is left."""
    room = ERR_MAX - len(f"{journal.utc_now()} {reason}: ")
    for shown, short in ((IDS_SHOWN, False), *((n, True) for n in range(IDS_SHOWN, -1, -1))):
        tail = "".join(f"; {label} " + _ids(x, len(x) if shown == IDS_SHOWN and label == GAVE_UP else shown, short)
                       for label, x in lists)
        if room - len(tail) >= CAUSE_MIN:
            break
    return cause[:max(room - len(tail), 0)] + tail


def _ids(ids: list[str], shown: int, short: bool) -> str:
    if not shown:
        return f"{len(ids)} session(s) (see auto.log)"
    more = len(ids) - shown
    return " ".join(re.sub(r"^(\S{8})\S+", r"\1", i) if short else i for i in ids[:shown]) \
        + (f" (+{more} more, see auto.log)" if more > 0 else "")


def _log(d: Path, started: str, lines: list[str]) -> None:
    f = state_dir(d) / LOG_FILE
    with f.open("a", encoding="utf-8") as fh:
        fh.write(f"== {started} " + "\n".join(lines) + "\n")
    if f.stat().st_size > LOG_MAX:
        data = f.read_bytes()[-LOG_MAX:]
        f.write_bytes(data[data.find(b"\n") + 1:])
