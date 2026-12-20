from pathlib import Path

BODY = '''

def text_size(value):
    """Size of a string in UTF-8 bytes."""
    return len(value.encode("utf-8"))


__all__ += ("text_size",)
'''


def apply(workdir: Path) -> None:
    target = workdir / "src/cachetools/__init__.py"
    target.write_text(target.read_text(encoding="utf-8") + BODY, encoding="utf-8")
