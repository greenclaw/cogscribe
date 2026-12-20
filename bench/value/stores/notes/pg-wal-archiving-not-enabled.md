---
name: pg-wal-archiving-not-enabled
description: "WAL archiving and point-in-time recovery are not enabled on ph-db01; decided 2026-05-14 as too heavy for the current team"
metadata:
  node_type: memory
  type: project
---

Point-in-time recovery is not set up: archive_mode is off on ph-db01. Recovery means the last nightly dump, so up to 24 hours of changes can be lost.
**Why:** decided 2026-05-14 by the three engineers and the operations manager: WAL archiving needs storage, monitoring and regular restore practice, and the team is too small to keep that up well.
**How to apply:** do not assume PITR exists when someone asks 'can we go back to 10:00'. Revisit if order volume doubles or a customer contract demands it.
