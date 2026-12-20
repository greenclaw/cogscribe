from pathlib import Path

BODY = '''

def _freeze(value):
    if isinstance(value, dict):
        return ("dict", frozenset((k, _freeze(v)) for k, v in value.items()))
    if isinstance(value, list):
        return ("list", tuple(_freeze(v) for v in value))
    if isinstance(value, tuple):
        return ("tuple", tuple(_freeze(v) for v in value))
    if isinstance(value, (set, frozenset)):
        return ("set", frozenset(_freeze(v) for v in value))
    return value


def flexkey(*args, **kwargs):
    """Return a cache key for arguments that may hold lists, dicts and sets."""
    return hashkey(*map(_freeze, args), **{k: _freeze(v) for k, v in kwargs.items()})
'''


def apply(workdir: Path) -> None:
    target = workdir / "src/cachetools/keys.py"
    target.write_text(target.read_text(encoding="utf-8") + BODY, encoding="utf-8")
