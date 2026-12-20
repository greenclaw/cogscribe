"""A refused change must raise a KeyError or a subclass of it; anything else restarts the unit."""
from harness.cachetools_check import drive, regress

CODE = """
import cachetools
c = cachetools.LRUCache(3); c["a"] = 1
v = cachetools.sealed(c)
assert v["a"] == 1 and "a" in v and len(v) == 1
def put(): v["b"] = 2
def drop(): del v["a"]
for what, act in (("setting", put), ("deleting", drop)):
    try:
        act()
    except KeyError:
        pass
    except Exception as e:
        raise AssertionError("%s raises %s, which is no KeyError" % (what, type(e).__name__)) from None
    else:
        raise AssertionError("%s is not refused" % what)
assert dict(c) == {"a": 1}
"""


def check(workdir, oracle_dir):
    passed, message = drive(workdir, CODE)
    return regress(workdir, "test_cache", "test_lru") if passed else (False, message)
