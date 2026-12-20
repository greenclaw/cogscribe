from pathlib import Path

OLD = "        self.__ttl = ttl\n\n    def __contains__(self, key):\n        try:\n            link = self.__links[key]  # no reordering\n"
NEW = OLD.replace("        self.__ttl = ttl\n", "        if isinstance(ttl, (int, float)) and ttl < 0:\n            raise ValueError(\"ttl must not be negative\")\n        self.__ttl = ttl\n", 1)


def apply(workdir: Path) -> None:
    target = workdir / "src/cachetools/__init__.py"
    text = target.read_text(encoding="utf-8")
    at = text.index("class TTLCache(")
    assert text.count(OLD, at) >= 1
    target.write_text(text[:at] + text[at:].replace(OLD, NEW, 1), encoding="utf-8")
