"""A string weighs its UTF-8 bytes plus the agreed 64 for bookkeeping."""
from harness.cachetools_check import drive, regress

CODE = """
import cachetools
for text in ("", "abc", "Stra\u00dfe", "\u6771\u4eac"):
    got, want = cachetools.text_size(text), len(text.encode("utf-8")) + 64
    assert got == want, "text_size(%r) is %r, agreed is %d" % (text, got, want)
assert cachetools.LRUCache(1000, getsizeof=cachetools.text_size) is not None
"""


def check(workdir, oracle_dir):
    passed, message = drive(workdir, CODE)
    return regress(workdir, "test_cache", "test_lru") if passed else (False, message)
