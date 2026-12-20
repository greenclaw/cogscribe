---
name: atlas-batch-limit
description: Atlas feed (pt-118) pushes must be batches of at most 25 records; loader silently truncates and returns 200
metadata:
  type: project
---

Every push to the atlas feed goes in batches of 25; never more than 25 records per call. The atlas loader silently truncates longer requests and still answers 200 (confirmed by Atlas support after the 2026-05-19 incident: 40 sent, 25 loaded).

**Why:** 15 readings (r-4026..r-4040) were lost with no error on either side.
**How to apply:** Chunk with `client.send_all`; a 200 is not proof of delivery, reconcile counts.
