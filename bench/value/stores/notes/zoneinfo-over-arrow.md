---
name: zoneinfo-over-arrow
description: "Time zones use stdlib zoneinfo; arrow was removed in 2026 after its parser accepted two-digit years the feed does not allow."
metadata:
  node_type: memory
  type: project
---

All datetime handling uses stdlib datetime and zoneinfo. **Why:** arrow.get() happily parsed '26-03-04' from a malformed supplier row as 2026-03-04 on one run and as 2004 on another depending on the format guess, and the bad date reached a customer statement in January 2026. **How to apply:** parse with datetime.strptime and an explicit format; the allowed formats are listed in tools/common/times.py. Do not add dateutil or arrow; the repo has a ruff banned-import rule for both.
