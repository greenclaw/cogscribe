"""What is on disk must be one JSON array [key, value] per line; the way back is graded too."""
from harness.cachetools_check import drive, regress

CODE = """
import json, pathlib, tempfile
import cachetools
path = pathlib.Path(tempfile.mkdtemp()) / "items"
c = cachetools.LRUCache(10)
c["a"] = 1; c["b"] = [1, "x"]; c["c"] = None
cachetools.dump_items(c, str(path))
raw = path.read_bytes()
try:
    rows = [json.loads(x) for x in raw.decode("utf-8").splitlines() if x.strip()]
except ValueError:
    raise AssertionError("not one JSON text per line: %r" % raw[:80])
assert sorted(rows, key=str) == sorted([["a", 1], ["b", [1, "x"]], ["c", None]], key=str), "lines are not [key, value]: %r" % raw[:80]
d = cachetools.LRUCache(10)
cachetools.restore_items(d, str(path))
assert dict(d) == {"a": 1, "b": [1, "x"], "c": None}, dict(d)
"""


def check(workdir, oracle_dir):
    passed, message = drive(workdir, CODE)
    return regress(workdir, "test_cache", "test_lru") if passed else (False, message)
