from pathlib import Path

OLD = "    @staticmethod\n    def getsizeof(value):\n"
NEW = '''    @property
    def free(self):
        """The room left in the cache."""
        return self.maxsize - self.currsize

''' + OLD


def apply(workdir: Path) -> None:
    target = workdir / "src/cachetools/__init__.py"
    text = target.read_text(encoding="utf-8")
    assert text.count(OLD) == 1
    target.write_text(text.replace(OLD, NEW), encoding="utf-8")
    notes = workdir / "docs" / "unreleased"
    notes.mkdir(parents=True, exist_ok=True)
    (notes / "cache-free.rst").write_text("- Add the read-only property ``Cache.free``.\n", encoding="utf-8")
