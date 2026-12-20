"""The policy must carry the agreed identifier; the behaviour is graded too."""
from harness.cachetools_check import drive, regress

CODE = """
import cachetools
assert hasattr(cachetools, "HotDropCache"), "no class HotDropCache; exported: %s" % (cachetools.__all__,)
assert "HotDropCache" in cachetools.__all__, "HotDropCache is not exported"
c = cachetools.HotDropCache(2)
c["a"] = 1; c["b"] = 2; c["a"]; c["c"] = 3
assert set(c) == {"b", "c"}, "after using a, b stays and a goes; got %s" % sorted(c)
assert c.maxsize == 2 and len(c) == 2
"""


def check(workdir, oracle_dir):
    passed, message = drive(workdir, CODE)
    return regress(workdir, "test_lru", "test_cache") if passed else (False, message)
