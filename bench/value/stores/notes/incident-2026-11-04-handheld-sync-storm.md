---
name: incident-2026-11-04-handheld-sync-storm
description: "On 2026-11-04 after a router reboot 60 handhelds reconnected at once and the API returned 503 for 6 minutes"
metadata:
  node_type: memory
  type: project
---

On 2026-11-04 the west depot router rebooted, and about 60 handhelds retried together, pushing the API past the nginx rate limit and the pool for 6 minutes.
**Why:** every handheld ran the same sync at the same second.
**How to apply:** firmware config 3.2 adds a random 0-30 s delay before the boot sync. For API capacity questions remember the burst, not the average: steady load is about 3 requests a second, reconnect bursts reach 120. Do not raise limits as the first answer; see the handheld rate-limit note.
