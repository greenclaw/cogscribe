---
name: pip-compile-lockfiles
description: "Each tool group has requirements/<group>.in and a compiled .txt; regenerate with make lock, never edit the .txt by hand."
metadata:
  node_type: memory
  type: reference
---

Dependencies live in requirements/*.in (base, billing, roster, handheld, dev). make lock runs pip-compile with --generate-hashes for each and writes the .txt next to it. CI installs with --require-hashes, so a hand edit fails immediately. uv was evaluated in May 2026 and was faster (2 s against 40 s) but the print host's pip is too old to read uv's output format; revisit when that host image is rebuilt. Dependabot opens PRs against the .in files, weekly on Monday.
