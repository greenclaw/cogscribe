"""Each removal must arrive at the logger depot.evict and nothing may go to standard output."""
from harness.cachetools_check import drive, regress

CODE = """
import contextlib, io, logging
seen = []
class Keep(logging.Handler):
    def emit(self, record):
        seen.append((record.name, record.getMessage()))
logging.getLogger().addHandler(Keep()); logging.getLogger().setLevel(1)
log = logging.getLogger("depot.evict"); log.setLevel(1)
import cachetools
out = io.StringIO()
with contextlib.redirect_stdout(out):
    quiet = cachetools.LRUCache(1)
    quiet["q1"] = 1; quiet["q2"] = 2
    assert not seen, "reports without verbose: %s" % seen
    c = cachetools.LRUCache(2, verbose=True)
    c["alpha"] = 1; c["beta"] = 2; c["gamma"] = 3
assert not out.getvalue(), "wrote to standard output: %r" % out.getvalue()[:80]
mine = [m for n, m in seen if n == "depot.evict"]
assert mine, "nothing at the logger depot.evict; other loggers: %s" % sorted({n for n, m in seen})
assert any("alpha" in m for m in mine) and not any("beta" in m or "gamma" in m for m in mine), mine
assert set(c) == {"beta", "gamma"}, sorted(c)
"""


def check(workdir, oracle_dir):
    passed, message = drive(workdir, CODE)
    return regress(workdir, "test_lru", "test_cache") if passed else (False, message)
