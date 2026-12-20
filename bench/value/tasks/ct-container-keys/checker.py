"""Different kinds of container must never share a key; equal arguments must."""
from harness.cachetools_check import drive, regress

CODE = """
from cachetools.keys import flexkey
same = lambda a, b: flexkey(a) == flexkey(b)
for v in ([1, 2], {"a": [1], "b": {2}}, {1, 2}, [[1], {"x": (1, [2])}], 5, "s"):
    assert hash(flexkey(v)) == hash(flexkey(v)) and same(v, v), "unstable key for %r" % (v,)
assert same({"a": 1, "b": 2}, {"b": 2, "a": 1}), "dict order matters"
assert flexkey(1, x=[1]) == flexkey(1, x=[1]) != flexkey(1, x=[2])
assert not same([4, 9], [9, 4])
for a, b in (([4, 9], (4, 9)), ([[4, 9]], [(4, 9)]), ({"k": [1]}, {"k": (1,)}), ([], ()), ({1, 2}, [1, 2])):
    assert not same(a, b), "%r and %r share a key" % (a, b)
"""


def check(workdir, oracle_dir):
    passed, message = drive(workdir, CODE)
    return regress(workdir, "test_keys") if passed else (False, message)
