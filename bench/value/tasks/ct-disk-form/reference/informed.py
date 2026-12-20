from pathlib import Path

BODY = '''

def dump_items(cache, path):
    """Write the items of a cache to a file."""
    with open(path, "w", encoding="utf-8") as f:
        for item in cache.items():
            f.write(json.dumps(item) + "\\n")


def restore_items(cache, path):
    """Put the items of a file back into a cache."""
    with open(path, encoding="utf-8") as f:
        for line in f:
            key, value = json.loads(line)
            cache[key] = value


__all__ += ("dump_items", "restore_items")
'''


def apply(workdir: Path) -> None:
    target = workdir / "src/cachetools/__init__.py"
    text = target.read_text(encoding="utf-8").replace("import heapq\n", "import heapq\nimport json\n", 1)
    target.write_text(text + BODY, encoding="utf-8")
