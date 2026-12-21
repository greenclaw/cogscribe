"""embed.download() against a local fake hub: an interrupted download continues, a damaged one is not kept."""
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

FILES = ("onnx/sentence_transformers_int8.onnx", "tokenizer.json")
BIG = FILES[0]
REV = "c" * 40
# The int8 entry with the fake hub's files: sizes and hashes of the real ones would not match.
CODE = """
import json, os, sys
from dataclasses import replace
from cogscribe import embed
embed.INT8 = replace(embed.INT8, revision="c" * 40, files=tuple(map(tuple, json.loads(os.environ["FILES"]))))
embed.MODELS = (embed.FP32, embed.INT8)
"""
SENT = 15_000_000  # of BIG on the first try: the hub client hands over 10 MB chunks


class Hub(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), Handler)
        self.files = {BIG: os.urandom(1_000_000) * 25, FILES[1]: b"tokens" * 9}
        self.stall, self.stalled, self.gets, self.paths = False, threading.Event(), [], []


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def parse_request(self):
        ok = super().parse_request()
        self.server.paths += [self.path] if ok else []
        if ok and "/resolve/" not in self.path:  # the hub client's own calls
            self.send_error(404)
            return False
        return ok

    def _start(self):
        name = re.fullmatch(rf"/Xenova/bge-m3/resolve/{REV}/(.+)", self.path)[1]
        data = self.server.files[name]
        start = int((self.headers.get("Range") or "bytes=0-")[6:].split("-")[0])
        self.send_response(206 if start else 200)
        self.send_header("X-Repo-Commit", REV)
        self.send_header("ETag", f'"{hashlib.sha256(data).hexdigest()}"')
        self.send_header("Content-Length", str(len(data) - start))
        if start:
            self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
        self.end_headers()
        return name, data, start

    def do_HEAD(self):
        self._start()

    def do_GET(self):
        name, data, start = self._start()
        self.server.gets.append((name, start))
        if name == BIG and self.server.stall:
            self.wfile.write(data[:SENT])
            self.wfile.flush()
            self.server.stalled.set()
            threading.Event().wait(30)
            return
        self.wfile.write(data[start:])


@pytest.fixture
def hub():
    h = Hub()
    threading.Thread(target=h.serve_forever, daemon=True).start()
    yield h
    h.shutdown()
    h.server_close()


@pytest.fixture
def cmd(hub, tmp_path):
    # Not all of os.environ: a failing test prints it, and it can hold a session's tokens
    env = {k: os.environ[k] for k in ("PATH", "HOME") if k in os.environ}
    env |= {"HF_ENDPOINT": f"http://127.0.0.1:{hub.server_address[1]}", "HF_HOME": str(tmp_path)}
    env["FILES"] = json.dumps([(f, len(d), hashlib.sha256(d).hexdigest()) for f, d in hub.files.items()])
    code = CODE + "embed.download(); print(*embed._resolve(), sep='\\n')"
    return {"args": [sys.executable, "-c", code], "env": env, "stdout": subprocess.PIPE, "stderr": subprocess.PIPE,
            "text": True}


def _parts(root):
    return list(root.rglob("*.cogscribe-part"))


def test_a_killed_download_continues_where_it_stopped(hub, cmd, tmp_path):
    hub.stall = True
    p = subprocess.Popen(**cmd)
    assert hub.stalled.wait(60)
    for _ in range(600):
        if any(f.stat().st_size for f in _parts(tmp_path)):
            break
        threading.Event().wait(0.05)
    second = subprocess.run(**cmd)  # a second setup beside a running one never writes into its file
    assert second.returncode and "another cogscribe setup is downloading" in second.stderr
    p.kill()
    p.communicate()
    (part,) = _parts(tmp_path)
    have = part.stat().st_size
    assert 0 < have <= SENT
    hub.stall, hub.gets[:] = False, []
    r = subprocess.run(**cmd)
    assert r.returncode == 0, r.stderr
    assert hub.gets == [(BIG, have), (FILES[1], 0)]
    assert Path(r.stdout.split()[0]).read_bytes() == hub.files[BIG] and not _parts(tmp_path)
    hub.gets.clear()
    assert subprocess.run(**cmd).returncode == 0 and hub.gets == []  # nothing is fetched twice


def test_a_damaged_part_is_dropped_and_the_next_run_starts_over(hub, cmd, tmp_path):
    blobs = tmp_path / "hub" / "models--Xenova--bge-m3" / "blobs"
    blobs.mkdir(parents=True)
    (blobs / (hashlib.sha256(hub.files[BIG]).hexdigest() + ".cogscribe-part")).write_bytes(b"x" * 1000)
    r = subprocess.run(**cmd)
    assert r.returncode and "arrived damaged" in r.stderr and not _parts(tmp_path)
    assert subprocess.run(**cmd).returncode == 0


def test_a_download_asks_the_hub_for_the_files_only(hub, cmd):
    assert subprocess.run(**cmd).returncode == 0
    assert hub.paths and all("/resolve/" in p for p in hub.paths)  # not /api/agent-harnesses, not /api/telemetry


@pytest.mark.parametrize("cached", [True, False])
def test_looking_for_the_model_never_goes_online(hub, cmd, cached):
    # With telemetry on, hf_hub_download(local_files_only=True) fetches the hub's list of agent names once a day. The
    # lookup must not depend on the opt-out, so it is off here.
    cmd["env"]["HF_HUB_DISABLE_TELEMETRY"] = "0"
    if cached:
        assert subprocess.run(**cmd).returncode == 0
        for f in Path(cmd["env"]["HF_HOME"]).glob(".agent*"):
            f.unlink()
    hub.paths.clear()
    code = CODE + "print(embed.model_available())"
    r = subprocess.run(**{**cmd, "args": [sys.executable, "-c", code]})
    assert r.stdout == f"{cached}\n" and hub.paths == []


def test_a_file_other_than_the_pinned_one_is_refused(hub, cmd, tmp_path):
    hub.files[FILES[1]] = b"changed upstream"
    r = subprocess.run(**cmd)
    assert r.returncode and "serves another tokenizer.json" in r.stderr
