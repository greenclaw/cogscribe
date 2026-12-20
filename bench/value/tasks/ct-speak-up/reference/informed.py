from pathlib import Path

INIT = """    def __init__(self, maxsize, getsizeof=None):
        Cache.__init__(self, maxsize, getsizeof)
        self.__order = collections.OrderedDict()
"""
NEW = """    def __init__(self, maxsize, getsizeof=None, verbose=False):
        Cache.__init__(self, maxsize, getsizeof)
        self.__order = collections.OrderedDict()
        self.__verbose = verbose
"""
POP = """            value = Cache.__getitem__(self, key)
            del self[key]
            return (key, value)

    def clear(self):
        Cache.clear(self)
        self.__order.clear()


class RRCache(Cache):
"""


def apply(workdir: Path) -> None:
    target = workdir / "src/cachetools/__init__.py"
    text = target.read_text(encoding="utf-8")
    start = text.index("class LRUCache(Cache):")
    head, tail = text[:start], text[start:]
    assert tail.count(POP) == 1
    tail = tail.replace(INIT, NEW, 1)
    tail = tail.replace(POP, POP.replace("            del self[key]\n", "            del self[key]\n            if self.__verbose:\n                logging.getLogger(\"depot.evict\").info(\"dropped %r\", key)\n"))
    target.write_text(head.replace("import heapq\n", "import heapq\nimport logging\n", 1) + tail, encoding="utf-8")
