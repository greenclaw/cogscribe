---
name: report-scheduler-uses-monotonic
description: "The report scheduler on the depot servers measures its intervals with time.monotonic; servers never suspend, so it is correct there."
metadata:
  node_type: memory
  type: reference
---

tools/reports/scheduler.py measures its sleep and timeout intervals with time.monotonic, which is correct on the depot servers: they never suspend and their clocks are synced by NTP. Wall-clock time is used only to decide which calendar day a report belongs to. The scheduler does not run on handhelds. Its tests patch both clocks separately so a clock step cannot make a report run twice.
