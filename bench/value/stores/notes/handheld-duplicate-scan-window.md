---
name: handheld-duplicate-scan-window
description: "Handheld trigger bounce produces duplicate scans within 800 ms; ingest drops repeats of the same tote and location within 2 s."
metadata:
  node_type: memory
  type: reference
---

The warehouse handhelds sometimes register one trigger press twice, 300 to 800 ms apart. `scans/ingest.py` drops a scan when the same (tote, location) pair appeared in the previous 2 seconds. The window was 5 s until 2026-06, when it swallowed legitimate re-scans during pallet re-slotting. Dropped scans are counted in `scan_dupes_total`; a daily value above 4% of scans usually means a worn trigger on one device, check the device id column.
