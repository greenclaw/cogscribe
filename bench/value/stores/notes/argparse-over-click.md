---
name: argparse-over-click
description: "The CLIs use argparse; click was tried in the billing tool in 2026 and dropped because completion and help output differed per tool."
metadata:
  node_type: memory
  type: project
---

A trial in tools/billing converted the CLI to click in February 2026 and was reverted a month later. **Why:** the other fifteen tools stayed on argparse, so help layout, error codes and the shared --dry-run/--today flags diverged, and click's context object made the shared flag helper in tools/common/cli.py unusable. **How to apply:** new commands call add_common_flags(parser) from tools/common/cli.py and use argparse subparsers. Revisit only if a tool needs more than about eight subcommands.
