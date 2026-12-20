---
name: returns-refund-lag-stats
description: "Refunds are triggered within 2 working days of the returns scan; the 2026-11 average was 1.4 days."
metadata:
  node_type: memory
  type: project
---

Support promises refunds within two working days of the returns scan at the dock.

**Why:** chargebacks rose in 2026-08 when the average hit 4.6 days; the fix was a nightly `returns/refund_trigger.py` run instead of a manual one.

**How to apply:** check `returns_lag` on the dashboard; if the 90th percentile passes 3 days, look for scans without a grade, since the trigger waits for the inspection grade.
