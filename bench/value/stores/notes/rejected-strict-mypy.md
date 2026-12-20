---
name: rejected-strict-mypy
description: "Rejected 2026-04-07: enforcing mypy strict across tools/; only common/ is typed-checked in CI."
metadata:
  node_type: memory
  type: project
---

Rejected (2026-04-07): run `mypy --strict` over every tool in CI.
**Why:** a trial run produced 1,900 errors, mostly in old shell-adjacent scripts nobody wants to touch, and the fix PRs would have outnumbered feature work for a quarter.
**How to apply:** CI checks `common/` with strict mypy only. New files elsewhere should have annotations on public functions, but missing ones never block a merge.
