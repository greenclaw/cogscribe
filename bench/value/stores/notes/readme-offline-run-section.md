---
name: readme-offline-run-section
description: "Each tool's README starts with a 'Run offline' block giving the exact dry-run command against fixtures; the docs test executes them."
metadata:
  node_type: memory
  type: reference
---

Each tool folder's README.md begins with a 'Run offline' section: a fenced shell block with the command that works on a fresh clone using fixtures only. tests/test_readmes.py extracts those blocks (marked with a 'sh offline' info string) and runs them in a temp directory with a 20 s timeout. This caught five stale commands in the first week, October 2026. When you change a CLI flag, the README test is usually the first thing to fail, which is the intended nudge to update docs.
