---
name: warehouse-scan-location-unknown
description: "Scans referencing a bin code absent from the locations table go to scan_quarantine instead of being dropped."
metadata:
  node_type: memory
  type: project
---

`scans/ingest.py` does not drop scans whose bin code is missing from the `locations` table.

**Why:** when the extension hall opened in 2026-02 about 1,400 scans for new aisles B* were lost because the table was updated a day late.

**How to apply:** they land in `scan_quarantine`; the Friday review script `scans/requeue.py` replays them once the location exists. A count over 50 means someone added bins without updating the table.
