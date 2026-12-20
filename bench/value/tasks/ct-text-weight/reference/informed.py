from pathlib import Path

BODY = '''

def text_size(value):
    """Size of a string: its UTF-8 bytes plus 64 for bookkeeping."""
    return len(value.encode("utf-8")) + 64


__all__ += ("text_size",)
'''


def apply(workdir: Path) -> None:
    target = workdir / "src/cachetools/__init__.py"
    target.write_text(target.read_text(encoding="utf-8") + BODY, encoding="utf-8")
