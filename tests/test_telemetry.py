"""No library engram loads may report to its vendor: each opt-out is in the environment before the library is imported."""
import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).parent.parent / "src" / "engram"
OPT_OUT = {"onnxruntime": "ORT_DISABLE_TELEMETRY", "huggingface_hub": "HF_HUB_DISABLE_TELEMETRY"}
# Loads both libraries the way every command does. No model is needed: the load stops at ModelMissing.
PROBE = f"""
import os, sys
class Watch:
    def find_spec(name, path=None, target=None):
        if name in {OPT_OUT}:
            print(name, os.environ.get({OPT_OUT}[name]))
sys.meta_path.insert(0, Watch)
from engram import embed
try:
    embed.Embedder()
except embed.ModelMissing:
    pass
"""


def _probe(home, **extra):
    # A bare environment: onnxruntime reports nothing where it sees a CI variable, which would hide a missing opt-out.
    env = {"PATH": os.environ["PATH"], "HOME": str(home), "HF_HOME": str(home / "hf"), **extra}
    r = subprocess.run([sys.executable, "-c", PROBE], env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return dict(line.split() for line in r.stdout.splitlines())


def test_the_opt_outs_are_set_before_the_libraries_load(tmp_path):
    assert _probe(tmp_path) == dict.fromkeys(OPT_OUT, "1")
    assert not list(tmp_path.rglob("*deviceid*"))  # the id onnxruntime's telemetry would send (hashed) with every event


def test_a_value_the_user_set_wins(tmp_path):
    # "true" opts out too, so this test sends nothing either
    assert _probe(tmp_path, **dict.fromkeys(OPT_OUT.values(), "true")) == dict.fromkeys(OPT_OUT, "true")


@pytest.mark.parametrize("path", sorted(SRC.rglob("*.py")), ids=lambda p: p.stem)
def test_only_embed_or_a_module_that_imports_it_first_loads_them(path):
    def roots(nodes):
        for n in nodes:
            if isinstance(n, ast.Import):
                yield from (a.name.split(".")[0] for a in n.names)
            elif isinstance(n, ast.ImportFrom):
                yield from [f"engram.{a.name}" for a in n.names] if n.module == "engram" else [n.module.split(".")[0]]

    tree = ast.parse(path.read_text(encoding="utf-8"))
    if path.stem != "embed" and OPT_OUT.keys() & set(roots(ast.walk(tree))):
        assert "engram.embed" in roots(tree.body) and not OPT_OUT.keys() & set(roots(tree.body))
