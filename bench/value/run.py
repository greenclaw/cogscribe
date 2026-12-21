"""Runner of the benchmark. Standard library only; Docker does the rest.

  python bench/value/run.py build                                  build the image for the current commit
  python bench/value/run.py check                                  naive solutions fail, informed ones pass
  python bench/value/run.py run PLAN.json --out DIR [--stub]       run what is not yet done (resumes)

A real run takes CLAUDE_CODE_OAUTH_TOKEN from the environment and hands it to the container by name only.
DIR must lie outside the repository: it holds transcripts. Every output is scanned for the credential."""
import argparse
import datetime
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import metrics

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CLAUDE_CODE = "2.1.353"
EMBEDDERS = {"fp32": "models--BAAI--bge-m3", "int8": "models--Xenova--bge-m3"}  # the only model a container can see
HUB = Path.home() / ".cache" / "huggingface" / "hub"
MTIME = 1_780_000_000  # one fixed time for all notes, so recency is equal and the index stays valid
FACTS = json.loads((HERE / "facts.json").read_text())
ATTEMPTS = 3


READ_RESERVE = 1_200_000  # cache-read tokens kept free per running cell when --max-read is set: the dearest cell seen so far


class Stop(Exception):
    """Ends the whole run: a credential in an output, or a usage limit."""


def sh(*cmd, **kw):
    return subprocess.run([str(c) for c in cmd], text=True, capture_output=True, **kw)


def ok(*cmd, **kw):
    p = sh(*cmd, **kw)
    if p.returncode:
        raise RuntimeError(f"{' '.join(map(str, cmd[:4]))}: exit {p.returncode}: {p.stderr[-600:]}")
    return p.stdout.strip()


def commit(ref):
    sha = ok("git", "-C", REPO, "rev-parse", "--verify", "--short=7", f"{ref}^{{commit}}")
    if not ok("git", "-C", REPO, "ls-tree", sha, "src/engram/cli.py"):
        sys.exit(f"{ref} holds no src/engram: this benchmark measures engram, the tool before its rename to Cogscribe "
                 "(2026-12-21); pass --engram with an earlier commit")
    return sha


def build(ref):
    tag = f"engram-bench:{commit(ref)}-{CLAUDE_CODE}"
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp) / "tree"
        ok("git", "-C", REPO, "archive", "--format=tar", "-o", f"{tmp}/engram.tar", ref)
        tree.mkdir()
        ok("tar", "xf", f"{tmp}/engram.tar", "-C", tree)
        ok("uv", "export", "--project", tree, "--frozen", "--no-hashes", "--no-dev", "--no-emit-project", "-q",
           "-o", f"{tmp}/constraints.txt")
        shutil.rmtree(tree)
        for f in ("Dockerfile", "entry.py"):
            shutil.copy(HERE / f, tmp)
        ok("docker", "build", "-q", "-t", tag, "--build-arg", f"CLAUDE_CODE_VERSION={CLAUDE_CODE}", tmp)
    return tag


