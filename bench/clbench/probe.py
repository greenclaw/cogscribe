"""Read by the runner through stdin inside an agent's container: the notes and the state of the arm's tool, as JSON.
Arguments: arm, session id (optional). It writes nothing."""
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import urllib.request
from pathlib import Path

MEMORY = Path("/workspace/.claude/projects/-workspace/memory")
CM = Path.home() / ".claude-mem"


def read(path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def notes():
    files = [f for f in MEMORY.rglob("*.md") if ".engram" not in f.parts and ".git" not in f.parts] if MEMORY.is_dir() else []
    return {str(f.relative_to(MEMORY)): hashlib.sha256(f.read_bytes()).hexdigest()[:16] for f in files}


def engram():
    own, result = MEMORY / ".engram", None
    log = own / "auto.log"
    for line in log.read_text(errors="replace").splitlines() if log.exists() else []:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict) and r.get("type") == "result":
            result = r
    errors = {n: (own / n).read_text()[:400] for n in ("auto-error", "journal-error", "index-error") if (own / n).exists()}
    return {"pending": sorted(read(own / "pending.json", {})), "errors": errors, "recalled": sorted(f.stem for f in (own / "shown").glob("*.json")),
            "curator": result and {k: result.get(k) for k in ("uuid", "session_id", "is_error", "subtype", "num_turns", "modelUsage")}}


def said(text):
    """What claude-mem's log tells: (faults of the API, the login or the observer itself, inputs it gave up). No counter shows the latter."""
    faults, drops = [], []
    for line in text.splitlines():
        if m := re.search(r"Observer stopped; skipped pending inputs.*?reason=([\w-]+)", line):
            faults.append(f"observer stopped: {m[1]}")
        elif m := re.search(r"Generator paused for (rate_limit|transport)", line):  # every other pause keeps its inputs and is no trouble
            faults.append(f"observer paused: {m[1]}")
        elif re.search(r"\] (Observer|Generator) failed( \{|\s*$)", line):  # a thrown error; it ends the session and its inputs with it
            kind = re.search(r"\bkind=([\w-]+)", line)
            faults.append(f"observer failed: {kind[1] if kind else 'error'}")
        elif "Conversation observation request failed" in line:  # never sent again; "(success)" stands before Claude Code's report of an API error
            (faults if "failed (success)" in line else drops).append("an observation met an API error" if "failed (success)" in line else "observation failed")
        elif "no try left — dropping it" in line and "preview=API Error" in line:  # an API error that came as the observer's reply
            faults.append("a batch met an API error")
        elif "Batch parked: its paid-send budget is spent" in line or "no try left — dropping it" in line:
            drops.append("batch given up")
        elif "Oversized field compression failed" in line:  # its own request for a shorter text of a long input; a cut one is stored instead
            faults.append("a request to shorten an input failed")
        elif re.search(r"Oversized field (compression unusable|too large to condense)", line):
            drops.append("input cut")
        elif "Conversation observations could not be stored" in line:
            drops.append("observation not stored")
        elif "Dropping the buffered summarize" in line:
            drops.append("summary given up")
    return faults, drops


def claude_mem(session):
    port = read(CM / "worker.pid", {}).get("port")
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{port}/api/processing-status", timeout=10) as r:
            status = json.load(r)
    except (OSError, ValueError) as e:
        status = {"unreachable": f"{type(e).__name__}: {e}"[:200]}
    hooks = subprocess.run(["pgrep", "-fc", "claude-mem hook|hook-service"], capture_output=True, text=True).stdout.strip()
    spool = len(list((CM / "state" / "hook-spool").glob("*.json")))
    # Its one request per turn about the conversation itself is in no queue it reports; only the record of the child process shows it.
    asking = sum(p.get("type") == "sdk-standalone" and Path(f"/proc/{p.get('pid')}").exists() for p in read(CM / "supervisor.json", {}).get("processes", {}).values())
    found = {"status": status, "hooks": int(hooks or 0), "spool": spool, "asking": asking, "observations": 0, "summaries": 0, "calls": {}, "session": None}
    found["idle"] = "unreachable" not in status and not status["isProcessing"] and status["queueDepth"] == 0 \
        and not status["parkedSessions"] and not spool and not found["hooks"] and not asking
    text = "".join(f.read_text(errors="replace") for f in sorted((CM / "logs").glob("*.log")))
    found["faults"], found["drops"] = said(text)
    if not (CM / "claude-mem.db").exists():
        return found
    db = sqlite3.connect(f"file:{CM / 'claude-mem.db'}?mode=ro", uri=True, timeout=10)
    found["observations"] = db.execute("select count(*) from observations").fetchone()[0]
    found["summaries"] = db.execute("select count(*) from session_summaries").fetchone()[0]
    for model, *n in db.execute("select model, count(*), sum(input_tokens), sum(cache_read_tokens), sum(cache_creation_tokens), sum(output_tokens) "
                                "from observer_model_calls group by model"):
        found["calls"][model] = [x or 0 for x in n]
    if session:
        row = db.execute("select id, (select count(*) from user_prompts where content_session_id = ?) from sdk_sessions "
                         "where content_session_id = ?", (session, session)).fetchone()
        if row:
            calls = db.execute("select count(*) from observer_model_calls where session_db_id = ?", (row[0],)).fetchone()[0]
            uses = db.execute("select count(*) from tool_uses where content_session_id = ?", (session,)).fetchone()[0]
            stored = [db.execute(f"select count(*) from {t} where memory_session_id in (select memory_session_id from sdk_sessions "
                                 "where content_session_id = ?)", (session,)).fetchone()[0] for t in ("observations", "session_summaries")]
            found["session"] = {"prompts": row[1], "calls": calls, "tool_uses": uses, "observations": stored[0], "summaries": stored[1]}
    return found


if __name__ == "__main__":
    arm, session = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else None)
    tool = {"engram": engram, "claude-mem": lambda: claude_mem(session)}.get(arm, dict)()
    index = MEMORY / "MEMORY.md"
    print(json.dumps({"notes": notes(), "index_lines": len(index.read_text(errors="replace").splitlines()) if index.exists() else 0,
                      "tool": tool, "load": os.getloadavg()[0]}))
