from pathlib import Path

BODY = '''

class HotDropCache(Cache):
    """Cache that evicts the most recently used item first."""

    def __init__(self, maxsize, getsizeof=None):
        Cache.__init__(self, maxsize, getsizeof)
        self.__order = collections.OrderedDict()

    def __getitem__(self, key, cache_getitem=Cache.__getitem__):
        value = cache_getitem(self, key)
        if key in self:
            self.__order.move_to_end(key)
        return value

    def __setitem__(self, key, value, cache_setitem=Cache.__setitem__):
        cache_setitem(self, key, value)
        self.__order[key] = None
        self.__order.move_to_end(key)

    def __delitem__(self, key, cache_delitem=Cache.__delitem__):
        cache_delitem(self, key)
        del self.__order[key]

    def popitem(self):
        """Remove and return the most recently used pair."""
        if not self.__order:
            raise KeyError("%s is empty" % type(self).__name__)
        key = next(reversed(self.__order))
        return key, self.pop(key)


__all__ += ("HotDropCache",)
'''


def apply(workdir: Path) -> None:
    target = workdir / "src/cachetools/__init__.py"
    target.write_text(target.read_text(encoding="utf-8") + BODY, encoding="utf-8")
