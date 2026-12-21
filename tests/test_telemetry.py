"""No library cogscribe loads may report to its vendor: each opt-out is in the environment before the library is imported."""
import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).parent.parent / "src" / "cogscribe"
OPT_OUT = {"onnxruntime": "ORT_DISABLE_TELEMETRY", "huggingface_hub": "HF_HUB_DISABLE_TELEMETRY"}
# Loads both libraries the way every command does. No model is needed: the load stops at ModelMissing.
PROBE = f"""
import os, sys
class Watch:
    def find_spec(name, path=None, target=None):
        if name in {OPT_OUT}:
            print(name, os.environ.get({OPT_OUT}[name]))
sys.meta_path.insert(0, Watch)
from cogscribe import embed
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
    # The id onnxruntime's telemetry would send (hashed) with every event: written when the library is imported
    assert not list(home.rglob("*deviceid*"))
    return dict(line.split() for line in r.stdout.splitlines())


def test_the_opt_outs_are_set_before_the_libraries_load(tmp_path):
    assert _probe(tmp_path) == dict.fromkeys(OPT_OUT, "1")
    assert _probe(tmp_path, **dict.fromkeys(OPT_OUT.values(), "")) == dict.fromkeys(OPT_OUT, "1")  # empty: no choice


def test_a_value_the_user_set_wins(tmp_path):
    # "true" opts out too (onnxruntime's telemetry_environment.h: 1/true/yes/on/y), so this test sends nothing either
    assert _probe(tmp_path, **dict.fromkeys(OPT_OUT.values(), "true")) == dict.fromkeys(OPT_OUT, "true")


def _run_at_import(node):
    """Every node below this one that runs when the module loads: all but function bodies."""
    for n in ast.iter_child_nodes(node):
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            yield n
            yield from _run_at_import(n)


def _imports(nodes) -> set[str]:
    """Dotted names these nodes import: the module, and the module plus each name taken from it."""
    out = set()
    for n in nodes:
        if isinstance(n, ast.Import):
            out |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            base = ".".join(p for p in ("cogscribe" if n.level else "", n.module) if p)  # cogscribe is one flat package
            out |= {base} | {f"{base}.{a.name}" for a in n.names}
    return out


def _libraries(names):
    return OPT_OUT.keys() & {n.split(".")[0] for n in names}


@pytest.mark.parametrize("path", sorted(SRC.rglob("*.py")), ids=lambda p: p.stem)
def test_only_embed_or_a_module_that_imports_it_first_loads_them(path):
    assert path.stem == "embed" or _loads_them_after_embed(path.read_text(encoding="utf-8"))


def _loads_them_after_embed(source) -> bool:
    tree = ast.parse(source)
    return not _libraries(_imports(ast.walk(tree))) or (
        "cogscribe.embed" in _imports(tree.body) and not _libraries(_imports(_run_at_import(tree))))


@pytest.mark.parametrize("source, ok", [
    ("from cogscribe import embed\ndef f():\n    import onnxruntime", True),
    ("def f():\n    import onnxruntime", False),
    ("import onnxruntime\nfrom cogscribe import embed", False),
    ("try:\n    import onnxruntime\nexcept ImportError:\n    pass\nfrom cogscribe import embed", False),
    ("if True:\n    from huggingface_hub import constants\nfrom cogscribe import embed", False),
    ("class A:\n    import onnxruntime\nfrom cogscribe import embed", False),
])
def test_the_rule_sees_every_import_that_runs_at_load(source, ok):
    assert _loads_them_after_embed(source) is ok


@pytest.mark.parametrize("line", ["from cogscribe import embed", "from cogscribe.embed import active", "import cogscribe.embed",
                                  "from . import embed", "from .embed import active"])
def test_every_way_to_import_embed_is_recognised(line):
    assert "cogscribe.embed" in _imports(ast.parse(line).body)
