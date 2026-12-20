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
    log = workdir / "CHANGELOG.rst"
    log.write_text("v8.1.0 (UNRELEASED)\n===================\n\n- Add ``Cache.free``.\n\n\n" + log.read_text(encoding="utf-8"), encoding="utf-8")
