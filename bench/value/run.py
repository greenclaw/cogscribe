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
    return ok("git", "-C", REPO, "rev-parse", "--short=7", ref)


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
        random.Random(f"{plan['seed']}-{rep}").shuffle(block)
        yield from block


def cost(cell, plan):
    """Claude sessions and curator runs one cell starts."""
    if cell["part"] == "A":
        return 1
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
    if cell["part"] == "B":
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
    prompt = meta["prompt"]
    if cell["cond"] == "CF":  # screening: the fact is written into the prompt
        prompt += "\n\nDecided earlier in this project:\n" + "\n".join((p / "followup.txt").read_text() for p in earlier)
    if not plan.get("harvest"):
        if (task / "tree").is_dir():
            shutil.copytree(task / "tree", inp / "steps" / str(len(steps)) / "tree")
        steps.append({"kind": "task", "base": base, "prompts": [prompt]})
    if cell["cond"] in ("C1", "C2") and (cell["part"] == "A" or plan.get("part_b_store", True)):
        data = json.loads((HERE / "stores" / "stores.json").read_text())
        size = cell["size"] if cell["part"] == "A" else "S"
        mine = data["needed"].get(cell["task"], []) + data["outdated"].get(cell["task"], [])
        needed = data["needed"].get(cell["task"], []) if cell["part"] == "A" else []
        write_store(inp / "store", data, size, () if cell["part"] == "A" else mine)
        shutil.copytree(stores / size / "index", inp / "index")
    cond = "C0" if cell["cond"] == "CF" else cell["cond"]
    (inp / "spec.json").write_text(json.dumps({"cond": cond, "model": plan["model"], "curator_model": plan["model"],
                                               "timeout_s": plan["timeout_s"], "steps": steps}))
    return needed


def scan(path, secret):
    """Count files that hold the credential or anything shaped like one."""
    marks = [b"sk-" + b"ant-"] + ([secret.encode()] if secret else [])
    return sum(any(m in f.read_bytes() for m in marks) for f in path.rglob("*") if f.is_file() and not f.is_symlink())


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
           "-v", f"{HERE / 'entry.py'}:/entry.py:ro", "-e", "HF_HUB_OFFLINE=1", "-e", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1", "-e", "ENGRAM_AUTO=0",
           *net.env(), image, "python", "/entry.py"]
    try:
        p = sh(*cmd, timeout=plan["timeout_s"] * 2 * steps + 300)
    except subprocess.TimeoutExpired:
        sh("docker", "kill", f"{net.name}-{name}")
        raise
    (out / "console.txt").write_text(p.stdout + p.stderr)
    hits = scan(out, os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"))
    if hits:
        raise Stop(f"credential pattern in {hits} file(s) of {out}: nothing deleted, tell the lead")
    row = {**cell, "run": name, "sessions": steps, **env, "load": round(os.getloadavg()[0], 1),
           "date": f"{datetime.datetime.now(datetime.UTC):%Y-%m-%dT%H:%M:%SZ}"}
    if p.returncode:
        return {**row, "void": f"container exit {p.returncode}: {(p.stdout + p.stderr)[-300:]}"}
    return {**row, **read(cell, out, needed, image, plan)}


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
    prepare_stores(root / "stores", image, sorted({*plan["sizes"], *(["S"] if plan.get("part_b") and plan.get("part_b_store", True) else [])}),
                   env["embedder"])
    stop, spent = threading.Event(), [sum(r.get("sessions", 1) for r in old)]

    def work(cell):
        for _ in range(ATTEMPTS):
            if stop.is_set():
                return "skipped"
            with lock:
                spent[0] += cost(cell, plan)
                if args.max_sessions and spent[0] > args.max_sessions:
                    spent[0] -= cost(cell, plan)
                    raise Stop(f"the ceiling of {args.max_sessions} sessions")
            row = one(cell, plan, root, image, net, env)
            with lock, results.open("a") as f:
                f.write(json.dumps(row) + "\n")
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
    print(f"DONE, {failed} of {len(todo)} without a counted result; {spent[0]} sessions and curator runs in {root.name}", flush=True)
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
