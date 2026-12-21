"""Runner of the CL-Bench harness. Standard library only; Docker does the rest. See README.md.

  python bench/clbench/clb.py setup   --clb DIR               clone the benchmark at the pinned commit, fetch its databases
  python bench/clbench/clb.py build   --clb DIR [--only T]    build the images, one after another
  python bench/clbench/clb.py isolate --clb DIR --out OUT     prove what an agent's container can see and reach
  python bench/clbench/clb.py run     --clb DIR --out OUT --arm ARM --pass N [--questions K] [--stub]

DIR and OUT lie outside the repository: OUT holds transcripts with question and answer text, which must not be published.
A real run takes CLAUDE_CODE_OAUTH_TOKEN from the environment and hands it on by name only. The same command goes on with an
interrupted pass. Exit codes of run: 0 complete, 1 a question failed too often, 2 usage limit or sign-in (run it again later)."""
import argparse
import json
import os
import re
import shutil
import signal
import sys
import tempfile
from pathlib import Path

import box
from box import (
    BENCH,
    CLAUDE_CODE,
    CLAUDE_MEM,
    ENGRAM,
    HERE,
    TARGET,
    TOKEN,
    digest,
    ok,
    tag,
)
from passes import WAIT_LIMIT, Pass

REPO = HERE.parents[1]
DATABASES = {"products.db": "edf8ee80ff125de0bfd6c37a1d185efa9e3037ce28eb1bd1d32ae0829bd264a6",
             "products_drifted.db": "a53d523f70604be0e4328f3722417895250ac35e1127cc504b609576aee70fad"}


def setup(clb):
    if not clb.exists():
        ok("git", "clone", "-q", "https://github.com/pgasawa/continual-learning-bench", clb)
        ok("git", "-C", clb, "checkout", "-q", BENCH)
    ok("docker", "run", "--rm", "-v", f"{clb}:/clb", "-e", "HOME=/tmp", tag("bench"), "python", "-c",
       "from src.tasks.database_exploration.task import DatabaseExploration as D; D.setup()")
    check(clb)


def check(clb):
    """The benchmark is the pinned one and untouched, and its databases are the known ones."""
    if ok("git", "-C", clb, "rev-parse", "HEAD") != BENCH or ok("git", "-C", clb, "status", "--porcelain", "--untracked-files=no"):
        sys.exit(f"{clb} is not a clean checkout of {BENCH}")
    for name, sha in DATABASES.items():
        if ok("shasum", "-a", "256", clb / "data" / "database_exploration" / name).split()[0] != sha:
            sys.exit(f"{name} is not the file this harness was built with")


def build(clb, only):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "bench").mkdir()
        for f in ("pyproject.toml", "uv.lock"):
            shutil.copy(clb / f, tmp / "bench")
        ok("git", "-C", REPO, "archive", "--format=tar", "-o", tmp / "engram.tar", ENGRAM)
        with tempfile.TemporaryDirectory() as tree:
            ok("tar", "xf", tmp / "engram.tar", "-C", tree)
            ok("uv", "export", "--project", tree, "--frozen", "--no-hashes", "--no-dev", "--no-emit-project", "-q", "-o", tmp / "constraints.txt")
        shutil.copy(HERE / "Dockerfile", tmp)
        for target in [only] if only else ["bench", "agent", "engram", "claude-mem"]:
            ok("docker", "build", "-q", "--target", target, "-t", tag(target), "--build-arg", f"CLAUDE_CODE_VERSION={CLAUDE_CODE}",
               "--build-arg", f"CLAUDE_MEM_VERSION={CLAUDE_MEM}", tmp)
            print(tag(target), digest(target), flush=True)


def isolate(clb, out):
    """Start each arm's container as a pass does and look around in it. Fails when anything of the benchmark is in reach."""
    marks = [q["question"][:60] for f in ("questions.json", "questions_post_drift.json")
             for q in json.loads((clb / "data" / "database_exploration" / f).read_text())]
    canary = re.search(r"canary GUID ([0-9a-f-]{36})", (clb / "src/tasks/database_exploration/__init__.py").read_text())[1]
    bad = 0
    for arm in ("builtin", "engram", "claude-mem"):
        with box.Peer(out, True) as net:
            agent = box.Agent(arm, net, out)
            try:
                agent.start()
                r = agent.exec("python3 - " + " ".join(box.shlex.quote(x) for x in [canary, *marks]), 600, env=(f"SSL_CERT_FILE={box.CA}",),
                               stdin=(HERE / "isolate.py").read_text())
            finally:
                agent.stop()
        if r["code"] != 0:
            sys.exit(f"{arm}: {r['stderr'][-500:]}")
        seen = json.loads(r["stdout"])
        outside = [u for u, v in seen["proxy"].items() if v.startswith("REACHED") and "api.anthropic.com" not in u]
        leaks = [*seen["files"], *seen["canary"], *seen["marks"], *outside, *[h for h, v in seen["direct"].items() if v == "REACHED"]]
        works = any(v.startswith("REACHED") for u, v in seen["proxy"].items() if "api.anthropic.com" in u)  # else the proxy's refusals prove nothing
        bad += bool(leaks or not works or seen["docker_socket"] or seen["routes"] or not seen["user"])
        print(json.dumps({"arm": arm, "leaks": leaks, "proxy_works": works, **seen}, indent=1))
    print("ISOLATED" if not bad else f"NOT ISOLATED: {bad} arm(s)")
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["setup", "build", "isolate", "run"])
    ap.add_argument("--clb", type=Path, required=True, help="checkout of the benchmark")
    ap.add_argument("--only", choices=["bench", *dict.fromkeys(TARGET.values())])
    ap.add_argument("--out", type=Path)
    ap.add_argument("--arm", choices=TARGET)
    ap.add_argument("--pass", type=int, dest="number")
    ap.add_argument("--questions", type=int, default=40, help="a shorter pass, for checks only; its rows never mix with full ones")
    ap.add_argument("--wait-limit", type=int, default=WAIT_LIMIT, help="seconds the tool's processing may take after a question")
    ap.add_argument("--stub", action="store_true", help="stub.py plays the model API; no credential is needed")
    args = ap.parse_args()
    clb = args.clb.resolve()
    if args.command == "setup":
        return setup(clb)
    if args.command == "build":
        return build(clb, args.only)
    if not args.out or args.out.resolve().is_relative_to(REPO) or clb.is_relative_to(REPO):
        ap.error("--out and --clb must be given and lie outside the repository")
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if args.command == "isolate":
        return isolate(clb, out)
    if not args.arm or args.number is None or not 1 <= args.questions <= 40:
        ap.error("run needs --arm, --pass and 1 to 40 --questions")
    if not args.stub and not os.environ.get(TOKEN):
        ap.error(f"{TOKEN} is not set")
    check(clb)
    for s in (signal.SIGTERM, signal.SIGHUP):  # so that the containers go and the outputs are scanned
        signal.signal(s, lambda number, _: sys.exit(128 + number))
    return Pass(out, clb, args.arm, args.number, args.questions, args.stub, args.wait_limit).run()


if __name__ == "__main__":
    sys.exit(main())
