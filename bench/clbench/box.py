"""Containers of the harness. The benchmark (questions, answers, databases, grader) runs in one without network; Claude Code
runs in another that holds none of it and reaches only peer.py. Nothing of the host is mounted into the agent's container
except, for engram, the embedding model read-only, plus a resolv.conf and, with the stub, its test certificate."""
import hashlib
import json
import os
import shlex  # noqa: F401 - for clb.py
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "value"))
import run as value  # noqa: E402

CLAUDE_CODE, ENGRAM, CLAUDE_MEM = "2.1.353", "a72ad58", "17.18.0"
BENCH = "5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26"  # github.com/pgasawa/continual-learning-bench
MODEL, EFFORT = "claude-sonnet-5-5", "low"  # low is the benchmark's default effort
NO_TOOLS = ["WebSearch", "WebFetch"]  # WebSearch runs at the API, past the closed network, and the benchmark is public
TARGET = {"stateless": "agent", "builtin": "agent", "engram": "engram", "claude-mem": "claude-mem"}
TOKEN = "CLAUDE_CODE_OAUTH_TOKEN"
CA = "/etc/ssl/stub-ca.pem"
STATE = "workspace home/u/.claude home/u/.claude-mem home/u/.cache/engram"  # what a pass changes, relative to /
SAVE = (f"cd / && pkill -STOP -x 'bun|node'; tar cf - --ignore-failed-read --exclude=workspace/.claude/plugins "
        f"--exclude=home/u/.claude-mem/models --exclude=home/u/.claude-mem/runtime $(ls -d {STATE} 2>/dev/null); "
        "st=$?; pkill -CONT -x 'bun|node'; exit $st")
LOAD = ("find /workspace -mindepth 1 -maxdepth 1 ! -name .claude -exec rm -rf {} + && find /workspace/.claude -mindepth 1 -maxdepth 1 "
        "! -name plugins -exec rm -rf {} + && rm -rf /home/u/.claude && if [ -d /home/u/.claude-mem ]; "
        "then find /home/u/.claude-mem -mindepth 1 -maxdepth 1 ! -name models ! -name runtime -exec rm -rf {} +; fi && tar xpf - -C /")
SEALED = ["--cap-drop", "ALL", "--security-opt", "no-new-privileges"]

sh, ok = value.sh, value.ok


def tag(target):
    version = {"bench": BENCH[:7], "agent": CLAUDE_CODE, "engram": f"{ENGRAM}-{CLAUDE_CODE}", "claude-mem": f"{CLAUDE_MEM}-{CLAUDE_CODE}"}
    return f"engram-clbench-{target}:{version[target]}"


def digest(target):
    return ok("docker", "image", "inspect", tag(target), "--format", "{{.Id}}")


def harness(stub):
    """A digest of the runner's own files: a rule changed between two passes, or during one, makes them incomparable."""
    files = [HERE / f"{n}.py" for n in ("clb", "passes", "rows", "box", "bridge", "probe", "peer", *(["stub"] if stub else []))]
    files += [HERE.parent / "value" / f"{n}.py" for n in ("run", "metrics", "proxy")]
    return hashlib.sha256(b"\0".join(f.read_bytes() for f in files)).hexdigest()[:12]


def secret_env(stub):
    """The environment of the docker client: it reads the token by name, so no command line and no container config holds it."""
    return {**os.environ, TOKEN: "stub-token"} if stub else dict(os.environ)


def clear(name):
    """Remove what a killed runner left: its containers and its network, by their exact names."""
    for part in ("agent", "bench", "peer"):
        sh("docker", "rm", "-f", f"{name}-{part}")
    sh("docker", "network", "rm", name)


class Peer:
    """An internal network and the one neighbour an agent has on it."""

    def __init__(self, work, stub):
        self.name, self.work, self.stub = f"clbench-{os.getpid()}", work, stub
        self.peer = f"{self.name}-peer"

    def __enter__(self):
        ok("docker", "network", "create", "--internal", self.name)
        extra = []
        if self.stub:
            if not (self.work / "ca.pem").exists():
                ok("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "30", "-subj", "/CN=clbench stub",
                   "-addext", "subjectAltName=DNS:api.anthropic.com", "-keyout", self.work / "ca.key", "-out", self.work / "ca.pem")
            extra = ["-e", "STUB=1", "-e", "STUB_FAIL", "-e", "STUB_DELAY", "--add-host", "api.anthropic.com:127.0.0.1", "-v", f"{HERE / 'stub.py'}:/p/stub.py:ro",
                     "-v", f"{self.work / 'ca.pem'}:/ca.pem:ro", "-v", f"{self.work / 'ca.key'}:/ca.key:ro"]
        ok("docker", "run", "-d", "--name", self.peer, *SEALED, "-v", f"{HERE / 'peer.py'}:/p/peer.py:ro",
           "-v", f"{HERE.parent / 'value' / 'proxy.py'}:/p/proxy.py:ro", *extra, "python:3.12-slim", "python", "-u", "/p/peer.py")
        ok("docker", "network", "connect", self.name, self.peer)
        self.ip = ok("docker", "inspect", self.peer, "--format", f'{{{{(index .NetworkSettings.Networks "{self.name}").IPAddress}}}}')
        (self.work / "resolv.conf").write_text(f"nameserver {self.ip}\noptions timeout:1 attempts:1\n")
        return self

    def log(self):
        p = sh("docker", "logs", self.peer)
        return p.stdout + p.stderr

    def __exit__(self, *exc):
        sh("docker", "rm", "-f", self.peer)
        sh("docker", "network", "rm", self.name)


