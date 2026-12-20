---
name: deprecated-folder-removal-date
description: "tools/_deprecated holds four retired scripts to be deleted after 30 September 2026 review; nothing may import from it."
metadata:
  node_type: memory
  type: project
---

Four scripts that no cron job runs anymore sit in tools/_deprecated/ with a README listing the date each was retired and who confirmed it. **Why keep them:** support occasionally asks how the old statement format was produced. **How to apply:** do not import from this folder; a ruff banned-import rule enforces it. The folder was reviewed on 30 September 2026 and two scripts were deleted, two kept until the Q1 audit. When you retire a tool, move it here with a dated README line rather than deleting immediately.
