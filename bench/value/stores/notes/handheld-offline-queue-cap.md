---
name: handheld-offline-queue-cap
description: "The handheld stores unsent scan events in sqlite up to 20 MB, then blocks new scans with a visible warning instead of dropping old ones."
metadata:
  node_type: memory
  type: project
---

handheld/outbox.py keeps unsent events in a sqlite table and refuses new scans at 20 MB (about 90,000 events) with a red banner. **Why:** dropping the oldest events would silently lose proof of delivery; a blocked screen forces the driver to ask the depot for a sync, which is visible. The limit was reached once, in a rural area, in October 2026 after two days without signal. **How to apply:** do not turn the cap into a ring buffer. If the limit needs to change, adjust OUTBOX_MAX_BYTES and check free storage on the oldest devices (8 GB).
