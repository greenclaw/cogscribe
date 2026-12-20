---
name: feedback-announce-maintenance-in-ops
description: "Post planned maintenance in #ops at least a day ahead, with start time, expected length and rollback"
metadata:
  node_type: memory
  type: feedback
---

Announce planned maintenance in #ops at least 24 hours ahead, with start time, expected length and the rollback step.
**Why:** the 2026-06-13 database upgrade was announced the same morning, and the east depot had scheduled a manifest print for that hour; they lost an hour of dispatch.
**How to apply:** use the template pinned in #ops. Depot managers read it, so write for them: 'orders screen unavailable 22:00-22:20', not 'pg_upgrade'. Post an all-clear when done.
