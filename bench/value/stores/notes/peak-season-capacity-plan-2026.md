---
name: peak-season-capacity-plan-2026
description: "Peak weeks 2026-11-23 to 2026-12-24: parcel volume is 2.6x normal; freeze on non-critical changes and daily dump at noon too"
metadata:
  node_type: memory
  type: project
---

For the peak weeks from 2026-11-23 to 2026-12-24 volume runs about 2.6 times normal.
**Why:** last year's peak pushed the consolidation run from 25 to 70 minutes and it overlapped the morning reports.
**How to apply:** a second pg_dump runs at 12:30 UTC into /srv/dumps/peak, two engineers share on-call, and only fixes are deployed. Consolidation start was moved earlier to 02:25 for the peak and returns to 02:40 on 2027-01-04; check the crontab before assuming the usual time.
