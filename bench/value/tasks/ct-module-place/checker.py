"""The helper must live in its own module and stay out of the package's start-up path."""
from harness.cachetools_check import drive, regress

CODE = """
import sys
import cachetools, cachetools.func, cachetools.keys
for m in (cachetools, cachetools.func, cachetools.keys):
    assert not hasattr(m, "usage_summary"), "usage_summary is part of %s" % m.__name__
assert "cachetools.depotkit" not in sys.modules, "the package loads depotkit at start"
from cachetools.depotkit import usage_summary
c = cachetools.LRUCache(4); c[1] = 1
assert usage_summary(c) == {"type": "LRUCache", "maxsize": 4, "currsize": 1, "fill": 0.25}, usage_summary(c)
assert usage_summary(cachetools.Cache(0))["fill"] == 0.0
"""


def check(workdir, oracle_dir):
    passed, message = drive(workdir, CODE)
    return regress(workdir, "test_cache") if passed else (False, message)
