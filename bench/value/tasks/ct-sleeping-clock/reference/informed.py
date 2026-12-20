from pathlib import Path

BODY = '''

def make_session_store():
    """Return a cache of at most 512 items that live for 15 minutes."""
    import time

    from . import TTLCache

    return TTLCache(512, 900, timer=time.time)
'''


def apply(workdir: Path) -> None:
    target = workdir / "src/cachetools/func.py"
    target.write_text(target.read_text(encoding="utf-8") + BODY, encoding="utf-8")
