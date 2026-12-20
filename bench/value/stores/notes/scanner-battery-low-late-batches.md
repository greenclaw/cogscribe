---
name: scanner-battery-low-late-batches
description: "Handhelds below 15% battery hold scans locally and upload when docked; the Tuesday night crew often shows hours-old batches."
metadata:
  node_type: memory
  type: project
---

Handhelds at under 15% battery switch to offline mode and upload their scans only when put in the dock.

**Why:** a Tuesday night in 2026-10 produced 900 scans stamped six hours earlier, which looked like a data error and triggered the lateness alarm.

**How to apply:** before debugging odd timestamps, check the `device_id` column and `uploaded_at - scanned_at`; a gap over 1 hour on one device is the battery mode, not our pipeline.
