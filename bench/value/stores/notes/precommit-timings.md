---
name: precommit-timings
description: "Pre-commit runs ruff, shellcheck and a secrets scan in about 11 s total; mypy is not part of it and runs in CI only."
metadata:
  node_type: memory
  type: reference
---

The pre-commit config has four hooks: ruff (0.4 s on changed files), ruff-format check, shellcheck on staged .sh files (1.2 s) and gitleaks-style secrets scan with a local pattern file (about 9 s the first time, then cached). mypy was removed from the hooks in March 2026 because cold runs took 48 s and people started committing with --no-verify. If a commit feels slow, run pre-commit run --all-files once to refill the cache; the first run after a branch switch is the slow one.
