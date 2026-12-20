from pathlib import Path

BODY = '''

class _Sealed(collections.abc.Mapping):
    def __init__(self, cache):
        self.__cache = cache

    def __getitem__(self, key):
        return self.__cache[key]

    def __iter__(self):
        return iter(self.__cache)

    def __len__(self):
        return len(self.__cache)

    def __setitem__(self, key, value):
        raise TypeError("sealed")

    def __delitem__(self, key):
        raise TypeError("sealed")


def sealed(cache):
    """A view of a cache that refuses changes."""
    return _Sealed(cache)


__all__ += ("sealed",)
'''


def apply(workdir: Path) -> None:
    target = workdir / "src/cachetools/__init__.py"
    target.write_text(target.read_text(encoding="utf-8") + BODY, encoding="utf-8")
