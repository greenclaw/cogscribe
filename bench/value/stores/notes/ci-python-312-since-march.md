---
name: ci-python-312-since-march
description: "CI and depot hosts run Python 3.12 since 2026-03-16; do not use 3.13-only syntax or features in tools/."
metadata:
  node_type: memory
  type: project
---

CI images and depot hosts moved to Python 3.12 on 2026-03-16.
**Why:** 3.10 was dropped from the host OS image; Priya froze the interpreter at 3.12 until the next OS image in 2027.
**How to apply:** match-statements and `typing.override`-style features are fine; anything 3.13-only is not. The handheld app has its own, older interpreter and is out of scope for this rule.