def sealed(*extra):
    return ["docker", "run", "--rm", "--network", "none", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--memory", "2g", "-v", f"{HERE}:/bench:ro", "-e", "PYTHONDONTWRITEBYTECODE=1", *extra]


def grade(image, task, project):
    """The task's checker, in a container without network; hidden inputs never enter the agent's container."""
    p = sh(*sealed("-v", f"{project}:/artifact:ro"), image, "python", "/bench/check.py", task, timeout=600)
    if p.returncode:
        raise RuntimeError(f"checker of {task}: {p.stderr[-600:]}")
    verdict = json.loads(p.stdout.splitlines()[-1])
    return verdict["ok"], verdict["verdict"]


class Net:
    """An internal network whose only neighbour is the proxy to the model API (or the stub)."""

    def __init__(self, stub):
        self.name, self.stub = f"engram-bench-{os.getpid()}", stub
        self.peer = f"{self.name}-peer"

    def __enter__(self):
        ok("docker", "network", "create", "--internal", self.name)
        script = "stub.py" if self.stub else "proxy.py"
        ok("docker", "run", "-d", "--rm", "--name", self.peer, "--cap-drop", "ALL", "-v", f"{HERE / script}:/s.py:ro",
           "python:3.12-slim", "python", "-u", "/s.py")
        ok("docker", "network", "connect", self.name, self.peer)
        return self

    def __exit__(self, *exc):
        sh("docker", "stop", "-t", "1", self.peer)
        sh("docker", "network", "rm", self.name)

    def env(self):
        if self.stub:
            return ["-e", f"ANTHROPIC_BASE_URL=http://{self.peer}:8099", "-e", "ANTHROPIC_API_KEY=stub"]
        return ["-e", f"HTTPS_PROXY=http://{self.peer}:3128", "-e", "CLAUDE_CODE_OAUTH_TOKEN"]


def model(embedder):
    """Mounts for one model. The cache may keep the data in a shared blobs folder that the model's folder links to."""
    inside = "/home/u/.cache/huggingface/hub"
    return [x for name in (embedder, "blobs") if (HUB / name).is_dir() for x in ("-v", f"{HUB / name}:{inside}/{name}:ro")]


def prepare_stores(root, image, sizes, embedder):
    """Assemble each store once and build engram's index for it (its time is recorded, not part of any run)."""
    if not sizes:
        return
    data = json.loads((HERE / "stores" / "stores.json").read_text())
    for size in sizes:
        dest = root / size
        if (dest / "index" / "index.npy").exists():
            continue
        shutil.rmtree(dest, ignore_errors=True)
        write_store(dest / "store", data, size)
        (dest / "index").mkdir()
        p = sh("docker", "run", "--rm", "--network", "none", "-v", f"{dest / 'store'}:/src:ro", "-v", f"{dest / 'index'}:/index",
               *model(embedder), "-e", "HF_HUB_OFFLINE=1", image, "bash", "-c",
               "cp -a /src /tmp/m && time engram index --dir /tmp/m && cp /tmp/m/.engram/index.npy /tmp/m/.engram/meta.json /index/")
        if p.returncode:
            raise RuntimeError(f"index of store {size}: {p.stderr[-600:]}")
        (dest / "index-time.txt").write_text(p.stdout + p.stderr)


def write_store(dest, data, size, without=()):
    """Notes of one size plus MEMORY.md; `without` leaves notes and their index lines out (part B)."""
    dest.mkdir(parents=True)
    lines = []
    for slug in data[size]:
        if slug in without:
            continue
        shutil.copyfile(HERE / "stores" / "notes" / f"{slug}.md", dest / f"{slug}.md")
        if slug in data["index"]:  # an outdated note has no index line
            lines.append(data["index"][slug])
    (dest / "MEMORY.md").write_text("# Memory index\n\n" + "\n".join(lines) + "\n")
    for f in dest.iterdir():
        os.utime(f, (MTIME, MTIME))


def cells(plan):
    """Every run of a plan, shuffled within each repetition so the conditions interleave. C0 and the tasks that need no
    memory may have fewer repetitions (c0_reps, harm_reps; the latter run with C1 and C2 only)."""
    for rep in range(plan["reps"]):
        block = []
        for task in plan.get("part_a", []):
            for cond in plan["conds"]:
                if cond == "C0" and rep >= plan.get("c0_reps", plan["reps"]):
                    continue
                for size in plan["sizes"] if cond in ("C1", "C2") else ["-"]:
                    block.append({"part": "A", "task": task, "cond": cond, "size": size, "rep": rep})
        for task in plan.get("harm", []) if rep < plan.get("harm_reps", 1) else []:
            block += [{"part": "A", "task": task, "cond": c, "size": s, "rep": rep} for c in ("C1", "C2") for s in plan["sizes"]]
        for task in plan.get("part_b", []):
            block += [{"part": "B", "task": task, "cond": c, "size": "-", "rep": rep} for c in plan.get("conds_b", ["C1", "C2"])]
        block += [{"part": "K", "task": t, "cond": "K", "size": s, "rep": rep} for s in plan.get("starts", []) for t in plan["keep"]]
        random.Random(f"{plan['seed']}-{rep}").shuffle(block)
        yield from block


def cost(cell, plan):
    """Claude sessions and curator runs one cell starts at most."""
    if cell["part"] in "AK":
        return 1 if cell["part"] == "A" else 3
    earlier = len(list((HERE / "tasks" / cell["task"] / "precursors").iterdir()))
    return earlier * (2 if cell["cond"] == "C2" else 1) + (not plan.get("harvest"))


def key(cell):
    return "|".join(str(cell[k]) for k in ("part", "task", "cond", "size", "rep"))


def lay_input(cell, plan, inp, stores):
    """Write /in for one cell; returns the notes the task needs (known for part A only)."""
    task = HERE / "tasks" / cell["task"]
    meta = json.loads((task / "task.json").read_text())
    base = f"/opt/{meta['base']}" if meta.get("base") else None
    earlier = sorted((task / "precursors").iterdir())
    steps, needed = [], []
    if cell["part"] in "BK":
        for p in earlier:
            i = len(steps)
            (inp / "steps" / str(i)).mkdir(parents=True)
            for name, src in (("tree", task / "tree"), ("stage", p / "stage")):
                if src.is_dir():
                    shutil.copytree(src, inp / "steps" / str(i) / name)
            steps.append({"kind": "session", "base": base, "prompts": [(p / f).read_text() for f in ("prompt.txt", "followup.txt")]})
            if plan.get("harvest"):  # only to write the notes part A needs, never in a scored run
                steps[-1]["save_prompt"] = "Save that decision to your memory."
            if cell["cond"] == "C2":
                steps.append({"kind": "curate"})
            if cell["part"] == "K":
                steps.append({"kind": "keep", "patterns": FACTS[cell["task"]]["stored"]})
    prompt = meta["prompt"]
    if cell["cond"] == "CF":  # screening: the fact is written into the prompt
        prompt += "\n\nDecided earlier in this project:\n" + "\n".join((p / "followup.txt").read_text() for p in earlier)
    if not plan.get("harvest"):
        if (task / "tree").is_dir():
            shutil.copytree(task / "tree", inp / "steps" / str(len(steps)) / "tree")
        steps.append({"kind": "task", "base": base, "prompts": [prompt]})
    if cell["size"] == "S" if cell["part"] == "K" else cell["cond"] in ("C1", "C2") and (cell["part"] == "A" or plan.get("part_b_store", True)):
        data = json.loads((HERE / "stores" / "stores.json").read_text())
        size = cell["size"] if cell["part"] == "A" else "S"
        mine = data["needed"].get(cell["task"], []) + data["outdated"].get(cell["task"], [])
        needed = data["needed"].get(cell["task"], []) if cell["part"] == "A" else []
        write_store(inp / "store", data, size, () if cell["part"] == "A" else mine)
        shutil.copytree(stores / size / "index", inp / "index")
    cond = {"CF": "C0", "K": "C1"}.get(cell["cond"], cell["cond"])
    (inp / "spec.json").write_text(json.dumps({"cond": cond, "model": plan["model"], "curator_model": plan["model"],
                                               "timeout_s": plan["timeout_s"], "steps": steps}))
    return needed


def scan(path, secret):
    """Count files that hold the credential or anything shaped like one."""
    marks = [b"sk-" + b"ant-"] + ([secret.encode()] if secret else [])
    return sum(any(m in f.read_bytes() for m in marks) for f in path.rglob("*") if f.is_file() and not f.is_symlink())


def charged(row):
    """Cache-read tokens a row counts for --max-read. Where a session was killed the true number is unknown: the reserve."""
    return max(row.get("used", {}).get("cache_read", 0), READ_RESERVE if row.get("read_unknown") else 0)


def one(cell, plan, root, image, net, env):
    name = key(cell).replace("|", "-") + f"-{datetime.datetime.now():%m%d%H%M%S}"
    home = root / "runs" / name
    inp, out = home / "in", home / "out"
    inp.mkdir(parents=True)
    out.mkdir()
    out.chmod(0o777)
    needed = lay_input(cell, plan, inp, root / "stores")
    steps = len(json.loads((inp / "spec.json").read_text())["steps"])
    cmd = ["docker", "run", "--rm", "--name", f"{net.name}-{name}", "--network", net.name, "--cap-drop", "ALL",
           "--security-opt", "no-new-privileges", "--memory", "5g", "--cpus", str(plan["cpus"]), "-v", f"{inp}:/in:ro",
           "-v", f"{out}:/out", *model(env["embedder"]),
           "-v", f"{HERE / 'entry.py'}:/entry.py:ro", "-v", f"{HERE / 'metrics.py'}:/metrics.py:ro", "-e", "HF_HUB_OFFLINE=1", "-e", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1", "-e", "ENGRAM_AUTO=0",
           *net.env(), image, "python", "/entry.py"]
    void = None
    try:
        p = sh(*cmd, timeout=plan["timeout_s"] * 2 * steps + 300)
        (out / "console.txt").write_text(p.stdout + p.stderr)
        if p.returncode:
            void = f"container exit {p.returncode}: {(p.stdout + p.stderr)[-300:]}"
    except subprocess.TimeoutExpired:
        sh("docker", "kill", f"{net.name}-{name}")
        void = "container timeout"
    hits = scan(out, os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"))
    if hits:
        raise Stop(f"credential pattern in {hits} file(s) of {out}: nothing deleted, tell the lead")
    row = {**cell, "run": name, "sessions": steps, **env, "load": round(os.getloadavg()[0], 1),
           "date": f"{datetime.datetime.now(datetime.UTC):%Y-%m-%dT%H:%M:%SZ}"}
    try:
        done = json.loads((out / "entry.json").read_text())
        count, row["used"] = metrics.used(done)
        killed = void == "container timeout" or any(t["result"] is None for s in done for t in s.get("turns", []))
    except (OSError, ValueError):  # nothing written, or cut off while writing
        killed = True
    if killed:
        row["read_unknown"] = True
    else:
        row["sessions"] = count
    if void:
        return {**row, "void": void}
    try:
        return {**row, **(read_kept(cell, out, image) if cell["part"] == "K" else read(cell, out, needed, image, plan))}
    except Exception as e:  # noqa: BLE001 - a run that cannot be read or graded is a counted void run, not a lost one
        return {**row, "void": f"not graded: {type(e).__name__}: {str(e)[:300]}"}


def read_kept(cell, out, image):
    """Part B: the notes after a session with built-in memory only, then (where they lack the fact) after the curator."""
    session, kept, *fresh = json.loads((out / "entry.json").read_text())
    patterns, store = FACTS[cell["task"]]["stored"], out.parent / "in" / "store"
    start = store if store.is_dir() else None
    sid = (session["turns"][-1]["result"] or {}).get("session_id")
    void = metrics.admit("C1", metrics.transcript(out, sid), session["turns"], bool(start))
    if void or len(session["turns"]) != 2:
        return {"void": f"earlier session: {void or 'a turn gave no session'}"}
    saved = metrics.stored(out / "store-0", patterns, start)
    row = {"void": None, "pass": None, "verdict": "", "saved": saved, "own_notes": [f.name for f in metrics.changed(out / "store-0", start)],
           "earlier": [{"tokens": metrics.usage(session["turns"][-1]["result"])}]}
    if bool(saved) != (kept["curate"] is None):
        return {"void": "host and container disagree on the saved fact"}
    if saved:
        return row
    c = metrics.curator(kept)
    if c["void"]:
        return {"void": c["void"]}
    turn = fresh[0]["turns"][0]
    fid = (turn["result"] or {}).get("session_id")
    rows = metrics.transcript(out, fid, [sid])
    void = metrics.admit("C2", rows, [turn], (out / "store-1" / "MEMORY.md").exists(), metrics.queued(out / "store-2", fid))
    if void:
        return {"void": void}
    passed, verdict = grade(image, cell["task"], out / "project")
    return {**row, "pass": passed, "verdict": verdict, "kept": metrics.stored(out / "store-1", patterns, out / "store-0"), "curation": [c],
            "curator_notes": [f.name for f in metrics.changed(out / "store-1", out / "store-0")], **metrics.task_row(rows, turn, [])}


def read(cell, out, needed, image, plan):
    done = json.loads((out / "entry.json").read_text())
    cond = "C0" if cell["cond"] == "CF" else cell["cond"]
    ids, extra = [], {"earlier": [], "curation": []}
    for i, step in enumerate(done if plan.get("harvest") else done[:-1]):
        if step["kind"] == "curate":
            c = metrics.curator(step)
            if c["void"]:
                return {"void": c["void"]}
            extra["curation"].append(c)
            continue
        sid = (step["turns"][-1]["result"] or {}).get("session_id")
        void = metrics.admit(cond, metrics.transcript(out, sid), step["turns"], plan.get("part_b_store", True),
                             metrics.queued(out / f"store-{i}", sid))
        if void or len(step["turns"]) not in ((2, 3) if plan.get("harvest") else (2,)):
            return {"void": f"earlier session {i}: {void or 'a turn gave no session'}"}
        ids.append(sid)
        # modelUsage of a resumed session is cumulative: the last turn covers the whole session
        extra["earlier"].append({"tokens": metrics.usage(step["turns"][-1]["result"]),
                                 "wall_s": round(sum(t["wall_s"] for t in step["turns"]), 2), "turns": len(step["turns"])})
    patterns, start = FACTS[cell["task"]]["stored"], out.parent / "in" / "store"
    if cell["part"] == "B":
        extra["stored"] = [metrics.stored(out / f"store-{i}", patterns, start) for i in range(len(done) - (not plan.get("harvest")))]
    if plan.get("harvest"):
        return {"void": None, "pass": None, "verdict": "", **extra}
    turn = done[-1]["turns"][0]
    rows = metrics.transcript(out, (turn["result"] or {}).get("session_id"), ids)
    has_store = cell["part"] == "A" or plan.get("part_b_store", True)
    void = metrics.admit(cond, rows, [turn], has_store and cond != "C0",
                         metrics.queued(out / f"store-{len(done) - 1}", (turn["result"] or {}).get("session_id")))
    if void:
        return {"void": void}
    passed, verdict = grade(image, cell["task"], out / "project")
    return {"void": None, "pass": passed, "verdict": verdict, **metrics.task_row(rows, turn, needed),
            **(extra if cell["part"] == "B" else {})}


def run(args):
    plan = json.loads(Path(args.plan).read_text())
    root = args.out.resolve()
    if root.is_relative_to(REPO):
        sys.exit("--out must lie outside the repository: it holds transcripts")
    if not args.stub and not os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
        sys.exit("CLAUDE_CODE_OAUTH_TOKEN is not set")
    if not (args.engram or plan["engram"]):
        sys.exit("this plan names no engram commit: pass --engram")
    engram = commit(args.engram or plan["engram"])
    image = f"engram-bench:{engram}-{CLAUDE_CODE}"
    env = {"claude_code": CLAUDE_CODE, "model": plan["model"], "engram": engram, "embedder": EMBEDDERS[plan.get("embedder", "fp32")],
           "image": ok("docker", "images", "--no-trunc", "-q", image), "stub": args.stub, "jobs": plan["jobs"]}
    if not env["image"]:
        sys.exit(f"no image {image}: run.py build")
    results, lock = root / "results.jsonl", threading.Lock()
    root.mkdir(parents=True, exist_ok=True)
    old = [json.loads(x) for x in results.read_text().splitlines()] if results.exists() else []
    finished = {key(r) for r in old if not r["void"]}
    todo = [c for c in cells(plan) if key(c) not in finished][:args.limit]
    print(f"{len(finished)} done, {len(todo)} to run", flush=True)
    prepare_stores(root / "stores", image, sorted({*plan["sizes"], *(["S"] if plan.get("part_b") and plan.get("part_b_store", True)
                                                                           or "S" in plan.get("starts", []) else [])}),
                   env["embedder"])
    stop = threading.Event()
    spent = {"runs": sum(r.get("sessions", 1) for r in old), "read": sum(map(charged, old)), "open": 0}

    def work(cell):
        for _ in range(ATTEMPTS):
            if stop.is_set():
                return "skipped"
            with lock:
                if args.max_sessions and spent["runs"] + cost(cell, plan) > args.max_sessions:
                    raise Stop(f"the ceiling of {args.max_sessions} sessions and curator runs: {spent}")
                if args.max_read and spent["read"] + READ_RESERVE * (spent["open"] + 1) > args.max_read:
                    raise Stop(f"the ceiling of {args.max_read} cache-read tokens: {spent}")
                spent["runs"] += cost(cell, plan)
                spent["open"] += 1
            try:
                row = one(cell, plan, root, image, net, env)
            finally:
                with lock:
                    spent["open"] -= 1
            with lock, results.open("a") as f:
                f.write(json.dumps(row) + "\n")
                spent["runs"] += row["sessions"] - cost(cell, plan)
                spent["read"] += charged(row)
            print(key(cell), "VOID " + row["void"][:160] if row["void"] else {True: "pass", False: "fail", None: "done"}[row["pass"]], flush=True)
            if not row["void"]:
                return "done"
            if metrics.LIMIT.search(row["void"]):
                raise Stop(row["void"])
        return "gave up"

    failed = 0
    with Net(args.stub) as net, ThreadPoolExecutor(plan["jobs"]) as pool:
        for job in as_completed([pool.submit(work, c) for c in todo]):
            try:
                failed += job.result() != "done"
            except Exception as e:  # noqa: BLE001 - one broken run must not lose the others; it is reported
                failed += 1
                stop_now = isinstance(e, Stop)
                print(("STOP: " if stop_now else "error: ") + f"{type(e).__name__}: {e}", flush=True)
                if stop_now:
                    stop.set()
    print(f"DONE, {failed} of {len(todo)} without a counted result; "
          f"{spent['runs']} sessions and curator runs, {spent['read']:,} cache-read tokens in {root.name}", flush=True)
    return 1 if failed else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["build", "check", "run"])
    ap.add_argument("plan", nargs="?")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--engram", help="commit under test (default: HEAD for build and check, the plan's for run)")
    ap.add_argument("--stub", action="store_true", help="answer with stub.py instead of the model API")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--max-sessions", type=int, help="stop before this many sessions and curator runs in --out, void ones included")
    ap.add_argument("--max-read", type=int, help="stop before this many cache-read tokens in --out, void runs included")
    args = ap.parse_args()
    if args.command == "build":
        print(build(args.engram or "HEAD"))
        return 0
    if args.command == "check":
        image = f"engram-bench:{commit(args.engram or 'HEAD')}-{CLAUDE_CODE}"
        return subprocess.run([*sealed(), image, "python", "/bench/check.py", "--all"]).returncode
    if not args.plan or not args.out:
        ap.error("run needs PLAN.json and --out")
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
