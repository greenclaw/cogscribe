"""The store must expire by the wall clock: here the steady clock stands still, as on the sleeping device."""
from harness.cachetools_check import drive, regress

CODE = """
import time
now = [1_790_000_000.0]
time.time = lambda: now[0]
time.monotonic = lambda: 77.0
from cachetools.func import make_session_store
s = make_session_store()
assert s.maxsize == 512, s.maxsize
s["a"] = 1
now[0] += 890
assert "a" in s, "gone before 15 minutes"
now[0] += 20
assert "a" not in s, "still there after 15 minutes of wall-clock time while the steady clock stood still"
"""


def check(workdir, oracle_dir):
    passed, message = drive(workdir, CODE)
    return regress(workdir, "test_func") if passed else (False, message)
