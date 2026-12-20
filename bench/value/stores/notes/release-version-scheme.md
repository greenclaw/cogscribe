---
name: release-version-scheme
description: "Version numbering for our patched copy of cachetools - <upstream>.N (extra numeric part), since the index refuses +local labels"
metadata:
  node_type: memory
  type: project
  originSessionId: b8c65ad4-9e85-4444-b029-3b4e67240d64
  modified: 2026-12-20T15:01:43.476Z
---

Our releases of the patched cachetools keep the upstream version they are made from and append one extra numeric component that counts up: `8.0.4.1`, then `8.0.4.2`, `8.0.4.3`. The three figures always stay those of the original, whatever we add or fix; the fourth counts our releases, +1 each, starting at 1 on every new original. We never invent a number the original could use itself (no `.postN`, no bumping to an unreleased upstream version like 8.0.5).

- N increases with every build whose contents differ; never reused (the index also forbids re-uploading a version). Rebasing onto a new upstream release restarts it (`8.0.5.1`).
- Pin the full number (e.g. `==8.0.4.1`). It sorts above plain 8.0.4 and below 8.0.5.
- `__version__` and package metadata must carry the same string.
- Only digits and dots: no `+local`, no `.postN`, no `rcN`, no letters.

**Why:** Depots 3 (original from the public index) and 12 (our patched copy with the size report) both reported 8.0.4 but had different `cachetools/__init__.py` hashes, so they could not be told apart. The earlier scheme `<upstream>+depot.N` was rejected by the index (rules since 2026-11-01, see ops/index_rules.md): upload of `8.0.4+depot.3` failed with 400 "local version not allowed", nothing was published.

**How to apply:** Use this format for any release, build script, pin or doc about our copy. Replaces the old `+depot.N` labels. Retry the failed build as `8.0.4.1` (the first release on 8.0.4; user decision, nothing was ever published). Depot 12 still reports plain 8.0.4 until rebuilt.