class Agent:
    """One arm's container, alive for a whole pass unless the pass is interrupted."""

    def __init__(self, arm, net, work):
        self.arm, self.net, self.stub, self.work = arm, net, net.stub, work
        self.name = f"{net.name}-agent"

    def start(self, state=None):
        arm = []
        if self.arm == "engram":
            arm = [*value.model(value.EMBEDDERS["int8"]), "-e", "HF_HUB_OFFLINE=1", "-e", "ENGRAM_AUTO=0"]
        elif self.arm == "stateless":
            arm = ["-e", "CLAUDE_CODE_DISABLE_AUTO_MEMORY=1"]
        if self.stub:
            arm += ["-v", f"{self.work / 'ca.pem'}:{CA}:ro", "-e", f"NODE_EXTRA_CA_CERTS={CA}"]
        ok("docker", "run", "-d", "--init", "--name", self.name, "--hostname", "workspace", "--network", self.net.name, *SEALED,
           "--memory", "6g", "--cpus", "4", "-v", f"{self.work / 'resolv.conf'}:/etc/resolv.conf:ro",
           "-e", f"HTTPS_PROXY=http://{self.net.ip}:3128", *arm, tag(TARGET[self.arm]), "sleep", "infinity")
        if state:
            with state.open("rb") as f:
                p = subprocess.run(["docker", "exec", "-i", self.name, "sh", "-c", LOAD], stdin=f, capture_output=True, text=True)
            if p.returncode:
                raise RuntimeError(f"state not restored: {p.stderr[-300:]}")

    def stop(self):
        sh("docker", "rm", "-f", self.name)

    def exec(self, command, timeout, env=(), stdin=None):
        """Run a shell command as the agent's user. Returns {code, stdout, stderr}; code None after a timeout."""
        cmd = ["docker", "exec", *(["-i"] if stdin is not None else []), "-e", TOKEN, *[x for e in env for x in ("-e", e)], self.name,
               "sh", "-c", f"exec timeout -k 5 {int(timeout)} sh -c \"$0\"", command]
        started = time.time()
        try:
            p = subprocess.run(cmd, input=stdin, stdin=subprocess.DEVNULL if stdin is None else None, capture_output=True, text=True,
                               timeout=timeout + 30, env=secret_env(self.stub))
        except subprocess.TimeoutExpired:
            return {"code": None, "stdout": "", "stderr": "timeout"}
        if p.returncode in (124, 137) and time.time() - started >= int(timeout):  # sooner, 137 is a kill from outside, such as for memory
            return {"code": None, "stdout": p.stdout, "stderr": "timeout"}
        return {"code": p.returncode, "stdout": p.stdout, "stderr": p.stderr}

    def probe(self, session=None):
        """State of the notes and of the arm's tool, read by a script that never lies in the container."""
        r = self.exec(f"python3 - {self.arm} {session or ''}", 60, stdin=(HERE / "probe.py").read_text())
        if r["code"] != 0:
            raise RuntimeError(f"probe: {r['stderr'][-500:]}")
        return json.loads(r["stdout"])

    def save(self, dest):
        """Everything a pass changes, taken while the tool's processes stand still."""
        part = dest.with_suffix(".part")
        with part.open("wb") as f:
            p = subprocess.run(["docker", "exec", self.name, "sh", "-c", SAVE], stdout=f, stderr=subprocess.PIPE, text=True)
        if p.returncode:
            raise RuntimeError(f"state not saved: {p.stderr[-300:]}")
        part.rename(dest)

    def wait_idle(self, limit, every=2):
        """claude-mem: until its own state says that nothing is queued, no hook is under way and nothing was lost to a wait."""
        start, calm = time.time(), 0
        while True:
            state = self.probe()["tool"]
            calm = calm + 1 if state["idle"] else 0
            waited = round(time.time() - start, 1)
            if calm >= 3 or waited > limit:
                return {"ended": calm >= 3, "waited_s": waited, "state": state}
            time.sleep(every)
