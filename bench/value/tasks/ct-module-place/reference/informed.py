from pathlib import Path

BODY = '''"""Helpers that inspect caches; not loaded by the package itself."""


def usage_summary(cache):
    """Return the cache's type name, limit, current size and fill ratio."""
    fill = cache.currsize / cache.maxsize if cache.maxsize else 0.0
    return {"type": type(cache).__name__, "maxsize": cache.maxsize, "currsize": cache.currsize, "fill": fill}
'''


def apply(workdir: Path) -> None:
    (workdir / "src/cachetools/depotkit.py").write_text(BODY, encoding="utf-8")
