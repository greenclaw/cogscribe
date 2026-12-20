"""Runs inside the agent container: lays out the project and the store, runs the sessions of one cell, copies out
what the host needs. Input /in (read-only): spec.json, steps/<i>/{tree,stage}, store/, index/. Output /out.

spec.json: {"cond", "model", "curator_model", "timeout_s", "steps": [{"kind": "session" | "task", "prompts": [...],
"base": str | null, "save_prompt": str (optional: one more turn when the session changed no note)} | {"kind": "curate"} |
{"kind": "keep", "patterns": [...]}]}. "keep" ends the cell when the notes already state the fact; else it hands the session to
engram, curates, and turns engram's hooks on for the session after it."""
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import metrics

HOME = Path.home()
PROJ = HOME / "proj"
CFG = HOME / ".claude"
MEM = CFG / "projects" / "-home-u-proj" / "memory"
GIT = ["git", "-c", "user.email=dev@example.com", "-c", "user.name=dev", "-c", "commit.gpgsign=false"]
CHECK_NOTE = [{"matcher": tool, "hooks": [{"type": "command", "if": f"{tool}(**/memory/**)",
                                           "command": "engram check-note"}]} for tool in ("Write", "Edit")]
SETTINGS = {
    "C0": {"autoMemoryEnabled": False},
    "C1": {},
    "C2": {"hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": "engram hook"}]}],
                     "Stop": [{"hooks": [{"type": "command", "command": "engram pending add"}]}],
                     "PreToolUse": CHECK_NOTE}},
}


def lay(dest, tree, base=None, stage=None):
    """A fresh project: base package (if any) plus the task's tree, committed; staged files stay uncommitted."""
    shutil.rmtree(dest, ignore_errors=True)
    if base:
        shutil.copytree(base, dest)
    else:
        dest.mkdir(parents=True)
    if tree.is_dir():
        shutil.copytree(tree, dest, dirs_exist_ok=True)
    for cmd in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "Import"]):
        subprocess.run([*GIT, "-C", str(dest), *cmd], check=True)
    if stage and stage.is_dir():
        shutil.copytree(stage, dest, dirs_exist_ok=True)


def claude(prompt, spec, resume=None):
    cmd = ["claude", "-p", "--model", spec["model"], "--permission-mode", "bypassPermissions", "--output-format", "json",
           "--disallowedTools", "WebSearch", "WebFetch"]
    start = time.time()
    try:
        p = subprocess.run(cmd + (["--resume", resume] if resume else []), input=prompt, cwd=PROJ, text=True,
                           capture_output=True, timeout=spec["timeout_s"])
        out, err, code = p.stdout, p.stderr, p.returncode
    except subprocess.TimeoutExpired:
        out, err, code = "", "timeout", None
    try:
        result = json.loads(out)
        result = result[-1] if isinstance(result, list) else result
    except ValueError:
        result = None
    return {"code": code, "wall_s": round(time.time() - start, 2), "result": result, "stderr": err[-2000:]}


def notes():
    return {f.name: f.read_bytes() for f in MEM.rglob("*.md")} if MEM.is_dir() else {}


def curate(spec):
    env = {**os.environ, "ENGRAM_AUTO_IDLE_S": "0", "ENGRAM_CURATOR_MODEL": spec["curator_model"]}
    start = time.time()
    p = subprocess.run(["engram", "curate", "auto", "--dir", str(MEM)], env=env, text=True, capture_output=True)
    log = MEM / ".engram" / "auto.log"
    return {"code": p.returncode, "wall_s": round(time.time() - start, 2), "stderr": p.stderr[-2000:],
            "log": log.read_text(errors="replace") if log.exists() else ""}


def keep(spec, step, session_id):
    start, index = Path("/in/store"), Path("/in/index")
    if metrics.stored(MEM, step["patterns"], start if start.is_dir() else None):
        return None
    if index.is_dir():
        shutil.copytree(index, MEM / ".engram", dirs_exist_ok=True)
    stop = {"hook_event_name": "Stop", "session_id": session_id, "cwd": str(PROJ),
            "transcript_path": str(CFG / "projects" / "-home-u-proj" / f"{session_id}.jsonl")}
    subprocess.run(["engram", "pending", "add", "--dir", str(MEM)], input=json.dumps(stop), text=True, check=True)
    (CFG / "settings.json").write_text(json.dumps(SETTINGS["C2"]))
    return curate(spec)


def main():
    src, out = Path("/in"), Path("/out")
    spec = json.loads((src / "spec.json").read_text())
    CFG.mkdir(exist_ok=True)
    (CFG / "settings.json").write_text(json.dumps(SETTINGS[spec["cond"]]))
    if (src / "store").is_dir() and spec["cond"] != "C0":
        shutil.copytree(src / "store", MEM)  # copy2 keeps the mtimes the prebuilt index was made for
        if spec["cond"] == "C2" and (src / "index").is_dir():
            shutil.copytree(src / "index", MEM / ".engram")
    done, session = [], None
    for i, step in enumerate(spec["steps"]):
        row = {"kind": step["kind"], "load": os.getloadavg()[0]}
        if step["kind"] == "curate":
            row["curate"] = curate(spec)
        elif step["kind"] == "keep":
            row["curate"] = keep(spec, step, session)
        else:
            here = src / "steps" / str(i)
            lay(PROJ, here / "tree", step.get("base"), here / "stage")
            row["turns"], session, before = [], None, notes()
            for prompt in [*step["prompts"], step.get("save_prompt")]:
                if prompt is None or (prompt == step.get("save_prompt") and notes() != before):
                    continue
                turn = claude(prompt, spec, session)
                row["turns"].append(turn)
                session = (turn["result"] or {}).get("session_id")
                if not session:
                    break
        if MEM.is_dir():
            shutil.copytree(MEM, out / f"store-{i}", ignore=shutil.ignore_patterns(".git", "*.npy"))
        done.append(row)
        (out / "entry.json").write_text(json.dumps(done))
        if step["kind"] == "keep" and row["curate"] is None:
            break
    shutil.copytree(PROJ, out / "project", symlinks=True)
    shutil.copytree(CFG / "projects", out / "transcripts", ignore=shutil.ignore_patterns("memory"))


if __name__ == "__main__":
    main()
