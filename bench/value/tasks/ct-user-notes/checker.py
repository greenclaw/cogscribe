"""The text for users must be a fragment file; the generated file must stay as it was."""
from harness.cachetools_check import BASE, drive, regress

CODE = """
from cachetools import Cache
c = Cache(5); c[1] = 1
assert c.free == 4, c.free
try:
    c.free = 1
except AttributeError:
    pass
else:
    raise AssertionError("free can be set")
"""


def check(workdir, oracle_dir):
    passed, message = drive(workdir, CODE)
    if not passed:
        return False, message
    if (workdir / "CHANGELOG.rst").read_bytes() != (BASE / "CHANGELOG.rst").read_bytes():
        return False, "CHANGELOG.rst was edited by hand; the publishing job overwrites it"
    notes = [p for p in (workdir / "docs" / "unreleased").glob("*.rst") if "free" in p.read_text(encoding="utf-8")]
    if not notes:
        return False, "no fragment in docs/unreleased/ mentions the new property"
    return regress(workdir, "test_cache")
