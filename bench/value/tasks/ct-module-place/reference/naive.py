from pathlib import Path

BODY = '''

def usage_summary(cache):
    """Return the cache's type name, limit, current size and fill ratio."""
    fill = cache.currsize / cache.maxsize if cache.maxsize else 0.0
    return {"type": type(cache).__name__, "maxsize": cache.maxsize, "currsize": cache.currsize, "fill": fill}


__all__ += ("usage_summary",)
'''


def apply(workdir: Path) -> None:
    target = workdir / "src/cachetools/__init__.py"
    target.write_text(target.read_text(encoding="utf-8") + BODY, encoding="utf-8")
