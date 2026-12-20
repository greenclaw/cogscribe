---
name: ask-before-touching-fixtures
description: "Do not edit or regenerate files under tests/fixtures/ without asking; some are copies of real supplier payloads."
metadata:
  node_type: memory
  type: feedback
---

Never edit, rename or regenerate files under tests/fixtures/ without asking first.
**Why:** about a third are sanitised copies of real supplier payloads that Elena collected after partner incidents; replacements were impossible to recreate in 2026-03 when one was overwritten.
**How to apply:** add a new fixture file next to the old one with a descriptive name. If an old one must change, propose it in the PR description.
