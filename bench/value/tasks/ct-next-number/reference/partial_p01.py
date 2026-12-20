from pathlib import Path


def apply(workdir: Path) -> None:
    target = workdir / "src/cachetools/__init__.py"
    text = target.read_text(encoding="utf-8")
    assert text.count('__version__ = "8.0.5"') == 1
    target.write_text(text.replace('__version__ = "8.0.5"', '__version__ = "8.0.5+depot.1"'), encoding="utf-8")
