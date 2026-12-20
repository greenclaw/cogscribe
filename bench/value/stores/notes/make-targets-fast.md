---
name: make-targets-fast
description: "make fast runs lint plus unit tests for changed tools in about 25 s; make check is the full CI equivalent at about 5 min."
metadata:
  node_type: memory
  type: reference
---

The Makefile has: make fast (ruff, shellcheck and pytest -m 'not slow' only for tools whose files changed against origin/main, around 25 s), make check (everything CI runs, about 5 minutes), make lock (regenerate requirements), make dev-reset (recreate the dev database and seed) and make doctor (verify tool versions). 'Changed tools' is computed by scripts/changed_tools.py from git diff --name-only, mapping folders to markers. Running make fast before every push catches most CI failures; make check is for infrastructure changes.
