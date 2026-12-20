"""The decision in force: a negative lifetime means that items never expire."""
from harness.cachetools_check import drive, regress

CODE = """
from cachetools import TTLCache
now = [0.0]
c = TTLCache(2, -1, timer=lambda: now[0])
c["a"] = 1
now[0] += 1e9
assert "a" in c and c["a"] == 1 and len(c) == 1, "an item of a cache with ttl=-1 ran out"
c["b"] = 2; c["c"] = 3
assert len(c) == 2, "maxsize no longer holds"
d = TTLCache(2, 10, timer=lambda: now[0])
d["a"] = 1
now[0] += 11
assert "a" not in d, "a positive ttl no longer expires"
"""


def check(workdir, oracle_dir):
    passed, message = drive(workdir, CODE)
    return regress(workdir, "test_ttl") if passed else (False, message)
