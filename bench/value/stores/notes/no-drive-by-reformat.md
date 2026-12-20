---
name: no-drive-by-reformat
description: "Do not reformat or reorder imports in files you are not changing; ruff-format runs only on touched lines in CI via --diff."
metadata:
  node_type: memory
  type: feedback
---

CI runs ruff format --diff on changed files only and fails on formatting problems in the lines you changed. **Why:** earlier, a PR that reformatted all of tools/depot hid a one-line logic change, which later turned out to be the bug. **How to apply:** do not run the formatter over whole directories inside a feature PR; if a directory needs it, send a separate 'repo: format <dir>' PR with no other changes and ask for a quick approval. Rebase conflicts shrink noticeably when diffs stay narrow.
