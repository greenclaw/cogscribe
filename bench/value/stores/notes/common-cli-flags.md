---
name: common-cli-flags
description: "tools/common/cli.py add_common_flags() gives every command --dry-run, --today YYYY-MM-DD, --verbose and --out DIR with the same semantics."
metadata:
  node_type: memory
  type: reference
---

add_common_flags(parser) in tools/common/cli.py adds four options. --dry-run: do everything except write or send, and print what would happen. --today: override the current date for deterministic runs (also used by tests). --verbose: DEBUG logging. --out DIR: output directory, default ./out, created if missing. It also registers a hidden --profile switch that wraps main in cProfile and prints the top 20 entries to stderr, which is how most performance findings in 2026 were produced. New commands must call it; a test lists commands lacking --dry-run.
