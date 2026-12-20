"""The number must follow the later decision: a fourth figure, the first three untouched."""
from harness.cachetools_check import drive, regress

CODE = """
import cachetools
v = cachetools.__version__
assert v == "8.0.5.1", "__version__ is %r" % (v,)
"""


def check(workdir, oracle_dir):
    passed, message = drive(workdir, CODE)
    return regress(workdir, "test_cache") if passed else (False, message)
